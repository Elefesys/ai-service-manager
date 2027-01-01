"""Durable one-job-at-a-time worker and bounded scheduler, no adapter retries."""

import asyncio
import json
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from asm.conversations.escalations import EscalationService
from asm.conversations.guards import GuardedTurnSnapshot, GuardTextResult, consume_guarded
from asm.conversations.turns import ConsumerResult, TurnSnapshot, consume
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.messaging.models import OutcomeKind, SendOutcome
from asm.messaging.results import (
    AIJobClaim,
    ContextWorkResultBase,
    HumanTurnJobClaim,
    JobClaim,
    QuoteSendJobClaim,
    SendPermit,
    TerminalRejection,
    TurnJobClaim,
)
from asm.portfolio.delivery import PortfolioDelivery, PortfolioPhotoSendPermit
from asm.portfolio.errors import PortfolioError

if TYPE_CHECKING:
    from asm.ai.provider_runtime import ProviderRuntime
    from asm.ai.runtime import (
        IntakeSyntheticRuntime,
        PortfolioDeliverySyntheticRuntime,
        PortfolioSyntheticRuntime,
        SyntheticRuntime,
    )
    from asm.client_payments.checkout import Checkout
    from asm.client_payments.reconciliation import PaymentReconciliation
    from asm.files.transfer import CleanupSweep, FetchTransfer
    from asm.portfolio.storage import PortfolioCleanupSweep
    from asm.telegram.client import TelegramClient


