"""Finite TEST browser input through real ingest/claim/owner/runtime capabilities.

Only the existing CONTROLLED knowledge fixture, two named viewports, fixed
text events, delivery of a selected synthetic Quote and the choice of an
issued option for a synthetic accepted work are supported.
"""

import asyncio
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from asm.ai.contracts import IntakeGatewayConfig, ServiceIntentGatewayConfig
from asm.ai.fake import FakeAdapter
from asm.ai.runtime_contracts import IntakeRuntimeReceipt, ServiceIntentRuntimeReceipt
from asm.ai.runtime_settings import IntakeRuntimeSettings
from asm.configuration.models import ActiveProjection
from asm.foundation import create_worker, native_schema_readiness
from asm.intake.templates import template_revision
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import call
from asm.messaging.errors import MessagingError
from asm.messaging.http_service import OwnerAPIRepository, prepare
from asm.messaging.models import OutcomeKind
from asm.messaging.results import (
    AIJobClaim,
    JobClaim,
    QuoteSendJobClaim,
    QuoteSendPermit,
    ScanStep,
    SendPermit,
    SendReceipt,
    parse_claim,
)
from asm.messaging.worker import Worker
from asm.scheduling.commands import TrustedSchedulingClient, issue_offer, select_option
from asm.scheduling.service import SelectedSession
from asm.service_requests.errors import ServiceRequestError
from asm.service_requests.quotes import QuoteDeliveryView
from asm.service_requests.repository import ServiceRequestRepository
from asm.tenancy import AuthenticatedAccount, TenantDatabase
from m2_4_browser_fixture import bot, route
from m2_4_browser_worker import KnowledgeBrowserKernel, event, guard, knowledge_config
from provision_local_auth import PrivateArgumentParser, ProvisioningError
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

INPUTS = {
    "seed": "Synthetic intake seed",
    "collect": "Synthetic intake flower forearm",
    "collect-sized": "Synthetic intake flower forearm 8 cm",
    "complex": "Synthetic intake cover up",
    "ambiguous": "Synthetic intake flower and swallow, shared size unclear",
    "second": "Synthetic intake separate swallow shoulder",
    "late-size": "Synthetic intake for the first work, flower size 12 cm",
    "late-cover-up": "Synthetic intake for the first flower, size 12 cm, covering an old tattoo",
    "complex-message": "I forgot to say, this flower will cover an old tattoo",
    "assess-first": "Synthetic assessment flower forearm 8 cm linework",
    "assess-second": "Synthetic assessment separate swallow shoulder linework",
    "price-first": "Synthetic price flower forearm 20 mm linework",
    "price-second": "Synthetic price separate swallow shoulder linework",
    "price-size": "The swallow will be 21 mm",
    "price-oversize": "The swallow will be 100,1 cm",
    "quote-second": "Synthetic quote separate swallow shoulder 101 mm linework",
    "agent-first": "Хочу татуировку: роза, место — предплечье, 20 мм, стиль лайнворк",
    "agent-start-second": "Отдельная татуировка: ласточка",
    "agent-second": "Для второй татуировки: место — плечо, 101 мм, стиль лайнворк.",
    "agent-exclude-first": "Это не для тату „роза“. У второй работы уточняю размер: 21 мм.",
    "agent-correct-first": "Для тату „роза“ уточняю размер: 21 мм",
    "agent-same-title": "На другом месте хочу отдельную татуировку: роза, место — плечо, 21 мм, стиль лайнворк",
    "pilot-cover-up": "Хочу перекрыть старую татуировку: пион, место — плечо.",
}
PILOT_QUESTION = (
    "Пришлите фото старой татуировки при дневном свете, чтобы мастер оценил перекрытие."
)
OWNER_DAY_R1_JOURNEYS = ("quote-day-r1-a", "quote-day-r1-b")
SEED_OWNER_DAY_CLIENTS = "seed-owner-day-clients"
BOOKING_JOURNEYS = {
    "quote-booking",
    "quote-reschedule",
    "quote-day",
    "quote-paid-hold",
    "quote-manual-payment",
    *OWNER_DAY_R1_JOURNEYS,
}
QUOTE_JOURNEYS = {
    "quote-delivery",
    "quote-guard",
    "quote-acceptance",
    "quote-clarification",
    "quote-agent",
    "quote-pilot",
    *BOOKING_JOURNEYS,
}
AGENT_OPERATIONS = {
    "agent-first": ("prepare_service_request",),
    "agent-start-second": (),
    "agent-second": ("prepare_service_request", "request_owner_decision"),
    "agent-exclude-first": ("prepare_service_request",),
    "agent-correct-first": ("prepare_service_request",),
    "agent-same-title": ("prepare_service_request",),
}
QUOTE_OPERATIONS = {"deliver-quote": OutcomeKind.SUCCESS, "lose-quote-ack": OutcomeKind.UNKNOWN}
QUOTE_REPLIES = {"agree-quote", "repeat-agreement", "ambiguous-agreement", "decline-quote"}
QUOTE_HISTORY = "page-reply-history"
BOOKING_OPERATIONS = {"booking-offer", "booking-select"}
VALUES = {
    "collect": (("idea", "flower"), ("placement", "forearm")),
    "collect-sized": (("idea", "flower"), ("placement", "forearm"), ("approximate_size", "8 cm")),
    "second": (("idea", "swallow"), ("placement", "shoulder")),
    "late-size": (("approximate_size", "12 cm"),),
    "late-cover-up": (("approximate_size", "12 cm"),),
    "assess-first": (
        ("idea", "flower"),
        ("placement", "forearm"),
        ("approximate_size", "8 cm"),
        ("style", "linework"),
    ),
    "assess-second": (("idea", "swallow"), ("placement", "shoulder"), ("style", "linework")),
    "price-first": (
        ("idea", "flower"),
        ("placement", "forearm"),
        ("approximate_size", "20 mm"),
        ("style", "linework"),
    ),
    "price-second": (("idea", "swallow"), ("placement", "shoulder"), ("style", "linework")),
    "price-size": (("approximate_size", "21 mm"),),
    "price-oversize": (("approximate_size", "100,1 cm"),),
    "quote-second": (
        ("idea", "swallow"),
        ("placement", "shoulder"),
        ("approximate_size", "101 mm"),
        ("style", "linework"),
    ),
}
VALUES["agent-first"] = (
    ("idea", "роза"),
    ("placement", "предплечье"),
    ("approximate_size", "20 мм"),
    ("style", "лайнворк"),
)
VALUES["agent-start-second"] = (("idea", "ласточка"),)
VALUES["agent-second"] = (
    ("placement", "плечо"),
    ("approximate_size", "101 мм"),
    ("style", "лайнворк"),
)
VALUES["agent-correct-first"] = (("approximate_size", "21 мм"),)
VALUES["agent-exclude-first"] = (("approximate_size", "21 мм"),)
VALUES["agent-same-title"] = (
    ("idea", "роза"),
    ("placement", "плечо"),
    ("approximate_size", "21 мм"),
    ("style", "лайнворк"),
)
VALUES["pilot-cover-up"] = (("idea", "пион"), ("placement", "плечо"))
CATEGORIES = {
    "pilot-cover-up": "COVER_UP",
    "complex": "COVER_UP",
    "late-cover-up": "COVER_UP",
    "complex-message": "COVER_UP",
    "ambiguous": "AMBIGUOUS",
}


