"""Short PostgreSQL capabilities; worker authority never uses a human principal."""

import asyncio
import hashlib
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, Literal, cast
from uuid import UUID

from psycopg import AsyncConnection as PsycopgAsyncConnection
from psycopg.pq import TransactionStatus
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from asm.conversations.escalations import (
    EscalationCreationResult,
    EscalationProgress,
    EscalationTimerResult,
)
from asm.conversations.guards import (
    GuardedTurnSnapshot,
    GuardProgress,
    GuardReceipt,
    GuardTextResult,
    parse_guarded_snapshot,
)
from asm.conversations.turns import (
    ConsumerReceipt,
    ConsumerResult,
    TurnAdmissionProgress,
    TurnProgress,
    TurnSnapshot,
    TurnSnapshotV2,
    consume,
    native_jsonb,
    parse_snapshot,
    parse_turn_progress,
)
from asm.messaging.adapter import Barrier, TrustedSource
from asm.messaging.errors import Code, MessagingError, database_error
from asm.messaging.models import NormalizedEventV1, SendOutcome, identifier
from asm.messaging.results import (
    CONTEXT_WORK_CODES,
    AISendPermit,
    ContextWorkResult,
    FinalizeResult,
    InboxProcessingResult,
    InboxReceipt,
    JobClaim,
    MutationInboxProcessingResult,
    PaymentReconciliationClaim,
    QuoteSendJobClaim,
    QuoteSendPermit,
    RefundClaim,
    RefundLookup,
    RefundSend,
    ScanStep,
    SendPermit,
    TerminalRejection,
    TurnJobClaim,
    parse_claim,
    parse_context_work,
    parse_inbox_result,
)
from asm.tenancy.database import _active as _owner_active

if TYPE_CHECKING:
    from asm.messaging.followups import ClientQuestionRoute
    from asm.telegram.database import TelegramProbe

_active: ContextVar["WorkerUnitOfWork | None"] = ContextVar("asm_worker_unit", default=None)
_STALE_AI_GENERATION = "stale_ai_generation"
_TURN_IDENTITY = ("job_id", "workspace_id", "connection_id", "turn_id", "turn_revision")
_SCHEDULED_REMINDER_FUNCTIONS = {
    "SEND_CLIENT_QUESTION_FOLLOWUP": "client_question",
    "SEND_PAYMENT_HOLD_WARNING": "payment_hold_warning",
}


def worker_active() -> bool:
    # Inherited context in another asyncio Task also prevents nested admission.
    return _active.get() is not None


def require_uuid(value: object) -> None:
    if type(value) is not UUID:
        raise MessagingError(Code.INVALID_INPUT)


async def physical_transaction(connection: AsyncConnection) -> None:
    driver = (await connection.get_raw_connection()).driver_connection
    if (
        not isinstance(driver, PsycopgAsyncConnection)
        or driver.autocommit
        or driver.info.transaction_status != TransactionStatus.INTRANS
        or not connection.in_transaction()
    ):
        raise MessagingError(Code.TRANSACTION_STATE)


async def call(connection: AsyncConnection, sql: str, params: dict[str, object]) -> Any:
    try:
        return (await connection.execute(text(sql), params)).scalar_one()
    except DBAPIError as error:
        bounded = database_error(error)
        if bounded is not None:
            raise bounded from None
        raise


def _stale_ai_snapshot(raw: dict[str, Any], claim: JobClaim) -> TurnSnapshotV2:
    if (
        type(claim) is not TurnJobClaim
        or claim.step != "TEST_CONSUME"
        or raw[_STALE_AI_GENERATION] is not True
    ):
        raise MessagingError(Code.INVALID_INPUT)
    snapshot_fields = {key: value for key, value in raw.items() if key != _STALE_AI_GENERATION}
    try:
        snapshot = TurnSnapshotV2.model_validate(snapshot_fields)
        body = {
            key: value
            for key, value in snapshot_fields.items()
            if key not in ("code", "job_id", "snapshot_digest")
        }
        digest = hashlib.sha256(native_jsonb(body)).hexdigest()
    except ValueError:
        raise MessagingError(Code.INVALID_INPUT) from None
    if digest != snapshot.snapshot_digest or any(
        getattr(snapshot, field) != getattr(claim, field) for field in _TURN_IDENTITY
    ):
        raise MessagingError(Code.INVALID_INPUT)
    return snapshot


def _check_stale_receipt(
    receipt: ConsumerReceipt, snapshot: TurnSnapshotV2, result: ConsumerResult
) -> None:
    if (
        receipt.code != "STALE"
        or receipt.input_context_version != snapshot.context_version
        or receipt.input_control_generation != snapshot.control_generation
        or receipt.snapshot_digest != snapshot.snapshot_digest
        or receipt.result != result
        or any(getattr(receipt, field) != getattr(snapshot, field) for field in _TURN_IDENTITY)
    ):
        raise MessagingError(Code.INVALID_INPUT)