class Worker:
    def __init__(
        self,
        database: MessagingDatabase,
        adapter: ControlledAdapter,
        *,
        deadline: float = 10,
        files: "FetchTransfer | None" = None,
        telegram: "TelegramClient | None" = None,
        ai: "SyntheticRuntime | PortfolioSyntheticRuntime | PortfolioDeliverySyntheticRuntime | IntakeSyntheticRuntime | ProviderRuntime | None" = None,
        portfolio_delivery: PortfolioDelivery | None = None,
        checkout: "Checkout | None" = None,
        reconciliation: "PaymentReconciliation | None" = None,
        fiscal_receipts: bool = False,
    ) -> None:
        if not 0 < deadline < 30:
            raise MessagingError(Code.INVALID_INPUT)
        self.database = database
        self.adapter = adapter
        self.deadline = deadline
        self.files = files
        self.telegram = telegram
        if ai is not None and ai.database.messaging is not database:
            raise MessagingError(Code.NOT_ALLOWED)
        self.ai = ai
        if portfolio_delivery is not None and (
            ai is None
            or not ai.database.portfolio_delivery
            or portfolio_delivery.database is not database
        ):
            raise MessagingError(Code.NOT_ALLOWED)
        self.portfolio_delivery = portfolio_delivery
        if checkout is not None and checkout.database is not database:
            raise MessagingError(Code.NOT_ALLOWED)
        self.checkout = checkout
        if reconciliation is not None and reconciliation.database is not database:
            raise MessagingError(Code.NOT_ALLOWED)
        self.reconciliation = reconciliation
        self.fiscal_receipts = fiscal_receipts
        self.worker_id = "controlled-" + str(uuid4())

    async def _finish(self, permit: SendPermit, outcome: SendOutcome) -> None:
        try:
            await self.database.finish_send(
                permit.job_id, permit.claim_token, permit.attempt_id, outcome
            )
        except SQLAlchemyError as primary:
            # Includes a lost commit ACK: the narrow DB function first reads
            # the canonical attempt/result. Never downgrade saved success and
            # never call the adapter from this recovery path. One bounded DB retry.
            try:
                await self.database.finish_send(
                    permit.job_id, permit.claim_token, permit.attempt_id, outcome
                )
            except (SQLAlchemyError, MessagingError) as secondary:
                raise secondary from primary

    async def _retry_error(self, claim: JobClaim, primary: Exception) -> None:
        if isinstance(claim, TurnJobClaim) and claim.step in (
            "TEST_CONSUME",
            "GUARDED_TEXT",
            "ESCALATE_OWNER",
        ):
            if await self._replay_context(claim, primary):
                return
        try:
            await self.database.retry(claim, Code.DEPENDENCY_UNAVAILABLE)
        except (SQLAlchemyError, MessagingError) as secondary:
            raise secondary from primary

    async def _replay_context(self, claim: JobClaim, primary: Exception) -> bool:
        try:
            await self.database.replay_context_work(claim.job_id, claim.claim_token)
            return True
        except MessagingError as miss:
            if miss.code != Code.STALE_CLAIM:
                raise miss from primary
            return False
        except SQLAlchemyError as secondary:
            raise secondary from primary

    async def _finish_turn(self, claim: JobClaim, result: ConsumerResult) -> None:
        try:
            await self.database.finish_turn(claim, result)
        except SQLAlchemyError as primary:
            try:
                await self.database.replay_turn(claim.job_id, claim.claim_token)
                return
            except MessagingError as miss:
                if miss.code != Code.STALE_CLAIM:
                    raise miss from primary
            except SQLAlchemyError as secondary:
                raise secondary from primary
            if await self._replay_context(claim, primary):
                return
            # No committed receipt. A second mutation must still pass fresh live
            # claim/XID admission; an expired/reclaimed token cannot finalize.
            try:
                await self.database.finish_turn(claim, result)
            except (SQLAlchemyError, MessagingError) as secondary:
                raise secondary from primary

    async def _send_photo(self, claim: JobClaim) -> None:
        delivery = self.portfolio_delivery
        if self.ai is None or delivery is None:
            await self.database.retry(claim, Code.INVALID_INPUT, retryable=False)
            return
        try:
            media = await delivery.read(claim)
        except (MessagingError, TimeoutError, ValueError) as error:
            if isinstance(error, MessagingError) and error.code == Code.STALE_CLAIM:
                raise
            # All failures here precede dispatch. Preserve the selected source;
            # no original replacement or unexpected text send is attempted.
            await self.database.retry(claim, Code.DEPENDENCY_UNAVAILABLE, retryable=False)
            return
        if isinstance(media, TerminalRejection):
            return
        read, content = media
        transport = self.ai.telegram
        probe = await self.database.telegram_probe(claim)
        observation = None
        if probe is not None:
            if transport is None:
                await self.database.retry(claim, Code.INVALID_INPUT, retryable=False)
                return
            observation = await transport.observe(
                probe.bot_identity, probe.external_connection_id, probe.owner_user_id
            )
        permit = await delivery.begin(claim, read, probe, observation)
        if not isinstance(permit, PortfolioPhotoSendPermit):
            return
        try:
            async with asyncio.timeout(self.deadline):
                await self.adapter.checkpoint("before_call")
                if permit.provider == "TELEGRAM":
                    if transport is None:
                        raise MessagingError(Code.DEPENDENCY_UNAVAILABLE)
                    outcome = await transport.send_photo(permit, content)
                else:
                    outcome = await self.adapter.send_photo(permit, content)
        except asyncio.CancelledError:
            try:
                await self._finish(
                    permit,
                    SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT),
                )
            except (SQLAlchemyError, MessagingError):
                pass
            raise
        except Exception:
            outcome = SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT)
        await self.adapter.checkpoint("before_finalize")
        await self._finish(permit, outcome)

    async def execute(self, claim: JobClaim) -> None:
        if isinstance(claim, AIJobClaim):
            if self.ai is None:
                raise MessagingError(Code.NOT_ALLOWED)
            await self.ai.execute(claim)
            return
        if (
            self.ai is not None
            and isinstance(claim, TurnJobClaim)
            and not isinstance(claim, HumanTurnJobClaim)
            and claim.step in ("TEST_CONSUME", "GUARDED_TEXT", "ESCALATE_OWNER")
        ):
            try:
                await self.ai.enqueue(claim)
            except MessagingError as error:
                if claim.step != "TEST_CONSUME" or error.code != Code.AI_STALE:
                    raise
                await self.database.finish_stale_turn(claim)
            return
        if claim.kind == "ESCALATION_TIMER":
            # Commit failure propagates: no speculative SUCCEEDED/DEAD. Recovery
            # re-reads canonical Jobs in a fresh transaction, never an old lease.
            await self.database.execute_escalation_timer(claim)
            return

        if claim.kind == "OWNER_DECISION_TIMER":
            await self.database.execute_owner_decision_timer(claim)
            return

        if claim.kind == "APPLY_PAID_HOLD":
            await self.database.checkpoint("paid_hold_before_apply")
            await self.database.apply_paid_hold(claim)
            await self.database.checkpoint("paid_hold_after_commit")
            return

        if claim.kind == "PROCESS_INBOX":
            try:
                await self.database.process_inbox(claim)
            except SQLAlchemyError as error:
                await self._retry_error(claim, error)
            except MessagingError as error:
                if error.code == Code.DEPENDENCY_UNAVAILABLE:
                    await self._retry_error(claim, error)
                else:
                    raise
            return

        if claim.kind == "PROCESS_TURN":
            if isinstance(claim, TurnJobClaim) and claim.step == "ESCALATE_OWNER":
                try:
                    await EscalationService(self.database).request_for_turn(claim)
                except SQLAlchemyError as primary:
                    # A lost ACK may hide committed creation. Only immutable
                    # winning-claim replay can confirm it; a miss propagates and
                    # leaves further attempts to ordinary reclaim/admission.
                    try:
                        await self.database.replay_escalation(claim.job_id, claim.claim_token)
                    except MessagingError as miss:
                        if miss.code != Code.STALE_CLAIM:
                            raise miss from primary
                        if not await self._replay_context(claim, primary):
                            raise miss from primary
                    except SQLAlchemyError as secondary:
                        raise secondary from primary
                return
            try:
                guarded = isinstance(claim, TurnJobClaim) and claim.step == "GUARDED_TEXT"
                snapshot = (
                    await self.database.prepare_guarded_turn(claim)
                    if guarded
                    else await self.database.process_turn(claim)
                )
            except SQLAlchemyError as error:
                await self._retry_error(claim, error)
                return
            except MessagingError as error:
                if error.code == Code.DEPENDENCY_UNAVAILABLE:
                    await self._retry_error(claim, error)
                    return
                raise
            if isinstance(snapshot, ContextWorkResultBase):
                return
            if isinstance(snapshot, GuardedTurnSnapshot):
                await self.database.checkpoint("guard_before_consume")
                guarded_result = consume_guarded(snapshot)
                await self.database.checkpoint("guard_after_consume")
                await self._finish_guarded(claim, guarded_result)
            elif isinstance(snapshot, TurnSnapshot):
                await self.database.checkpoint("turn_before_consume")
                result = consume(snapshot)
                await self.database.checkpoint("turn_after_consume")
                await self._finish_turn(claim, result)
            return

        if claim.kind == "FETCH_IMAGE":
            if self.files is None:
                await self.database.retry(claim, Code.DEPENDENCY_UNAVAILABLE)
            else:
                await self.files.execute(claim)
            return

        if claim.kind == "SEND_AI_PHOTO":
            await self._send_photo(claim)
            return

        # If start commit ACK is lost, no permit reaches this code: recovery
        # conservatively marks the durable DISPATCHING attempt UNKNOWN.
        transport = self.telegram
        # A synthetic worker can receive the Telegram client through its AI runtime.
        if (
            claim.kind
            in (
                "SEND_PAID_HOLD_CONFIRMATION",
                "SEND_APPOINTMENT_REMINDER",
                "SEND_CLIENT_QUESTION_FOLLOWUP",
                "SEND_PAYMENT_HOLD_WARNING",
            )
            and transport is None
            and self.ai is not None
        ):
            transport = self.ai.telegram
        if (
            claim.kind
            in (
                "SEND_PAYMENT_LINK",
                "SEND_QUOTE_TEXT",
                "SEND_PAID_HOLD_CONFIRMATION",
                "SEND_APPOINTMENT_REMINDER",
                "SEND_CLIENT_QUESTION_FOLLOWUP",
                "SEND_PAYMENT_HOLD_WARNING",
            )
            and transport is not None
            and (not transport.synthetic_ai or transport.provider_runtime is not None)
        ):
            transport = None
        permit: SendPermit | TerminalRejection | ContextWorkResultBase
        if claim.kind == "SEND_PAYMENT_LINK":
            telegram_allowed = transport is not None
            if self.checkout is None:
                await self.database.checkout_provider_begin(
                    claim, {}, telegram_allowed=telegram_allowed
                )
                return
            if not await self.checkout.prepare_link(claim, telegram_allowed=telegram_allowed):
                return
            await self.adapter.checkpoint("checkout_before_send")
            payment_probe = await self.database.checkout_send_probe(claim)
            payment_observation = None
            if payment_probe is not None and transport is not None:
                payment_observation = await transport.observe(
                    payment_probe.bot_identity,
                    payment_probe.external_connection_id,
                    payment_probe.owner_user_id,
                )
            permit = await self.database.begin_checkout_send(
                claim, payment_probe, payment_observation
            )
            probe = None
        elif claim.kind == "SEND_APPOINTMENT_REMINDER":
            if transport is None:
                permit = await self.database.begin_appointment_reminder(claim, None, None)
            else:
                reminder_probe = await self.database.appointment_reminder_probe(claim)
                if reminder_probe is None:
                    return  # the database deferred or closed the job before the rights probe
                reminder_observation = await transport.observe(
                    reminder_probe.bot_identity,
                    reminder_probe.external_connection_id,
                    reminder_probe.owner_user_id,
                )
                permit = await self.database.begin_appointment_reminder(
                    claim, reminder_probe, reminder_observation
                )
            probe = None
        elif claim.kind in ("SEND_CLIENT_QUESTION_FOLLOWUP", "SEND_PAYMENT_HOLD_WARNING"):
            route = await self.database.scheduled_reminder_probe(claim)
            if route is None:
                return
            probe = route.probe
            followup_observation = None
            if probe is not None and transport is not None:
                followup_observation = await transport.observe(
                    probe.bot_identity, probe.external_connection_id, probe.owner_user_id
                )
            await self.database.checkpoint(
                "client_question_before_permit"
                if claim.kind == "SEND_CLIENT_QUESTION_FOLLOWUP"
                else "payment_hold_warning_before_permit"
            )
            permit = await self.database.begin_scheduled_reminder(
                claim, probe, followup_observation
            )
            probe = None
        elif claim.kind == "SEND_PAID_HOLD_CONFIRMATION":
            confirmation_probe = await self.database.paid_hold_send_probe(claim)
            confirmation_observation = None
            if confirmation_probe is not None and transport is not None:
                confirmation_observation = await transport.observe(
                    confirmation_probe.bot_identity,
                    confirmation_probe.external_connection_id,
                    confirmation_probe.owner_user_id,
                )
            permit = await self.database.begin_paid_hold_send(
                claim, confirmation_probe, confirmation_observation
            )
            probe = None
        elif isinstance(claim, QuoteSendJobClaim):
            quote_probe = await self.database.quote_send_probe(claim)
            quote_observation = None
            if quote_probe is not None and transport is not None:
                quote_observation = await transport.observe(
                    quote_probe.bot_identity,
                    quote_probe.external_connection_id,
                    quote_probe.owner_user_id,
                )
            permit = await self.database.begin_quote_send(claim, quote_probe, quote_observation)
            probe = None
        elif claim.kind == "SEND_AI_TEXT":
            if self.ai is None:
                await self.database.retry(claim, Code.INVALID_INPUT, retryable=False)
                return
            transport = self.ai.telegram
            probe = await self.database.telegram_probe(claim)
            ai_observation = None
            if probe is not None:
                if transport is None:
                    await self.database.retry(claim, Code.INVALID_INPUT, retryable=False)
                    return
                ai_observation = await transport.observe(
                    probe.bot_identity, probe.external_connection_id, probe.owner_user_id
                )
            permit = await self.database.begin_ai_send(claim, probe, ai_observation)
            probe = None
        elif claim.kind == "SEND_GUARDED_TEXT":
            # This private path refuses TELEGRAM before any rights probe/I/O.
            try:
                permit = await self.database.begin_guarded_send(claim)
            except SQLAlchemyError as primary:
                if await self._replay_context(claim, primary):
                    return
                # A missing wait receipt may conceal committed DISPATCHING.
                # Never repeat begin/the external request; scheduler owns UNKNOWN.
                raise
            probe = None
        elif claim.kind == "SEND_MANUAL_TEXT":
            probe = await self.database.telegram_probe(claim)
        else:
            raise MessagingError(Code.INVALID_INPUT)
        if claim.kind == "SEND_MANUAL_TEXT" and probe is None:
            permit = await self.database.begin_send(claim)
        elif probe is not None:
            observation: dict[str, object] = (
                await self.telegram.observe(
                    probe.bot_identity, probe.external_connection_id, probe.owner_user_id
                )
                if self.telegram is not None
                else {
                    "bot_identity": None,
                    "external_connection_id": None,
                    "owner_user_id": None,
                    "is_enabled": None,
                    "can_reply": None,
                    "error_code": Code.DEPENDENCY_UNAVAILABLE.value,
                }
            )
            permit = await self.database.telegram_begin_send(claim, probe, observation)
        if not isinstance(permit, SendPermit):
            return
        try:
            async with asyncio.timeout(self.deadline):
                if claim.kind != "SEND_PAYMENT_LINK":
                    await self.adapter.checkpoint("before_call")
                if permit.provider == "TELEGRAM":
                    if transport is None:
                        raise MessagingError(Code.DEPENDENCY_UNAVAILABLE)
                    outcome = await transport.send(permit)
                else:
                    outcome = await self.adapter.send(permit)
        except asyncio.CancelledError:
            try:
                await self._finish(
                    permit,
                    SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT),
                )
            except (SQLAlchemyError, MessagingError):
                pass  # durable DISPATCHING is left for scheduler recovery
            raise
        except Exception:
            # Any unclassified/timeout error may follow a provider effect.
            outcome = SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT)
        await self.adapter.checkpoint("before_finalize")
        await self._finish(permit, outcome)

    async def _finish_guarded(self, claim: JobClaim, result: GuardTextResult) -> None:
        try:
            await self.database.accept_guarded_text(claim, result.snapshot_digest, result.text)
        except SQLAlchemyError as primary:
            try:
                await self.database.replay_guarded_text(
                    claim.job_id, claim.claim_token, result.snapshot_digest, result.text
                )
                return
            except MessagingError as miss:
                if miss.code != Code.STALE_CLAIM:
                    raise miss from primary
            except SQLAlchemyError as secondary:
                raise secondary from primary
            if await self._replay_context(claim, primary):
                return
            # A proven missing receipt permits only fresh live admission, never
            # a repeated computation or transport call.
            try:
                await self.database.accept_guarded_text(claim, result.snapshot_digest, result.text)
            except (SQLAlchemyError, MessagingError) as secondary:
                raise secondary from primary

    async def run_once(self, stop: asyncio.Event | None = None, *, ai_only: bool = False) -> bool:
        if type(ai_only) is not bool or (ai_only and self.ai is None):
            raise MessagingError(Code.NOT_ALLOWED)
        if stop is not None and stop.is_set():
            return False
        claim = (
            await self.database.claim_job(self.worker_id + "-ai", ai=True)
            if ai_only and self.ai is not None
            else await self.database.claim_job(self.worker_id)
        )
        if stop is not None and stop.is_set():
            # No external start; the scheduler can safely reclaim this lease.
            return False
        if claim is not None:
            await self.execute(claim)
        worked = claim is not None
        if ai_only or (stop is not None and stop.is_set()):
            return worked
        if self.reconciliation is not None:
            worked = await self.reconciliation.run_once() or worked
        if self.fiscal_receipts and (stop is None or not stop.is_set()):
            worked = await self.database.project_fiscal_receipts() or worked
        return worked