class IntakeFixtureRefused(ProvisioningError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Diagnostic:
    stage: str = "ARGS"
    job_kind: str = "NONE"
    matches_expected: bool = False

    def refusal(self, args, error: Exception) -> str:
        if isinstance(error, IntakeFixtureRefused):
            reason = error.reason
        elif isinstance(error, (MessagingError, ServiceRequestError)):
            reason = error.code.value
        elif isinstance(error, TimeoutError):
            reason = "TIMEOUT"
        elif isinstance(error, SQLAlchemyError):
            reason = "DATABASE_ERROR"
        elif isinstance(error, ValidationError):
            reason = "VALIDATION_FAILED"
        elif isinstance(error, ProvisioningError):
            reason = {
                "ARGS": "INVALID_ARGUMENTS",
                "GUARD": "TEST_GUARD_REFUSED",
                "EXECUTE": "INBOX_PROCESSING_MISMATCH",
            }.get(self.stage, "PROVISIONING_REFUSED")
        else:
            reason = "UNEXPECTED_ERROR"
        operation = args.operation if args is not None else "UNKNOWN"
        journey = args.journey if args is not None else "UNKNOWN"
        variant = args.variant if args is not None else "UNKNOWN"
        line = (
            f"M5_INTAKE_BROWSER_REFUSED:operation={operation};journey={journey};variant={variant};"
            f"stage={self.stage};reason={reason}"
        )
        if self.stage == "CLAIM":
            line += (
                f";job_kind={self.job_kind};matches_expected={str(self.matches_expected).lower()}"
            )
        return line


class IntakeBrowserKernel(KnowledgeBrowserKernel):
    last_inbox_result = None

    async def process_inbox(self, claim):
        self.last_inbox_result = await super().process_inbox(claim)
        return self.last_inbox_result

    async def claim_intake(
        self,
        cutoff: datetime,
        matches: Callable[[JobClaim], bool],
        validate: Callable[[JobClaim], None],
        diagnostic: Diagnostic,
        *,
        ai: bool = False,
        scan_until: datetime | None = None,
    ) -> JobClaim | None:
        capability = "ai_delivery_claim" if ai else "messaging_claim"
        worker_id = "m5-intake-ai" if ai else "m5-intake-work"
        scan = ScanStep(
            step="BUSY",
            scan_until=scan_until or cutoff + timedelta(seconds=30),
            at=cutoff,
            id=UUID(int=0),
        )
        async with self._transaction() as connection:
            for _ in range(100):
                async with connection.begin_nested() as probe:
                    scan = ScanStep.model_validate(
                        await call(
                            connection,
                            f"SELECT platform.{capability}(:worker, :until, :at, :id)",
                            {"worker": worker_id, **self._scan_parameters(scan)},
                        )
                    )
                    if scan.step == "END":
                        return None
                    self._check_scan_position(scan)
                    if scan.step == "CLAIMED":
                        claim = parse_claim(scan.claim)
                        diagnostic.job_kind = claim.kind
                        diagnostic.matches_expected = False
                        if matches(claim):
                            validate(claim)
                            diagnostic.matches_expected = True
                            return claim
                    # A prior journey's reminder can become due inside this
                    # window. Revert foreign leases and candidate terminalization
                    # before continuing the scan in the same TEST transaction.
                    await probe.rollback()
        raise IntakeFixtureRefused("CLAIM_SCAN_LIMIT_EXCEEDED")


class DescriptionOnlyStorage:
    async def get(self, key):
        raise IntakeFixtureRefused("PRIVATE_IMAGE_READ_REFUSED")

    async def close(self):
        pass


class IntakeModel(FakeAdapter):
    def __init__(self, route, service, operation, barrier):
        super().__init__(route, ("reply",))
        self.service, self.operation, self.barrier = service, operation, barrier

    async def complete(self, request):
        await self.barrier()
        response = await super().complete(request)
        contexts = [json.loads(m.text) for m in request.request.messages if m.role == "context"]
        current = next(c for c in contexts if c.get("revision") == "conversation_intake_v1")
        source = current["sources"][-1]
        if source["text"] != INPUTS[self.operation]:
            raise IntakeFixtureRefused("MODEL_SOURCE_MISMATCH")
        facts = [
            dict(
                field=field,
                value=value,
                status="client-stated",
                source=dict(
                    message_id=source["message_id"],
                    source_version=source["source_version"],
                    quote=value,
                    analysis_id=None,
                    analysis_sha256=None,
                ),
                explicit_correction=self.operation
                in {
                    "late-cover-up",
                    "price-oversize",
                    "agent-correct-first",
                    "agent-exclude-first",
                },
            )
            for field, value in VALUES.get(self.operation, ())
        ]
        result = dict(
            kind="reply",
            text="Untrusted synthetic wording",
            reason=None,
            intake=dict(
                service_id=self.service,
                category=CATEGORIES.get(self.operation, "NEW_TATTOO"),
                switch_request=self.operation
                in {
                    "second",
                    "assess-second",
                    "price-second",
                    "quote-second",
                    "agent-start-second",
                    "agent-same-title",
                },
                facts=facts,
            ),
        )
        intents = AGENT_OPERATIONS.get(self.operation, ())
        if intents:
            source_pin = {field: source[field] for field in ("message_id", "source_version")}
            result.update(
                kind="no_reply",
                text=None,
                reason="REQUEST_PREPARATION",
                intents=[{"name": intent, "source": source_pin} for intent in intents],
            )
        return response.model_copy(update={"output_json": json.dumps(result)})


def target():
    url = make_url(os.environ.get("ASM_DATABASE_URL", ""))
    if (
        os.environ.get("ASM_ENVIRONMENT") != "TEST"
        or url.drivername != "postgresql+psycopg"
        or url.username != "asm_runtime"
        or url.database != "asm_test"
        or url.host not in {"postgres", "127.0.0.1", "localhost"}
        or url.query
        or any(
            os.environ.get(k)
            for k in (
                "ASM_MIGRATION_DATABASE_URL",
                "ASM_ADMIN_DATABASE_URL",
                "ASM_NATIVE_TEST_ADMIN_URL",
                "PGPASSWORD",
                "PG_ADMIN_PASSWORD",
                "PG_MIGRATION_PASSWORD",
            )
        )
    ):
        raise IntakeFixtureRefused("ISOLATED_TEST_TARGET_REQUIRED")
    return url


async def seed_owner_day_clients(args, diagnostic):
    """Preseed only the two finite CONTROLLED identities that need a colliding UUID prefix."""
    from m1_3_browser_fixture import guard as guard_provision
    from m1_3_browser_fixture import target as provision_target

    diagnostic.stage = "TARGET"
    url = provision_target()
    if make_url(url).host != "postgres":
        raise IntakeFixtureRefused("ISOLATED_TEST_TARGET_REQUIRED")
    actor, workspace, business = (
        UUID(value) for value in (args.actor, args.workspace, args.business)
    )
    engine = create_async_engine(url, hide_parameters=True, connect_args={"connect_timeout": 3})
    clients = []
    try:
        async with engine.begin() as connection:
            diagnostic.stage = "GUARD"
            await guard_provision(connection)
            scoped = await connection.scalar(
                text("""
                    SELECT EXISTS (
                      SELECT 1 FROM platform.workspace_memberships m
                      JOIN app.channel_connections c ON c.workspace_id=m.workspace_id
                      WHERE m.workspace_id=:workspace AND m.user_account_id=:actor
                        AND m.role='OWNER' AND m.status='ACTIVE'
                        AND c.business_id=:business AND c.provider='CONTROLLED'
                        AND c.bot_identity=:bot AND c.external_connection_id=:route
                    )
                """),
                dict(
                    workspace=workspace,
                    actor=actor,
                    business=business,
                    bot=bot("knowledge"),
                    route=route("knowledge", 0),
                ),
            )
            if not scoped:
                raise IntakeFixtureRefused("OWNER_CONVERSATION_MISMATCH")
            diagnostic.stage = "EXECUTE"
            first = 1 if args.variant == "desktop" else 3
            for offset, journey in enumerate(OWNER_DAY_R1_JOURNEYS):
                scenario = f"{journey}-{args.variant}"
                client = UUID(f"019afc43-0000-7000-8000-{first + offset:012x}")
                identifier = event("knowledge", f"{scenario}-seed", conversation=scenario)
                await connection.execute(
                    text("INSERT INTO app.clients(workspace_id,id) VALUES (:ws,:client)"),
                    dict(ws=workspace, client=client),
                )
                await connection.execute(
                    text("""
                        INSERT INTO app.client_identities(workspace_id,client_id,provider,external_user_id)
                        VALUES (:ws,:client,'CONTROLLED',:external)
                    """),
                    dict(ws=workspace, client=client, external=identifier.sender_id),
                )
                clients.append(str(client))
    finally:
        await engine.dispose()
    return {"client_ids": clients}


async def run(args, diagnostic):
    diagnostic.stage = "TARGET"
    url = target()
    actor, workspace, business = (
        UUID(value) for value in (args.actor, args.workspace, args.business)
    )
    engine = create_async_engine(
        url, hide_parameters=True, pool_size=2, max_overflow=0, connect_args={"connect_timeout": 3}
    )
    worker = None
    try:
        diagnostic.stage = "GUARD"
        await guard(engine)
        async with engine.connect() as c:
            await native_schema_readiness(c)
        tenancy = TenantDatabase(engine)
        kernel = IntakeBrowserKernel(engine, environment="TEST")
        if args.operation == "deliver-pilot-question":
            return await deliver_pilot_question(
                args, diagnostic, engine, tenancy, kernel, actor, workspace
            )
        if (
            args.operation in QUOTE_OPERATIONS
            or args.operation in QUOTE_REPLIES | {QUOTE_HISTORY} | BOOKING_OPERATIONS
        ):
            return await run_quote(
                args, diagnostic, engine, tenancy, kernel, actor, workspace, business
            )

        async def barrier():
            if engine.pool.checkedout() != 0:
                raise IntakeFixtureRefused("DB_CONNECTION_HELD_DURING_MODEL_CALL")

        adapter = ControlledAdapter(environment="TEST", outcome=OutcomeKind.SUCCESS)
        observer = Worker(kernel, adapter)
        diagnostic.stage = "CONFIGURATION"
        cid = UUID(args.conversation) if args.conversation else None
        service_intents = args.operation in AGENT_OPERATIONS or args.operation == "pilot-cover-up"
        commercial = (
            bool(AGENT_OPERATIONS.get(args.operation)) and args.operation != "agent-exclude-first"
        )
        profile = "SYNTHETIC_SERVICE_INTENTS_V1" if service_intents else "SYNTHETIC_INTAKE_V1"
        if args.operation != "seed" and cid is None:
            raise IntakeFixtureRefused("SEEDED_CONVERSATION_REQUIRED")
        service = None
        async with tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()) as unit:
            active = ActiveProjection.model_validate(await unit.configuration_active_read(business))
            if args.operation != "seed":
                if not active.bundle:
                    raise IntakeFixtureRefused("OWNER_PUBLICATION_REQUIRED")
                services = [s.id for s in active.bundle.services if template_revision(s)]
                if len(services) != 1:
                    raise IntakeFixtureRefused("PUBLISHED_TEMPLATE_COUNT_MISMATCH")
                service = services[0]
                admission = await unit._portfolio_execute(
                    "SELECT platform.portfolio_session_admit(:business,:conversation,CAST(:body AS jsonb))",
                    dict(
                        business=business,
                        conversation=cid,
                        body=json.dumps(
                            dict(
                                profile_id=profile,
                                execution="CONTROLLED",
                                eligibility="EVAL_ONLY",
                                max_calls=2,
                                max_cost="1",
                                duration_seconds=120,
                            )
                        ),
                    ),
                )
        if cid is not None:
            diagnostic.stage = "MODEL_SETUP"
            config_type = ServiceIntentGatewayConfig if service_intents else IntakeGatewayConfig
            cfg = config_type.model_validate(
                knowledge_config().model_dump()
                | dict(
                    prompt_revision="conversation_v8" if service_intents else "conversation_v7",
                    schema_revision="conversation_result_v4"
                    if service_intents
                    else "conversation_result_v3",
                )
            )
            model = IntakeModel(cfg.route, service, args.operation, barrier)
            settings = IntakeRuntimeSettings(
                session_id=UUID(admission["session_id"]),
                workspace_id=workspace,
                business_id=business,
                client_id=UUID(admission["client_id"]),
                conversation_id=cid,
                data_profile=profile,
                expires_at=datetime.fromisoformat(admission["expires_at"]),
                max_calls=2,
                max_cost=Decimal(1),
                config=cfg,
            )
            worker = create_worker(
                kernel,
                adapter,
                environment="TEST",
                intake_settings=settings,
                model=lambda: model,
                portfolio_storage=DescriptionOnlyStorage(),
            )
        diagnostic.stage = "INGEST"
        async with engine.connect() as c:
            cutoff = (await c.execute(text("SELECT clock_timestamp()"))).scalar_one()
        scenario = f"{args.journey}-{args.variant}"
        value = replace(
            event(
                "knowledge",
                f"{scenario}-{args.operation}",
                conversation=scenario,
            ),
            text=INPUTS[args.operation],
        )
        correlation = uuid4()
        incoming = await kernel.ingest_event(adapter.source(bot("knowledge")), value, correlation)
        if incoming.code != "ACCEPTED" or incoming.workspace_id != workspace:
            raise IntakeFixtureRefused("FRESH_CANONICAL_INGEST_REQUIRED")
        kernel.question_inbox_id = incoming.inbox_id
        owner_handoff = CATEGORIES.get(args.operation) == "COVER_UP"
        connection_id, seen_observer, ai_claim = None, False, None

        def validate_claim(claim: JobClaim) -> None:
            if claim.workspace_id != workspace:
                raise IntakeFixtureRefused("JOB_WORKSPACE_MISMATCH")
            if claim.kind not in {"PROCESS_INBOX", "PROCESS_TURN", "SEND_AI_TEXT"}:
                raise IntakeFixtureRefused("UNEXPECTED_JOB_KIND")
            if connection_id is None:
                if (
                    claim.kind != "PROCESS_INBOX"
                    or claim.job_id != incoming.job_id
                    or claim.inbox_id != incoming.inbox_id
                ):
                    raise IntakeFixtureRefused("INGEST_JOB_MISMATCH")
            elif claim.connection_id != connection_id or claim.kind == "PROCESS_INBOX":
                raise IntakeFixtureRefused("UNRELATED_JOB")
            if isinstance(claim, AIJobClaim) and (ai_claim is not None or worker is None):
                raise IntakeFixtureRefused("UNEXPECTED_MODEL_JOB")

        async with asyncio.timeout(25):
            for _ in range(512):
                diagnostic.stage = "CLAIM"
                diagnostic.job_kind = "NONE"
                diagnostic.matches_expected = False
                claim = await kernel.claim_intake(
                    cutoff,
                    lambda job: job.correlation_id == correlation,
                    validate_claim,
                    diagnostic,
                    ai=worker is not None,
                )
                if claim is None and worker is not None:
                    claim = await kernel.claim_intake(
                        cutoff,
                        lambda job: job.correlation_id == correlation,
                        validate_claim,
                        diagnostic,
                    )
                if claim is None:
                    await asyncio.sleep(0.025)
                    continue
                if connection_id is None:
                    connection_id = claim.connection_id
                if isinstance(claim, AIJobClaim):
                    ai_claim = claim
                diagnostic.stage = "EXECUTE"
                selected = (
                    observer
                    if worker is None or getattr(claim, "step", None) == "TEST_CONSUME"
                    else worker
                )
                await selected.execute(claim)
                if getattr(claim, "step", None) == "TEST_CONSUME":
                    seen_observer = True
                done = (
                    seen_observer
                    if args.operation == "seed"
                    else seen_observer
                    and ai_claim is not None
                    and (commercial or owner_handoff or kernel.finalized is not None)
                )
                if not done:
                    continue
                diagnostic.stage = "OWNER_READ"
                async with tenancy.transaction(
                    AuthenticatedAccount(actor), workspace, uuid4()
                ) as unit:
                    conversations = await OwnerAPIRepository(unit).conversations(100, None)
                    found = []
                    for conversation in conversations.items:
                        if conversation.business_id != str(business):
                            continue
                        messages = await OwnerAPIRepository(unit).messages(
                            UUID(conversation.conversation_id), 100, None
                        )
                        if any(
                            m.message_id == str(kernel.question_message_id) for m in messages.items
                        ):
                            found.append(conversation)
                    if len(found) != 1 or cid is not None and found[0].conversation_id != str(cid):
                        raise IntakeFixtureRefused("OWNER_CONVERSATION_MISMATCH")
                    cid = UUID(found[0].conversation_id)
                    summary = await unit.intake_owner(business, cid, "READ", "", {})
                commercial_result = {}
                if args.operation != "seed":
                    diagnostic.stage = "REPLAY"
                    receipt = await worker.ai.database.replay(ai_claim, cfg)
                    if len(model.requests) != 1:
                        raise IntakeFixtureRefused("DURABLE_MODEL_RESULT_MISMATCH")
                    if service_intents:
                        expected_kind = (
                            "handoff" if owner_handoff else "no_reply" if commercial else "reply"
                        )
                        if (
                            not isinstance(receipt, ServiceIntentRuntimeReceipt)
                            or receipt.result.kind != expected_kind
                            or (receipt.service_intents is not None) != commercial
                        ):
                            raise IntakeFixtureRefused("DURABLE_MODEL_RESULT_MISMATCH")
                        if receipt.service_intents is not None:
                            commercial_result["service_intents"] = (
                                receipt.service_intents.model_dump(mode="json")
                            )
                    elif not isinstance(receipt, IntakeRuntimeReceipt) or receipt.result.kind != (
                        "handoff" if owner_handoff else "reply"
                    ):
                        raise IntakeFixtureRefused("DURABLE_MODEL_RESULT_MISMATCH")
                diagnostic.stage = "EFFECTS"
                expected = 0 if commercial or owner_handoff or args.operation == "seed" else 1
                if adapter.calls != expected or adapter.effects != expected:
                    raise IntakeFixtureRefused("EXTERNAL_EFFECT_COUNT_MISMATCH")
                return dict(
                    conversation_id=str(cid),
                    message_id=str(kernel.question_message_id),
                    model_calls=0 if args.operation == "seed" else 1,
                    calls=adapter.calls,
                    effects=adapter.effects,
                    status=summary["status"],
                    **commercial_result,
                )
        raise IntakeFixtureRefused("FINITE_WORK_INCOMPLETE")
    finally:
        if worker is not None:
            await worker.portfolio_delivery.close()
        await engine.dispose()