class WorkerUnitOfWork:
    def __init__(self, connection: AsyncConnection, claim: JobClaim) -> None:
        self._connection = connection
        self._claim = claim
        self._task = asyncio.current_task()
        self._closed = False
        self._failed = False

    def _assert_active(self) -> None:
        if (
            self._closed
            or self._failed
            or self._task is not asyncio.current_task()
            or _active.get() is not self
            or _owner_active.get() is not None
            or not self._connection.in_transaction()
        ):
            raise MessagingError(Code.TRANSACTION_STATE)

    @property
    def claim(self) -> JobClaim:
        self._assert_active()
        return self._claim

    async def _check(self) -> None:
        self._assert_active()
        await physical_transaction(self._connection)
        binding = (
            (
                await self._connection.execute(
                    text("""
                SELECT current_setting('asm.actor_kind', true) AS kind,
                       nullif(current_setting('asm.actor_id', true), '') AS actor,
                       current_setting('asm.workspace_id', true) AS workspace,
                       current_setting('asm.context_xid', true) AS context_xid,
                       pg_current_xact_id_if_assigned()::text AS xid
            """)
                )
            )
            .mappings()
            .one()
        )
        if (
            binding["kind"] != "worker_job"
            or binding["actor"] is not None
            or binding["workspace"] != str(self._claim.workspace_id)
            or not binding["xid"]
            or binding["xid"] != binding["context_xid"]
        ):
            raise MessagingError(Code.TRANSACTION_STATE)

    async def _execute(self, sql: str, extra: dict[str, object] | None = None) -> Any:
        try:
            await self._check()
            return await call(
                self._connection,
                sql,
                {
                    "job": self._claim.job_id,
                    "token": self._claim.claim_token,
                    **(extra or {}),
                },
            )
        except BaseException:
            self._failed = True
            raise

    async def ai_runtime(
        self,
        operation: str,
        payload: dict[str, object],
        *,
        delivery: bool = False,
        provider_session: UUID | None = None,
    ) -> Any:
        """Closed DB-only capability, using this admitted job, never payload authority."""
        if operation not in {
            "ENQUEUE",
            "PREPARE",
            "AUTHORIZE",
            "READ",
            "DELIVERY_READ",
            "RESERVE",
            "COMPLETE",
            "COMMIT",
            "STOP",
        }:
            raise MessagingError(Code.INVALID_INPUT)
        if type(delivery) is not bool or (operation == "STOP" and not delivery):
            raise MessagingError(Code.INVALID_INPUT)
        if provider_session is not None:
            require_uuid(provider_session)
            if not delivery:
                raise MessagingError(Code.NOT_ALLOWED)
            return await self._execute(
                "SELECT platform.ai_provider_command(:session,:job,:token,:operation,CAST(:payload AS jsonb))",
                {
                    "session": provider_session,
                    "operation": operation,
                    "payload": json.dumps(payload, allow_nan=False),
                },
            )
        capability = "ai_delivery_command" if delivery else "ai_runtime_command"
        return await self._execute(
            f"SELECT platform.{capability}(:job,:token,:operation,CAST(:payload AS jsonb))",
            {"operation": operation, "payload": json.dumps(payload, allow_nan=False)},
        )

    async def knowledge_query_reserve(self, run: UUID, pin: dict[str, Any]) -> Any:
        require_uuid(run)
        return await self._execute(
            "SELECT platform.knowledge_query_reserve(:job,:token,:run,CAST(:pin AS jsonb))",
            {"run": run, "pin": json.dumps(pin, allow_nan=False)},
        )

    async def continue_service_intents(
        self, run: UUID, stage: str, payload: dict[str, object]
    ) -> object:
        require_uuid(run)
        return await self._execute(
            "SELECT platform.service_request_agent_continue(:job,:token,:run,:stage,CAST(:payload AS jsonb))",
            {"run": run, "stage": stage, "payload": json.dumps(payload, allow_nan=False)},
        )

    async def commit_telegram_service_request(
        self,
        run: UUID,
        probe: "TelegramProbe",
        observation: dict[str, object],
        result: dict[str, object],
    ) -> Any:
        return await self._commit_telegram_intake(
            "TELEGRAM_PREPARE_SERVICE_REQUEST", run, probe, observation, result
        )

    async def commit_telegram_cover_up_handoff(
        self,
        run: UUID,
        probe: "TelegramProbe",
        observation: dict[str, object],
        result: dict[str, object],
    ) -> Any:
        return await self._commit_telegram_intake(
            "TELEGRAM_COVER_UP_HANDOFF", run, probe, observation, result
        )

    async def _commit_telegram_intake(
        self,
        operation: str,
        run: UUID,
        probe: "TelegramProbe",
        observation: dict[str, object],
        result: dict[str, object],
    ) -> Any:
        require_uuid(run)
        payload = {
            "run_id": str(run),
            "generation": probe.generation,
            "version": probe.observation_version,
            "observation": observation,
            "result": result,
        }
        return await self._execute(
            "SELECT platform.ai_delivery_command(:job,:token,:operation,CAST(:payload AS jsonb))",
            {"operation": operation, "payload": json.dumps(payload, allow_nan=False)},
        )

    async def scheduling_intent(self, run: UUID, stage: str, payload: dict[str, object]) -> Any:
        require_uuid(run)
        return await self._execute(
            "SELECT platform.scheduling_intent_command(:job,:token,:run,:stage,CAST(:payload AS jsonb))",
            {"run": run, "stage": stage, "payload": json.dumps(payload, allow_nan=False)},
        )

    async def knowledge_query_apply(
        self, run: UUID, call_id: UUID, ticket: UUID, vectors: list[list[float]]
    ) -> Any:
        for value in (run, call_id, ticket):
            require_uuid(value)
        return await self._execute(
            "SELECT platform.knowledge_query_apply(:job,:token,:run,:call,:ticket,CAST(:vectors AS jsonb))",
            {
                "run": run,
                "call": call_id,
                "ticket": ticket,
                "vectors": json.dumps(vectors, allow_nan=False),
            },
        )

    async def knowledge_runtime_read(self, run: UUID, pin: dict[str, Any]) -> Any:
        require_uuid(run)
        return await self._execute(
            "SELECT platform.knowledge_runtime_read(:job,:token,:run,CAST(:pin AS jsonb))",
            {"run": run, "pin": json.dumps(pin, allow_nan=False)},
        )

    async def _portfolio_command(self, sql: str, extra: dict[str, object]) -> Any:
        try:
            return await self._execute(sql, extra)
        except DBAPIError as error:
            if getattr(error.orig, "sqlstate", None) != "P2901":
                raise
            primary = getattr(getattr(error.orig, "diag", None), "message_primary", None)
            code = (
                {
                    "ACCESS_DENIED": Code.ACCESS_DENIED,
                    "NOT_ALLOWED": Code.NOT_ALLOWED,
                    "SESSION_NOT_ALLOWED": Code.NOT_ALLOWED,
                    "SOURCE_STALE": Code.AI_STALE,
                    "BUDGET_EXHAUSTED": Code.AI_BUDGET,
                    "WIRE_LIMIT": Code.AI_BUDGET,
                    "ANALYSIS_UNAVAILABLE": Code.AI_INCOMPLETE,
                    "INVALID_INPUT": Code.INVALID_INPUT,
                    "NOT_FOUND": Code.NOT_FOUND,
                }.get(primary)
                if type(primary) is str
                else None
            )
            if code is None:
                raise
            raise MessagingError(code) from None

    async def portfolio_query_reserve(self, run: UUID, pin: dict[str, Any]) -> Any:
        require_uuid(run)
        return await self._portfolio_command(
            "SELECT platform.portfolio_query_reserve(:job,:token,:run,CAST(:pin AS jsonb))",
            {"run": run, "pin": json.dumps(pin, allow_nan=False)},
        )

    async def turn_vision(
        self,
        operation: Literal["RESERVE", "DISPATCH", "APPLY"],
        run: UUID,
        analysis: UUID | None = None,
        ticket: UUID | None = None,
    ) -> Any:
        require_uuid(run)
        return await self._portfolio_command(
            "SELECT platform.turn_vision(:job,:token,:run,:operation,:analysis,:ticket)",
            {"run": run, "operation": operation, "analysis": analysis, "ticket": ticket},
        )

    async def portfolio_query_apply(
        self, run: UUID, call_id: UUID, ticket: UUID, vectors: list[list[float]]
    ) -> Any:
        for value in (run, call_id, ticket):
            require_uuid(value)
        return await self._portfolio_command(
            "SELECT platform.portfolio_query_apply(:job,:token,:run,:call,:ticket,CAST(:vectors AS jsonb))",
            {
                "run": run,
                "call": call_id,
                "ticket": ticket,
                "vectors": json.dumps(vectors, allow_nan=False),
            },
        )

    async def portfolio_runtime_read(self, run: UUID, pin: dict[str, Any]) -> Any:
        require_uuid(run)
        return await self._portfolio_command(
            "SELECT platform.portfolio_runtime_read(:job,:token,:run,CAST(:pin AS jsonb))",
            {"run": run, "pin": json.dumps(pin, allow_nan=False)},
        )

    async def process_inbox(self) -> InboxProcessingResult | MutationInboxProcessingResult:
        capability = "messaging_process_inbox"
        if await self._execute(
            "SELECT to_regprocedure('platform.quote_process_inbox(uuid,uuid)') IS NOT NULL"
        ):
            capability = "quote_process_inbox"
        return parse_inbox_result(
            await self._execute(f"SELECT platform.{capability}(:job, :token)")
        )

    async def begin_send(self) -> SendPermit | TerminalRejection:
        result = await self._execute("SELECT platform.messaging_begin_send(:job, :token)")
        if result["code"] == "PERMITTED":
            return SendPermit.model_validate(result)
        return TerminalRejection.model_validate(result)

    async def retry(self, code: Code, retryable: bool) -> dict[str, object]:
        if type(code) is not Code or type(retryable) is not bool:
            raise MessagingError(Code.INVALID_INPUT)
        return cast(
            dict[str, object],
            await self._execute(
                "SELECT platform.messaging_retry(:job, :token, :error, :retryable)",
                {"error": code.value, "retryable": retryable},
            ),
        )