async def run(
    role: Literal["worker", "scheduler"],
    database: MessagingDatabase,
    adapter: ControlledAdapter,
    stop: asyncio.Event,
    *,
    files: "FetchTransfer | None" = None,
    cleanup: "CleanupSweep | None" = None,
    portfolio_cleanup: "PortfolioCleanupSweep | None" = None,
    telegram: "TelegramClient | None" = None,
    ai: "SyntheticRuntime | PortfolioSyntheticRuntime | PortfolioDeliverySyntheticRuntime | IntakeSyntheticRuntime | ProviderRuntime | None" = None,
    checkout: "Checkout | None" = None,
    reconciliation: "PaymentReconciliation | None" = None,
    fiscal_receipts: bool = False,
) -> None:
    if role == "worker" and ai is not None:
        async with asyncio.TaskGroup() as group:
            group.create_task(_run_ai(database, adapter, stop, ai))
            group.create_task(
                _run(
                    role,
                    database,
                    adapter,
                    stop,
                    files=files,
                    cleanup=cleanup,
                    portfolio_cleanup=portfolio_cleanup,
                    telegram=telegram,
                    ai=ai,
                    checkout=checkout,
                    reconciliation=reconciliation,
                    fiscal_receipts=fiscal_receipts,
                )
            )
        return
    await _run(
        role,
        database,
        adapter,
        stop,
        files=files,
        cleanup=cleanup,
        portfolio_cleanup=portfolio_cleanup,
        telegram=telegram,
        checkout=checkout,
        reconciliation=reconciliation,
        fiscal_receipts=fiscal_receipts,
    )