async def deliver_pilot_question(args, diagnostic, engine, tenancy, kernel, actor, workspace):
    diagnostic.stage = "OWNER_READ"
    conversation = UUID(args.conversation)
    scenario = f"pilot-complex-{args.variant}"
    recipient = event("knowledge", f"{scenario}-seed", conversation=scenario).chat_id
    async with tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()) as unit:
        receipt = await prepare(unit, conversation, PILOT_QUESTION, str(UUID(args.receipt_key)))
        messages = await OwnerAPIRepository(unit).messages(conversation, 100, None)
    if not isinstance(receipt, SendReceipt) or receipt.code != "REPLAY":
        raise IntakeFixtureRefused("SAVED_OWNER_QUESTION_REQUIRED")
    if not any(
        m.direction == "INBOUND" and m.text == INPUTS["pilot-cover-up"] for m in messages.items
    ):
        raise IntakeFixtureRefused("COMPLEX_SOURCE_REQUIRED")
    questions = [
        m for m in messages.items if m.direction == "OUTBOUND" and m.text == PILOT_QUESTION
    ]
    if (
        len(questions) != 1
        or questions[0].message_id != str(receipt.message_id)
        or questions[0].delivery is None
        or questions[0].delivery.status != "PENDING"
    ):
        raise IntakeFixtureRefused("PENDING_OWNER_QUESTION_REQUIRED")

    class QuestionAdapter(ControlledAdapter):
        async def send(self, permit):
            if (
                type(permit) is not SendPermit
                or permit.workspace_id != workspace
                or permit.provider != "CONTROLLED"
                or permit.bot_identity != bot("knowledge")
                or permit.external_connection_id != route("knowledge", 0)
                or permit.chat_id != recipient
                or permit.text != PILOT_QUESTION
                or engine.pool.checkedout() != 0
            ):
                raise IntakeFixtureRefused("MANUAL_SEND_SCOPE_MISMATCH")
            return await super().send(permit)

    diagnostic.stage = "CLAIM"
    claim = await kernel.claim_intake(
        datetime.fromisoformat(questions[0].created_at) - timedelta(seconds=1),
        lambda job: (
            job.kind == "SEND_MANUAL_TEXT"
            and job.workspace_id == workspace
            and job.outbox_id == receipt.outbox_id
        ),
        lambda job: None,
        diagnostic,
        scan_until=datetime.now(UTC),
    )
    if claim is None:
        raise IntakeFixtureRefused("MISSING_OWNER_QUESTION_JOB")
    transport = QuestionAdapter(environment="TEST", outcome=OutcomeKind.SUCCESS)
    diagnostic.stage = "EXECUTE"
    await Worker(kernel, transport).execute(claim)
    return dict(
        message_id=str(receipt.message_id),
        outbox_id=str(receipt.outbox_id),
        calls=transport.calls,
        effects=transport.effects,
    )