class MessagingDatabase:
    def __init__(
        self, engine: AsyncEngine, *, barrier: Barrier | None = None, environment: str | None = None
    ) -> None:
        if engine.url.drivername != "postgresql+psycopg" or engine.url.username != "asm_runtime":
            raise MessagingError(Code.ACCESS_DENIED)
        self._engine = engine
        self._barrier = barrier
        self._guards_enabled = (
            environment if environment is not None else os.environ.get("ASM_ENVIRONMENT")
        ) in {"LOCAL", "TEST"}
        self._claim_scan: dict[str, ScanStep] = {}
        self._recovery_scan: ScanStep | None = None

    async def checkpoint(self, name: str) -> None:
        if self._barrier is not None:
            await self._barrier(name)

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncConnection]:
        if _owner_active.get() is not None or worker_active():
            raise MessagingError(Code.TRANSACTION_STATE)
        async with self._engine.connect() as connection, connection.begin():
            driver = (await connection.get_raw_connection()).driver_connection
            if not isinstance(driver, PsycopgAsyncConnection) or driver.autocommit:
                raise MessagingError(Code.TRANSACTION_STATE)
            if await call(connection, "SELECT current_user", {}) != "asm_runtime":
                raise MessagingError(Code.ACCESS_DENIED)
            await physical_transaction(connection)
            if await call(connection, "SHOW transaction_isolation", {}) != "read committed":
                raise MessagingError(Code.TRANSACTION_STATE)
            await connection.execute(text("SET LOCAL statement_timeout = '5s'"))
            await connection.execute(text("SET LOCAL lock_timeout = '2s'"))
            yield connection
            await physical_transaction(connection)

    async def complete_embedding(
        self, call_id: UUID, ticket: UUID, outcome: dict[str, Any]
    ) -> dict[str, Any]:
        # Accounting after HTTP has only a hashed private ticket. Applying vectors
        # remains a separate admitted job capability with all fresh guards.
        from asm.knowledge.repository import complete_embedding as record_embedding

        if not self._guards_enabled:
            raise MessagingError(Code.NOT_ALLOWED)
        require_uuid(call_id)
        require_uuid(ticket)
        async with self._transaction() as connection:
            result = await record_embedding(connection, call_id, ticket, outcome)
        return result

    async def complete_vision(
        self, analysis: UUID, ticket: UUID, outcome: dict[str, Any]
    ) -> dict[str, Any]:
        from asm.portfolio.repository import complete_vision

        if not self._guards_enabled:
            raise MessagingError(Code.NOT_ALLOWED)
        require_uuid(analysis)
        require_uuid(ticket)
        async with self._transaction() as connection:
            return await complete_vision(connection, analysis, ticket, outcome)

    async def ingest_event(
        self,
        trusted_source: TrustedSource,
        event: NormalizedEventV1,
        correlation_id: UUID,
    ) -> InboxReceipt:
        if type(trusted_source) is not TrustedSource or type(event) is not NormalizedEventV1:
            raise MessagingError(Code.INVALID_INPUT)
        trusted_source.validate()
        require_uuid(correlation_id)
        if (event.provider, event.bot_identity) != (
            trusted_source.provider,
            trusted_source.bot_identity,
        ):
            raise MessagingError(Code.ACCESS_DENIED)
        async with self._transaction() as connection:
            result = InboxReceipt.model_validate(
                await call(
                    connection,
                    "SELECT platform.messaging_ingest(:provider, :bot, CAST(:event AS jsonb), :correlation)",
                    {
                        "provider": trusted_source.provider,
                        "bot": trusted_source.bot_identity,
                        "event": event.encoded(),
                        "correlation": correlation_id,
                    },
                )
            )
            await self.checkpoint("ingest_before_commit")
        await self.checkpoint("ingest_after_commit")
        return result

    async def claim_job(self, worker_id: str, *, ai: bool = False) -> JobClaim | None:
        identifier(worker_id)
        if type(ai) is not bool:
            raise MessagingError(Code.INVALID_INPUT)
        capability = "ai_delivery_claim" if ai else "messaging_claim"
        scan = self._claim_scan.get(worker_id)
        for _ in range(100):
            async with self._transaction() as connection:
                result = ScanStep.model_validate(
                    await call(
                        connection,
                        f"SELECT platform.{capability}(:worker, :until, :at, :id)",
                        {"worker": worker_id, **self._scan_parameters(scan)},
                    )
                )
                claim = result.claimed_job() if result.step == "CLAIMED" else None
            # Only advance after a confirmed commit. A failed commit is not idle success.
            if result.step == "END":
                self._claim_scan.pop(worker_id, None)
                return None
            self._check_scan_position(result)
            scan = result
            self._claim_scan[worker_id] = scan
            if len(self._claim_scan) > 128:
                self._claim_scan.pop(next(iter(self._claim_scan)))
            if claim is not None:
                # A successful public call starts a fresh page next time. Only
                # the bounded BUSY/terminal prefix needs continuation between calls.
                self._claim_scan.pop(worker_id, None)
                return claim
        return None

    @staticmethod
    def _scan_parameters(scan: ScanStep | None) -> dict[str, object]:
        return {
            "until": scan.scan_until if scan else None,
            "at": scan.at if scan else None,
            "id": scan.id if scan else None,
        }

    @staticmethod
    def _check_scan_position(scan: ScanStep) -> None:
        if scan.at is None or scan.id is None:
            raise MessagingError(Code.INVALID_INPUT)

    @asynccontextmanager
    async def admit_job(self, job_id: UUID, claim_token: UUID) -> AsyncIterator[WorkerUnitOfWork]:
        require_uuid(job_id)
        require_uuid(claim_token)
        async with self._transaction() as connection:
            # Caller-supplied workspace/entity/kind fields are never used for admission.
            claim = parse_claim(
                await call(
                    connection,
                    "SELECT platform.messaging_admit(:job, :token)",
                    {"job": job_id, "token": claim_token},
                )
            )
            unit = WorkerUnitOfWork(connection, claim)
            token = _active.set(unit)
            try:
                await unit._check()
                yield unit
                await unit._check()
            finally:
                unit._closed = True
                _active.reset(token)

    async def process_inbox(
        self, claim: JobClaim
    ) -> InboxProcessingResult | MutationInboxProcessingResult:
        try:
            async with self.admit_job(claim.job_id, claim.claim_token) as unit:
                result = await unit.process_inbox()
                await self.checkpoint("process_before_commit")
        except MessagingError as error:
            if error.code != Code.STALE_CLAIM:
                raise
            # A concurrent winner can commit while admission waits. Re-read only
            # that winning terminal claim in a fresh physical transaction.
            async with self._transaction() as connection:
                params: dict[str, object] = {"job": claim.job_id, "claim": claim.claim_token}
                if await call(
                    connection,
                    "SELECT to_regprocedure('platform.quote_process_replay(uuid,uuid)') IS NOT NULL",
                    {},
                ):
                    reply = await call(
                        connection, "SELECT platform.quote_process_replay(:job,:claim)", params
                    )
                    if reply is not None:
                        return InboxProcessingResult.model_validate(reply)
                # Historical migration test lanes retain their old capabilities;
                # readiness still rejects those schemas for the current server.
                available = await call(
                    connection,
                    "SELECT to_regprocedure('platform.material_processing_replay(uuid,uuid)') IS NOT NULL",
                    {},
                )
                if not available:
                    raise error
                saved = await call(
                    connection,
                    "SELECT platform.material_processing_replay(:job,:claim)",
                    {"job": claim.job_id, "claim": claim.claim_token},
                )
            if saved is None:
                raise
            return MutationInboxProcessingResult.model_validate(saved)
        await self.checkpoint("process_after_commit")
        return result

    async def begin_send(self, claim: JobClaim) -> SendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            result = await unit.begin_send()
            await self.checkpoint("start_before_commit")
        # This is the only method returning a usable permit to the worker.
        await self.checkpoint("start_after_commit")
        return result

    async def telegram_probe(self, claim: JobClaim) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            result = await unit._execute("SELECT platform.telegram_worker_probe(:job, :token)")
            return TelegramProbe.model_validate(result) if result is not None else None

    async def register_checkout_shop(
        self, workspace: UUID, business: UUID, shop: str, return_url: str
    ) -> bool:
        async with self._transaction() as connection:
            registered = await call(
                connection,
                "SELECT platform.payment_checkout_register_test_shop(:workspace,:business,:shop,:return_url)",
                {
                    "workspace": workspace,
                    "business": business,
                    "shop": shop,
                    "return_url": return_url,
                },
            )
            return registered is True

    async def receive_payment_notification(self, shop: str, event: str, object_id: str) -> bool:
        async with self._transaction() as connection:
            result = await call(
                connection,
                "SELECT platform.payment_reconciliation_receive(:shop,:event,:object_id)",
                {"shop": shop, "event": event, "object_id": object_id},
            )
            return result is True

    async def claim_payment_reconciliation(
        self, shops: dict[tuple[UUID, UUID], str]
    ) -> PaymentReconciliationClaim | None:
        result = await self._claim_for_test_shops("payment_reconciliation_claim", shops)
        return PaymentReconciliationClaim.model_validate(result) if result is not None else None

    async def _claim_for_test_shops(
        self,
        capability: Literal["payment_reconciliation_claim", "payment_refund_claim"],
        shops: dict[tuple[UUID, UUID], str],
    ) -> Any:
        configured = [
            {"workspace_id": str(workspace), "business_id": str(business), "shop_id": shop}
            for (workspace, business), shop in shops.items()
        ]
        async with self._transaction() as connection:
            return await call(
                connection,
                f"SELECT platform.{capability}(CAST(:shops AS jsonb))",
                {"shops": json.dumps(configured)},
            )

    async def finish_payment_reconciliation(
        self, claim: PaymentReconciliationClaim, observation: dict[str, object] | None
    ) -> None:
        async with self._transaction() as connection:
            await call(
                connection,
                "SELECT platform.payment_reconciliation_finish(:id,:lease,CAST(:observation AS jsonb))",
                {
                    "id": claim.id,
                    "lease": claim.lease_token,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )

    async def claim_refund(self, shops: dict[tuple[UUID, UUID], str]) -> RefundClaim | None:
        result = await self._claim_for_test_shops("payment_refund_claim", shops)
        return RefundClaim.model_validate(result) if result is not None else None

    async def begin_refund(
        self, claim: RefundClaim, payment: dict[str, object], refunds: list[dict[str, object]]
    ) -> RefundLookup | RefundSend | None:
        async with self._transaction() as connection:
            result = await call(
                connection,
                "SELECT platform.payment_refund_begin(:id,:lease,CAST(:payment AS jsonb),CAST(:refunds AS jsonb))",
                {
                    "id": claim.id,
                    "lease": claim.lease_token,
                    "payment": json.dumps(payment),
                    "refunds": json.dumps(refunds),
                },
            )
        if result is None:
            return None
        model = RefundLookup if "provider_id" in result else RefundSend
        return model.model_validate(result)

    async def finish_refund(
        self, claim: RefundClaim, observation: dict[str, object] | None
    ) -> None:
        async with self._transaction() as connection:
            await call(
                connection,
                "SELECT platform.payment_refund_finish(:id,:lease,CAST(:observation AS jsonb))",
                {
                    "id": claim.id,
                    "lease": claim.lease_token,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )

    async def apply_paid_hold(self, claim: JobClaim) -> None:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            await unit._execute("SELECT platform.scheduling_apply_paid_hold(:job,:token)")

    async def project_fiscal_receipts(self) -> bool:
        async with self._transaction() as connection:
            return bool(await call(connection, "SELECT platform.fiscal_receipt_project(32)", {}))

    async def appointment_reminder_probe(self, claim: JobClaim) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim:
                raise MessagingError(Code.STALE_CLAIM)
            raw = await unit._execute("SELECT platform.appointment_reminder_probe(:job,:token)")
            return TelegramProbe.model_validate(raw) if raw is not None else None

    async def begin_appointment_reminder(
        self, claim: JobClaim, probe: "TelegramProbe | None", observation: dict[str, object] | None
    ) -> SendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim:
                raise MessagingError(Code.STALE_CLAIM)
            raw = await unit._execute(
                "SELECT platform.appointment_reminder_begin(:job,:token,:generation,:version,CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe else None,
                    "version": probe.observation_version if probe else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            if raw["code"] == "PERMITTED":
                return SendPermit.model_validate(raw)
            return TerminalRejection.model_validate(raw)

    async def scheduled_reminder_probe(self, claim: JobClaim) -> "ClientQuestionRoute | None":
        from asm.messaging.followups import ClientQuestionRoute

        capability = _SCHEDULED_REMINDER_FUNCTIONS[claim.kind]
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim:
                raise MessagingError(Code.STALE_CLAIM)
            raw = await unit._execute(f"SELECT platform.{capability}_probe(:job,:token)")
            return ClientQuestionRoute.model_validate(raw) if raw is not None else None

    async def begin_scheduled_reminder(
        self, claim: JobClaim, probe: "TelegramProbe | None", observation: dict[str, object] | None
    ) -> SendPermit | TerminalRejection:
        capability = _SCHEDULED_REMINDER_FUNCTIONS[claim.kind]
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim:
                raise MessagingError(Code.STALE_CLAIM)
            raw = await unit._execute(
                f"SELECT platform.{capability}_begin(:job,:token,:generation,:version,CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe else None,
                    "version": probe.observation_version if probe else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            if raw["code"] == "PERMITTED":
                return SendPermit.model_validate(raw)
            return TerminalRejection.model_validate(raw)

    async def paid_hold_send_probe(self, claim: JobClaim) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.paid_hold_send_probe(:job,:token)")
            return TelegramProbe.model_validate(raw) if raw is not None else None

    async def begin_paid_hold_send(
        self, claim: JobClaim, probe: "TelegramProbe | None", observation: dict[str, object] | None
    ) -> SendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.paid_hold_send_begin(:job,:token,:generation,:version,CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe else None,
                    "version": probe.observation_version if probe else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            if raw["code"] == "PERMITTED":
                return SendPermit.model_validate(raw)
            return TerminalRejection.model_validate(raw)

    async def checkout_provider_begin(
        self, claim: JobClaim, shops: dict[str, str], *, telegram_allowed: bool
    ) -> Any:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            return await unit._execute(
                "SELECT platform.payment_checkout_provider_begin(:job,:token,CAST(:shops AS jsonb),:telegram_allowed)",
                {"shops": json.dumps(shops), "telegram_allowed": telegram_allowed},
            )

    async def checkout_provider_finish(
        self, claim: JobClaim, result: dict[str, str | None] | None
    ) -> bool:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            ready = await unit._execute(
                "SELECT platform.payment_checkout_provider_finish(:job,:token,CAST(:result AS jsonb))",
                {"result": json.dumps(result) if result is not None else None},
            )
            return ready is True

    async def checkout_send_probe(self, claim: JobClaim) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.payment_checkout_send_probe(:job,:token)")
            return TelegramProbe.model_validate(raw) if raw is not None else None

    async def begin_checkout_send(
        self, claim: JobClaim, probe: "TelegramProbe | None", observation: dict[str, object] | None
    ) -> SendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.payment_checkout_send_begin(:job,:token,:generation,:version,CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe else None,
                    "version": probe.observation_version if probe else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            result = (
                SendPermit.model_validate(raw)
                if raw["code"] == "PERMITTED"
                else TerminalRejection.model_validate(raw)
            )
        return result

    async def quote_send_probe(self, claim: QuoteSendJobClaim) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim:
                raise MessagingError(Code.STALE_CLAIM)
            raw = await unit._execute("SELECT platform.quote_send_probe(:job, :token)")
            return TelegramProbe.model_validate(raw) if raw is not None else None

    async def begin_quote_send(
        self,
        claim: QuoteSendJobClaim,
        probe: "TelegramProbe | None",
        observation: dict[str, object] | None,
    ) -> QuoteSendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.quote_send_begin(:job, :token, :generation, :version, CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe is not None else None,
                    "version": probe.observation_version if probe is not None else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            result = (
                QuoteSendPermit.model_validate(raw)
                if raw["code"] == "PERMITTED"
                else TerminalRejection.model_validate(raw)
            )
            if isinstance(result, QuoteSendPermit) and (
                result.job_id,
                result.claim_token,
                result.workspace_id,
                result.connection_id,
                result.quote_id,
            ) != (
                claim.job_id,
                claim.claim_token,
                claim.workspace_id,
                claim.connection_id,
                claim.quote_id,
            ):
                raise MessagingError(Code.NOT_ALLOWED)
            await self.checkpoint("start_before_commit")
        await self.checkpoint("start_after_commit")
        return result

    async def telegram_begin_send(
        self, claim: JobClaim, probe: "TelegramProbe", observation: dict[str, object]
    ) -> SendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.telegram_begin_send(:job, :token, :generation, :version, CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation,
                    "version": probe.observation_version,
                    "observation": json.dumps(observation),
                },
            )
            result = (
                SendPermit.model_validate(raw)
                if raw["code"] == "PERMITTED"
                else TerminalRejection.model_validate(raw)
            )
            await self.checkpoint("start_before_commit")
        await self.checkpoint("start_after_commit")
        return result

    async def finish_send(
        self, job_id: UUID, claim_token: UUID, attempt_id: UUID, outcome: SendOutcome
    ) -> FinalizeResult:
        for value in (job_id, claim_token, attempt_id):
            require_uuid(value)
        if type(outcome) is not SendOutcome:
            raise MessagingError(Code.INVALID_INPUT)
        async with self._transaction() as connection:
            # DB reads canonical attempt/outcome first. Exact saved replay needs
            # no live lease; a new mutation admits the claim in this transaction.
            result = FinalizeResult.model_validate(
                await call(
                    connection,
                    "SELECT platform.messaging_finish_send(:job, :token, :attempt, :outcome, :provider_id, :error, :delay)",
                    {
                        "job": job_id,
                        "token": claim_token,
                        "attempt": attempt_id,
                        "outcome": outcome.kind.value,
                        "provider_id": outcome.provider_message_id,
                        "error": outcome.error_code.value if outcome.error_code else None,
                        "delay": outcome.retry_after_seconds,
                    },
                )
            )
            await self.checkpoint("finalize_before_commit")
        await self.checkpoint("finalize_after_commit")
        return result

    async def recover_expired(self, limit: int = 100) -> int:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise MessagingError(Code.INVALID_INPUT)
        recovered = 0
        for _ in range(100):
            async with self._transaction() as connection:
                result = ScanStep.model_validate(
                    await call(
                        connection,
                        "SELECT platform.messaging_recover_expired(:until, :at, :id)",
                        self._scan_parameters(self._recovery_scan),
                    )
                )
            if result.step == "END":
                self._recovery_scan = None
                break
            self._check_scan_position(result)
            self._recovery_scan = result
            if result.step == "RECOVERED":
                recovered += 1
            if recovered == limit:
                break
        return recovered

    async def replay_ai(self, job_id: UUID, claim_token: UUID, payload: dict[str, object]) -> Any:
        require_uuid(job_id)
        require_uuid(claim_token)
        async with self._transaction() as connection:
            return await call(
                connection,
                "SELECT platform.ai_runtime_replay(:job,:token,CAST(:payload AS jsonb))",
                {
                    "job": job_id,
                    "token": claim_token,
                    "payload": json.dumps(payload, allow_nan=False),
                },
            )

    async def enqueue_ai(
        self, claim: JobClaim, provider_session: UUID | None = None
    ) -> UUID | None:
        if provider_session is not None:
            require_uuid(provider_session)
        async with self._transaction() as connection:
            result = await call(
                connection,
                "SELECT platform.ai_delivery_enqueue(:job,:token)"
                if provider_session is None
                else "SELECT platform.ai_provider_enqueue(:session,:job,:token)",
                {"job": claim.job_id, "token": claim.claim_token, "session": provider_session},
            )
            await self.checkpoint("ai_enqueue_before_commit")
        await self.checkpoint("ai_enqueue_after_commit")
        if result in ({"code": "ACCEPTED_QUOTE_TURN"}, {"code": "CLIENT_WITHDRAWAL_TURN"}):
            return None
        return UUID(result["job_id"])

    async def begin_ai_send(
        self, claim: JobClaim, probe: "TelegramProbe | None", observation: dict[str, object] | None
    ) -> AISendPermit | TerminalRejection:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.ai_delivery_begin(:job,:token,:generation,:version,CAST(:observation AS jsonb))",
                {
                    "generation": probe.generation if probe else None,
                    "version": probe.observation_version if probe else None,
                    "observation": json.dumps(observation) if observation is not None else None,
                },
            )
            result = (
                AISendPermit.model_validate(raw)
                if raw["code"] == "PERMITTED"
                else TerminalRejection.model_validate(raw)
            )
            await self.checkpoint("start_before_commit")
        await self.checkpoint("start_after_commit")
        return result

    async def ai_reply_probe(self, claim: JobClaim, run_id: UUID) -> "TelegramProbe | None":
        from asm.telegram.database import TelegramProbe

        require_uuid(run_id)
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.ai_reply_rights_probe(:job,:token,:run)", {"run": run_id}
            )
        return TelegramProbe.model_validate(raw) if raw is not None else None

    async def commit_ai_reply(
        self,
        claim: JobClaim,
        run_id: UUID,
        probe: "TelegramProbe",
        observation: dict[str, object],
        result: dict[str, object],
    ) -> Any:
        require_uuid(run_id)
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute(
                "SELECT platform.ai_reply_rights_commit(:job,:token,:run,:generation,:version,CAST(:observation AS jsonb),CAST(:result AS jsonb))",
                {
                    "run": run_id,
                    "generation": probe.generation,
                    "version": probe.observation_version,
                    "observation": json.dumps(observation, allow_nan=False),
                    "result": json.dumps(result, allow_nan=False),
                },
            )
            await self.checkpoint("ai_reply_before_commit")
        await self.checkpoint("ai_reply_after_commit")
        return raw

    async def replay_context_work(self, job_id: UUID, claim_token: UUID) -> ContextWorkResult:
        require_uuid(job_id)
        require_uuid(claim_token)
        async with self._transaction() as connection:
            # Retained old-schema test lanes have no native capability. This is
            # a bounded historical lookup, not readiness or new worker admission.
            if not await call(
                connection,
                "SELECT to_regprocedure('platform.human_context_work_replay(uuid,uuid)') IS NOT NULL",
                {},
            ):
                raise MessagingError(Code.STALE_CLAIM)
            result = parse_context_work(
                await call(
                    connection,
                    "SELECT platform.human_context_work_replay(:job,:token)",
                    {"job": job_id, "token": claim_token},
                )
            )
            if result.job_id != job_id:
                raise MessagingError(Code.INVALID_INPUT)
        return result

    async def _context_before_admission(self, claim: JobClaim) -> ContextWorkResult | None:
        try:
            result = await self.replay_context_work(claim.job_id, claim.claim_token)
        except MessagingError as error:
            if error.code != Code.STALE_CLAIM:
                raise
            return None
        if result.outbox_id != claim.outbox_id or (
            isinstance(claim, TurnJobClaim)
            and (result.turn_id, result.turn_revision) != (claim.turn_id, claim.turn_revision)
        ):
            raise MessagingError(Code.INVALID_INPUT)
        return result

    async def process_turn(
        self, claim: JobClaim
    ) -> TurnSnapshot | TurnProgress | TurnAdmissionProgress | ConsumerReceipt | ContextWorkResult:
        if isinstance(claim, TurnJobClaim) and claim.step == "TEST_CONSUME":
            try:
                return await self.replay_turn(claim.job_id, claim.claim_token)
            except MessagingError as error:
                if error.code != Code.STALE_CLAIM:
                    raise
            saved = await self._context_before_admission(claim)
            if saved is not None:
                return saved
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.turn_execute(:job, :token)")
            result: TurnSnapshot | TurnProgress | TurnAdmissionProgress | ContextWorkResult
            if raw["code"] == "SNAPSHOT" and _STALE_AI_GENERATION in raw:
                if unit.claim != claim:
                    raise MessagingError(Code.INVALID_INPUT)
                result = _stale_ai_snapshot(raw, claim)
            else:
                result = (
                    parse_context_work(raw)
                    if raw["code"] in CONTEXT_WORK_CODES
                    else parse_snapshot(raw)
                    if raw["code"] == "SNAPSHOT"
                    else parse_turn_progress(raw)
                )
            await self.checkpoint("turn_before_commit")
        await self.checkpoint("turn_after_commit")
        return result

    async def finish_stale_turn(self, claim: TurnJobClaim) -> None:
        """Recheck a refused AI source claim with the existing M3 transition."""
        snapshot = None
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            if unit.claim != claim or claim.step != "TEST_CONSUME":
                raise MessagingError(Code.INVALID_INPUT)
            raw = await unit._execute("SELECT platform.turn_execute(:job, :token)")
            if raw["code"] == "SNAPSHOT" and _STALE_AI_GENERATION in raw:
                snapshot = _stale_ai_snapshot(raw, unit.claim)
            elif raw["code"] in ("STALE", "SUPERSEDED"):
                progress = parse_turn_progress(raw)
                if (progress.job_id, progress.turn_id, progress.turn_revision) != (
                    claim.job_id,
                    claim.turn_id,
                    claim.turn_revision,
                ):
                    raise MessagingError(Code.INVALID_INPUT)
            else:
                # Roll back anything the check prepared for the ordinary M3 consumer.
                raise MessagingError(Code.AI_STALE)
            await self.checkpoint("turn_before_commit")
        await self.checkpoint("turn_after_commit")
        if snapshot is None:
            return

        # M3 finalization admits independently of the snapshot transaction.
        result = consume(snapshot)
        try:
            await self._finalize_turn(claim, result, stale_snapshot=snapshot)
        except SQLAlchemyError as primary:
            try:
                receipt = await self.replay_turn(claim.job_id, claim.claim_token)
            except MessagingError as miss:
                if miss.code == Code.STALE_CLAIM:
                    raise primary from miss
                raise
            _check_stale_receipt(receipt, snapshot, result)

    async def finish_turn(
        self, claim: JobClaim, result: ConsumerResult
    ) -> ConsumerReceipt | TurnProgress | TurnAdmissionProgress | ContextWorkResult:
        require_uuid(claim.job_id)
        require_uuid(claim.claim_token)
        if type(result) is not ConsumerResult:
            raise MessagingError(Code.INVALID_INPUT)
        try:
            return await self.replay_turn(claim.job_id, claim.claim_token)
        except MessagingError as error:
            if error.code != Code.STALE_CLAIM:
                raise
        saved = await self._context_before_admission(claim)
        if saved is not None:
            return saved
        return await self._finalize_turn(claim, result)

    async def _finalize_turn(
        self,
        claim: JobClaim,
        result: ConsumerResult,
        *,
        stale_snapshot: TurnSnapshotV2 | None = None,
    ) -> ConsumerReceipt | TurnProgress | TurnAdmissionProgress | ContextWorkResult:
        async with self._transaction() as connection:
            raw = await call(
                connection,
                "SELECT platform.turn_consumer_finalize(:job, :token, CAST(:result AS jsonb))",
                {
                    "job": claim.job_id,
                    "token": claim.claim_token,
                    "result": result.model_dump_json(),
                },
            )
            receipt = (
                parse_context_work(raw)
                if raw["code"] in CONTEXT_WORK_CODES
                else parse_turn_progress(raw)
                if raw["code"] in ("SUPERSEDED", "NOT_ALLOWED")
                or (raw["code"] == "STALE" and "result" not in raw)
                else ConsumerReceipt.model_validate(raw)
            )
            if stale_snapshot is not None:
                if isinstance(receipt, ConsumerReceipt):
                    _check_stale_receipt(receipt, stale_snapshot, result)
                elif not (
                    isinstance(receipt, (TurnProgress, TurnAdmissionProgress))
                    and receipt.code in ("SUPERSEDED", "STALE")
                    and (receipt.job_id, receipt.turn_id, receipt.turn_revision)
                    == (stale_snapshot.job_id, stale_snapshot.turn_id, stale_snapshot.turn_revision)
                ):
                    raise MessagingError(Code.INVALID_INPUT)
            await self.checkpoint("turn_finalize_before_commit")
        await self.checkpoint("turn_finalize_after_commit")
        return receipt

    async def replay_turn(self, job_id: UUID, claim_token: UUID) -> ConsumerReceipt:
        require_uuid(job_id)
        require_uuid(claim_token)
        async with self._transaction() as connection:
            return ConsumerReceipt.model_validate(
                await call(
                    connection,
                    "SELECT platform.turn_consumer_replay(:job, :token)",
                    {"job": job_id, "token": claim_token},
                )
            )

    def _require_guards(self) -> None:
        # The private capability owns its database-name gate. The shared kernel
        # constructor retains its existing driver/role contract for every caller.
        if not self._guards_enabled or self._engine.url.database not in {"asm_local", "asm_test"}:
            raise MessagingError(Code.NOT_ALLOWED)

    async def request_escalation(
        self, claim: JobClaim
    ) -> EscalationCreationResult | EscalationProgress | ContextWorkResult:
        self._require_guards()
        try:
            return await self.replay_escalation(claim.job_id, claim.claim_token)
        except MessagingError as error:
            if error.code != Code.STALE_CLAIM:
                raise
        saved = await self._context_before_admission(claim)
        if saved is not None:
            return saved
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.escalation_request_for_turn(:job,:token)")
            result = (
                parse_context_work(raw)
                if raw["code"] in CONTEXT_WORK_CODES
                else EscalationCreationResult.model_validate(raw)
                if raw["code"] == "ESCALATED"
                else EscalationProgress.model_validate(raw)
            )
            await self.checkpoint("escalation_create_before_commit")
        await self.checkpoint("escalation_create_after_commit")
        return result

    async def replay_escalation(self, job_id: UUID, claim_token: UUID) -> EscalationCreationResult:
        self._require_guards()
        require_uuid(job_id)
        require_uuid(claim_token)
        async with self._transaction() as connection:
            return EscalationCreationResult.model_validate(
                await call(
                    connection,
                    "SELECT platform.escalation_request_replay(:job,:token)",
                    {"job": job_id, "token": claim_token},
                )
            )

    async def execute_escalation_timer(self, claim: JobClaim) -> EscalationTimerResult:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            result = EscalationTimerResult.model_validate(
                await unit._execute("SELECT platform.escalation_timer_execute(:job,:token)")
            )
            await self.checkpoint("escalation_timer_before_commit")
        await self.checkpoint("escalation_timer_after_commit")
        return result

    async def execute_owner_decision_timer(self, claim: JobClaim) -> None:
        self._require_guards()
        await self.checkpoint("owner_decision_wait_before_record")
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            await unit._execute("SELECT platform.owner_decision_wait_execute(:job,:token)")
            await self.checkpoint("owner_decision_wait_before_commit")

    async def prepare_guarded_turn(
        self, claim: JobClaim
    ) -> GuardedTurnSnapshot | GuardProgress | ContextWorkResult:
        self._require_guards()
        saved = await self._context_before_admission(claim)
        if saved is not None:
            return saved
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.guard_turn_prepare(:job, :token)")
            result = (
                parse_context_work(raw)
                if raw["code"] in CONTEXT_WORK_CODES
                else parse_guarded_snapshot(raw)
                if raw["code"] == "SNAPSHOT"
                else GuardProgress.model_validate(raw)
            )
            await self.checkpoint("guard_prepare_before_commit")
        await self.checkpoint("guard_prepare_after_commit")
        return result

    async def accept_guarded_text(
        self, claim: JobClaim, snapshot_digest: str, exact_text: str
    ) -> GuardReceipt | GuardProgress | ContextWorkResult:
        self._require_guards()
        for value in (claim.job_id, claim.claim_token):
            require_uuid(value)
        result = GuardTextResult(snapshot_digest=snapshot_digest, text=exact_text)
        try:
            return await self.replay_guarded_text(
                claim.job_id, claim.claim_token, snapshot_digest, exact_text
            )
        except MessagingError as error:
            if error.code != Code.STALE_CLAIM:
                raise
        saved = await self._context_before_admission(claim)
        if saved is not None:
            return saved
        async with self._transaction() as connection:
            raw = await call(
                connection,
                "SELECT platform.guard_turn_accept(:job, :token, :digest, :body)",
                {
                    "job": claim.job_id,
                    "token": claim.claim_token,
                    "digest": result.snapshot_digest,
                    "body": result.text,
                },
            )
            receipt = (
                parse_context_work(raw)
                if raw["code"] in CONTEXT_WORK_CODES
                else GuardProgress.model_validate(raw)
                if raw["code"] == "ALREADY_ACCEPTED"
                else GuardReceipt.model_validate(raw)
            )
            await self.checkpoint("guard_accept_before_commit")
        await self.checkpoint("guard_accept_after_commit")
        return receipt

    async def replay_guarded_text(
        self, job_id: UUID, winning_token: UUID, snapshot_digest: str, exact_text: str
    ) -> GuardReceipt:
        self._require_guards()
        for value in (job_id, winning_token):
            require_uuid(value)
        result = GuardTextResult(snapshot_digest=snapshot_digest, text=exact_text)
        async with self._transaction() as connection:
            return GuardReceipt.model_validate(
                await call(
                    connection,
                    "SELECT platform.guard_turn_replay(:job, :token, :digest, :body)",
                    {
                        "job": job_id,
                        "token": winning_token,
                        "digest": result.snapshot_digest,
                        "body": result.text,
                    },
                )
            )

    async def begin_guarded_send(
        self, claim: JobClaim
    ) -> SendPermit | TerminalRejection | ContextWorkResult:
        self._require_guards()
        saved = await self._context_before_admission(claim)
        if saved is not None:
            return saved
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            raw = await unit._execute("SELECT platform.guard_send_begin(:job, :token)")
            result = (
                parse_context_work(raw)
                if raw["code"] in CONTEXT_WORK_CODES
                else SendPermit.model_validate(raw)
                if raw["code"] == "PERMITTED"
                else TerminalRejection.model_validate(raw)
            )
            if isinstance(result, SendPermit) and result.provider != "CONTROLLED":
                raise MessagingError(Code.NOT_ALLOWED)
            await self.checkpoint("start_before_commit")
        await self.checkpoint("start_after_commit")
        return result

    async def retry(self, claim: JobClaim, code: Code, retryable: bool = True) -> dict[str, object]:
        async with self.admit_job(claim.job_id, claim.claim_token) as unit:
            return await unit.retry(code, retryable)