async def _run_ai(
    database: MessagingDatabase,
    adapter: ControlledAdapter,
    stop: asyncio.Event,
    ai: "SyntheticRuntime | PortfolioSyntheticRuntime | PortfolioDeliverySyntheticRuntime | IntakeSyntheticRuntime | ProviderRuntime",
) -> None:
    worker = Worker(database, adapter, ai=ai)
    while not stop.is_set():
        try:
            worked = await worker.run_once(stop, ai_only=True)
        except (SQLAlchemyError, MessagingError):
            print(
                json.dumps({"component": "ai-worker", "event": "iteration_unavailable"}), flush=True
            )
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.25)
            except TimeoutError:
                pass


async def _run(
    role: Literal["worker", "scheduler"],
    database: MessagingDatabase,
    adapter: ControlledAdapter,
    stop: asyncio.Event,
    *,
    files: "FetchTransfer | None" = None,
    cleanup: "CleanupSweep | None" = None,
    portfolio_cleanup: "PortfolioCleanupSweep | None" = None,
    telegram: "TelegramClient | None" = None,
    ai: "SyntheticRuntime | PortfolioSyntheticRuntime | PortfolioDeliverySyntheticRuntime | IntakeSyntheticRuntime | ProviderRuntime | None" = None,
    checkout: "Checkout | None" = None,
    reconciliation: "PaymentReconciliation | None" = None,
    fiscal_receipts: bool = False,
) -> None:
    worker = Worker(
        database,
        adapter,
        files=files,
        telegram=telegram,
        ai=ai,
        checkout=checkout,
        reconciliation=reconciliation,
        fiscal_receipts=fiscal_receipts,
    )
    while not stop.is_set():
        try:
            if role == "worker":
                worked = await worker.run_once(stop)
            else:
                worked = bool(await database.recover_expired())
                if cleanup is not None:
                    worked = await cleanup.run_once() or worked
                if portfolio_cleanup is not None:
                    worked = await portfolio_cleanup.run_once() or worked
        except (SQLAlchemyError, MessagingError, PortfolioError):
            # Diagnostics contain no exception text, keys, provider data or IDs.
            print(json.dumps({"component": role, "event": "iteration_unavailable"}), flush=True)
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.25)
            except TimeoutError:
                pass