async def run_quote(args, diagnostic, engine, tenancy, kernel, actor, workspace, business):
    diagnostic.stage = "OWNER_READ"
    if args.journey not in QUOTE_JOURNEYS or not args.conversation or not args.request:
        raise IntakeFixtureRefused("SELECTED_SYNTHETIC_QUOTE_REQUIRED")
    conversation, request_id = UUID(args.conversation), UUID(args.request)
    scenario = f"{args.journey}-{args.variant}"
    recipient = event("knowledge", f"{scenario}-seed", conversation=scenario).chat_id

    async def read() -> QuoteDeliveryView:
        async with tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()) as unit:
            return await ServiceRequestRepository(unit).read_quote(
                business, conversation, request_id
            )

    before = await read()
    if args.operation in BOOKING_OPERATIONS:
        if args.journey not in BOOKING_JOURNEYS or before.agreement is None:
            raise IntakeFixtureRefused("SELECTED_SYNTHETIC_AGREEMENT_REQUIRED")
        quote = before.agreement.quote
    else:
        quote = before.previous.quote if before.previous else before.quote
    if quote is None or not quote.material.service_name.startswith(
        f"Synthetic intake consultation {args.variant} "
    ):
        raise IntakeFixtureRefused("SELECTED_SYNTHETIC_QUOTE_REQUIRED")
    async with tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()) as unit:
        messages = await OwnerAPIRepository(unit).messages(conversation, 100, None)
    allowed_sources = (
        tuple(INPUTS[operation] for operation in AGENT_OPERATIONS)
        if args.journey in {"quote-agent", "quote-pilot"}
        else (INPUTS["price-first"], INPUTS["quote-second"])
    )
    if not any(
        m.message_id == quote.material.intent_source.message_id
        and m.direction == "INBOUND"
        and m.text in allowed_sources
        for m in messages.items
    ):
        raise IntakeFixtureRefused("QUOTE_SOURCE_MISMATCH")

    if args.operation in BOOKING_OPERATIONS:
        agreement = before.agreement
        if agreement is None or not any(
            m.message_id == agreement.source.message_id
            and m.direction == "INBOUND"
            and m.text == f"Принимаю {quote.code}"
            for m in messages.items
        ):
            raise IntakeFixtureRefused("SELECTED_SYNTHETIC_AGREEMENT_REQUIRED")
        return await run_booking(
            args, diagnostic, tenancy, actor, workspace, business, conversation, agreement
        )

    quote_id = UUID(quote.quote_id)
    sent_text = None
    dispatch_commands = asyncio.StreamReader(limit=32) if args.observe_dispatch else None

    async def observe(phase: str):
        if dispatch_commands is None or phase not in {"before_call", "before_finalize"}:
            return
        print(
            json.dumps(dict(phase=phase, calls=adapter.calls, effects=adapter.effects)),
            flush=True,
        )
        async with asyncio.timeout(12):
            if await dispatch_commands.readline() != b"continue\n":
                raise IntakeFixtureRefused("QUOTE_DISPATCH_OBSERVATION_ABORTED")

    class QuoteBrowserAdapter(ControlledAdapter):
        async def send(self, permit: SendPermit):
            nonlocal sent_text
            if (
                not isinstance(permit, QuoteSendPermit)
                or permit.quote_id != quote_id
                or permit.workspace_id != workspace
                or permit.provider != "CONTROLLED"
                or permit.bot_identity != bot("knowledge")
                or permit.chat_id != recipient
                or permit.external_connection_id != route("knowledge", 0)
                or permit.text != quote.text
                or engine.pool.checkedout() != 0
            ):
                raise IntakeFixtureRefused("QUOTE_SEND_SCOPE_MISMATCH")
            sent_text = permit.text
            return await super().send(permit)

    def validate_claim(job: JobClaim):
        if job.workspace_id != workspace:
            raise IntakeFixtureRefused("JOB_WORKSPACE_MISMATCH")

    if args.operation in QUOTE_REPLIES | {QUOTE_HISTORY}:
        if (
            args.journey
            not in {"quote-acceptance", "quote-clarification", "quote-pilot", *BOOKING_JOURNEYS}
            or before.status != "SENT"
        ):
            raise IntakeFixtureRefused("SENT_SYNTHETIC_QUOTE_REQUIRED")
        adapter = ControlledAdapter(environment="TEST")

        async def process_reply(suffix: str, body: str):
            diagnostic.stage = "INGEST"
            async with engine.connect() as connection:
                cutoff = (await connection.execute(text("SELECT clock_timestamp()"))).scalar_one()
            value = replace(
                event("knowledge", f"{scenario}-{quote_id}-{suffix}", conversation=scenario),
                text=body,
                occurred_at=datetime.now(UTC),
            )
            incoming = await kernel.ingest_event(adapter.source(value.bot_identity), value, uuid4())
            if incoming.code != "ACCEPTED" or incoming.workspace_id != workspace:
                raise IntakeFixtureRefused("FRESH_CANONICAL_INGEST_REQUIRED")
            diagnostic.stage = "CLAIM"
            claim = await kernel.claim_intake(
                cutoff, lambda job: job.job_id == incoming.job_id, validate_claim, diagnostic
            )
            if claim is None:
                raise IntakeFixtureRefused("INGEST_JOB_MISMATCH")
            diagnostic.stage = "EXECUTE"
            await Worker(kernel, adapter).execute(claim)
            result = kernel.last_inbox_result
            if (
                result is None
                or result.inbox_id != incoming.inbox_id
                or result.code != "PROCESSED"
                or result.message_id is None
            ):
                raise IntakeFixtureRefused("CANONICAL_QUOTE_REPLY_REQUIRED")
            return result

        if args.operation == QUOTE_HISTORY:
            if args.journey != "quote-clarification":
                raise IntakeFixtureRefused("SENT_SYNTHETIC_QUOTE_REQUIRED")
            count = 25
            for index in range(1, count + 1):
                result = await process_reply(f"history-{index}", f"Synthetic reply history {index}")
                if result.quote_reply is not None:
                    raise IntakeFixtureRefused("UNEXPECTED_QUOTE_REPLY")
            return {"count": count, "last_message_id": str(result.message_id)}

        body = {
            "ambiguous-agreement": "да",
            "decline-quote": f"Отклоняю {quote.code}",
        }.get(args.operation, f"Принимаю {quote.code}")
        result = await process_reply(args.operation, body)
        reply = result.quote_reply
        if reply is None:
            if args.operation != "ambiguous-agreement":
                raise IntakeFixtureRefused("CANONICAL_QUOTE_REPLY_REQUIRED")
            return {
                "message_id": str(result.message_id),
                "outcome": None,
                "source_message_id": None,
                "quote_id": None,
                "acceptance_id": None,
                "order_id": None,
                "session_id": None,
            }
        return {
            "message_id": str(result.message_id),
            **reply.model_dump(mode="json", exclude={"message_id"}),
            "source_message_id": str(reply.message_id),
        }

    adapter = QuoteBrowserAdapter(
        environment="TEST", outcome=QUOTE_OPERATIONS[args.operation], barrier=observe
    )
    worker = Worker(kernel, adapter, deadline=20 if args.observe_dispatch else 10)
    born = datetime.fromisoformat(quote.created_at)
    async with engine.connect() as connection:
        now = (await connection.execute(text("SELECT clock_timestamp()"))).scalar_one()
    diagnostic.stage = "CLAIM"
    claim = await kernel.claim_intake(
        born - timedelta(seconds=1),
        lambda job: isinstance(job, QuoteSendJobClaim) and job.quote_id == quote_id,
        validate_claim,
        diagnostic,
        scan_until=now,
    )
    if claim is not None:
        diagnostic.stage = "EXECUTE"
        if dispatch_commands is None:
            await worker.execute(claim)
        else:
            pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
                lambda: asyncio.StreamReaderProtocol(dispatch_commands), sys.stdin
            )
            try:
                await worker.execute(claim)
            finally:
                pipe.close()
    diagnostic.stage = "OWNER_READ"
    after = await read()
    result = after.previous if before.previous else after
    if result is None or result.quote != quote:
        raise IntakeFixtureRefused("QUOTE_VERSION_CHANGED")
    return dict(
        quote_id=quote.quote_id,
        job_claimed=claim is not None,
        status=result.status,
        reason=result.reason,
        calls=adapter.calls,
        effects=adapter.effects,
        text=sent_text,
    )


async def run_booking(
    args, diagnostic, tenancy, actor, workspace, business, conversation, agreement
):
    quote = agreement.quote
    material = quote.material
    selection = SelectedSession(
        workspace_id=str(workspace),
        business_id=str(business),
        conversation_id=str(conversation),
        client_id=material.client_id,
        request_id=material.request_id,
        quote_id=quote.quote_id,
        order_id=agreement.order_id,
        session_id=agreement.session_id,
    )
    key = f"browser.{args.operation}.{args.variant}.{selection.request_id}"
    async with tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()) as unit:
        owner = OwnerAPIRepository(unit)
        conversations = await owner.conversations(100, None)
        selected = next(
            (c for c in conversations.items if c.conversation_id == str(conversation)), None
        )
        connections = await owner.connections(100, None)
        if (
            selected is None
            or selected.client_id != material.client_id
            or selected.business_id != str(business)
            or not any(
                c.connection_id == selected.connection_id and c.provider == "CONTROLLED"
                for c in connections.items
            )
        ):
            raise IntakeFixtureRefused("BOOKING_CLIENT_SCOPE_MISMATCH")
        diagnostic.stage = "EXECUTE"
        if args.operation == "booking-offer":
            result = await issue_offer(unit, selection, args.booking_date, key)
        else:
            client = TrustedSchedulingClient(
                workspace_id=str(workspace),
                business_id=str(business),
                conversation_id=selected.conversation_id,
                client_id=selected.client_id,
            )
            result = await select_option(unit, client, selection, args.option, key)
    return result.model_dump(mode="json")


def main():
    diagnostic = Diagnostic()
    args = None
    try:
        parser = PrivateArgumentParser()
        parser.add_argument(
            "--operation",
            choices=(
                *INPUTS,
                *QUOTE_OPERATIONS,
                *sorted(QUOTE_REPLIES),
                QUOTE_HISTORY,
                *sorted(BOOKING_OPERATIONS),
                SEED_OWNER_DAY_CLIENTS,
                "deliver-pilot-question",
            ),
            required=True,
        )
        parser.add_argument("--variant", choices=("desktop", "narrow"), required=True)
        parser.add_argument(
            "--journey",
            choices=(
                "intake",
                "request",
                "request-deferred",
                "assessment",
                "assessment-complex",
                "assessment-complex-source",
                "pricing",
                "owner-decision",
                "owner-decision-partial",
                "owner-source-other",
                "pilot-complex",
                *sorted(QUOTE_JOURNEYS),
            ),
            default="intake",
        )
        for name in ("actor", "workspace", "business"):
            parser.add_argument("--" + name, required=True)
        parser.add_argument("--conversation")
        parser.add_argument("--request")
        parser.add_argument("--option", type=UUID)
        parser.add_argument("--booking-date", type=date.fromisoformat)
        parser.add_argument("--receipt-key")
        parser.add_argument("--observe-dispatch", action="store_true")
        args = parser.parse_args()
        if (args.operation == "deliver-pilot-question") != bool(args.receipt_key):
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        if (args.operation == "booking-select") != (args.option is not None):
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        if (args.operation == "booking-offer") != (args.booking_date is not None):
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        if args.operation in BOOKING_OPERATIONS and args.journey not in BOOKING_JOURNEYS:
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        if args.operation == SEED_OWNER_DAY_CLIENTS:
            if (
                args.journey != OWNER_DAY_R1_JOURNEYS[0]
                or args.conversation
                or args.request
                or args.observe_dispatch
            ):
                raise IntakeFixtureRefused("INVALID_ARGUMENTS")
            print(json.dumps(asyncio.run(seed_owner_day_clients(args, diagnostic)), sort_keys=True))
            return 0
        if args.journey == "pilot-complex":
            if args.operation not in {"seed", "pilot-cover-up", "deliver-pilot-question"}:
                raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        elif args.operation in {"pilot-cover-up", "deliver-pilot-question"}:
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        elif args.journey == "quote-pilot":
            if args.operation not in {
                "seed",
                "agent-first",
                "agent-start-second",
                "agent-second",
                "deliver-quote",
                "agree-quote",
                "repeat-agreement",
            }:
                raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        elif args.journey == "quote-agent":
            if args.operation not in {"seed", "deliver-quote", *AGENT_OPERATIONS}:
                raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        elif args.journey in BOOKING_JOURNEYS:
            if args.operation not in {
                "seed",
                "price-first",
                "quote-second",
                "deliver-quote",
                "agree-quote",
                *BOOKING_OPERATIONS,
            }:
                raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        elif args.operation in AGENT_OPERATIONS:
            raise IntakeFixtureRefused("INVALID_ARGUMENTS")
        if args.observe_dispatch and args.operation not in QUOTE_OPERATIONS:
            raise IntakeFixtureRefused("QUOTE_DISPATCH_OBSERVATION_REFUSED")
        print(json.dumps(asyncio.run(run(args, diagnostic)), sort_keys=True))
        return 0
    except Exception as error:
        print(diagnostic.refusal(args, error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
