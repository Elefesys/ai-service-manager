"""Telegram v9 handoff checks on the actual synthetic PostgreSQL working path."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import m11_1b_fixtures
import m11_a1
import pytest
import pytest_asyncio
from asm.messaging.database import WorkerUnitOfWork
from asm.messaging.errors import Code, MessagingError
from asm.telegram.database import TelegramIngress
from generic_pg_schema import assert_schema, current_snapshot
from m8_payment_obligation_fixtures import terms
from m11_1b_c1 import (
    CAPTION,
    OBSERVATION,
    CoverUpModel,
    CoverUpWire,
    commercial_counts,
    configure,
    vision_response,
)
from m11_1b_fixtures import journey
from m11_a1 import approval_pg as approval_pg
from m11_a1 import assessment_pg as assessment_pg
from m11_a1 import auth as auth
from m11_a1 import db as db
from m11_a1 import intake_pg as intake_pg
from m11_a1 import portfolio_runtime_pg as portfolio_runtime_pg
from m11_a1 import pricing_pg as pricing_pg
from m11_a1 import scheduling_pg as scheduling_pg
from m11_a1 import search_pg as search_pg
from m11_a1 import seeded as seeded
from m11_a1 import service_request_pg as service_request_pg
from m11_a1_fixtures import counts
from sqlalchemy.exc import SQLAlchemyError
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL, OWNER
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m3_1_provenance_postgres import raw
from test_m4_runtime_postgres import owner
from test_m6_owner_decisions_postgres import owner_get
from test_m6_pricing_postgres import MANUAL
from test_tenancy_postgres import A

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def handoff(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = CoverUpWire()
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: CoverUpModel(route, wire.processing))
    monkeypatch.setattr(m11_a1, "body", vision_response)
    monkeypatch.setattr(m11_a1, "observation", lambda: OBSERVATION)
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", configure)

    async with journey(h, auth, monkeypatch, terms("NONE", MANUAL), paid=False) as session:
        start = await session.start()
        worker, model = start()
        event = raw(100002, 502, photo=m11_a1.PHOTO, value=CAPTION)
        event["business_message"]["date"] = int(datetime.now(UTC).timestamp())
        event["business_message"]["photo"][0].update(width=64, height=96)
        await session.send(event)
        claim = None
        async with asyncio.timeout(15):
            while claim is None:
                await worker.run_once()
                claim = await h.kernel.claim_job(worker.worker_id, ai=True)
                if claim is None:
                    await asyncio.sleep(0.05)
        yield SimpleNamespace(
            h=h,
            wire=wire,
            worker=worker,
            model=model,
            event=event,
            claim=claim,
            start=start,
            session=session,
        )


async def state(case):
    [saved] = await query(
        case.h,
        """SELECT j.status,j.error_code,r.id,r.result,d.selected_kind,d.escalation_id,
                  d.message_id,d.outbox_id,d.send_job_id,e.status task_status,e.client_id,
                  e.conversation_id,l.summary
           FROM platform.messaging_jobs j
           JOIN platform.ai_runs r ON (r.workspace_id,r.job_id)=(j.workspace_id,j.id)
           JOIN platform.ai_deliveries d ON (d.workspace_id,d.job_id)=(j.workspace_id,j.id)
           LEFT JOIN app.escalations e ON (e.workspace_id,e.id)=(d.workspace_id,d.escalation_id)
           LEFT JOIN platform.intake_escalation_links l
             ON (l.workspace_id,l.escalation_id)=(e.workspace_id,e.id)
           WHERE j.id=:job""",
        job=case.claim.job_id,
    )
    return dict(saved)


async def assert_no_external_effects(case):
    totals = await counts(case.h)
    for key in ("service_requests", "service_assessments", "price_calculations"):
        assert totals[key] == 0, (key, totals)
    assert not any((await commercial_counts(case.h)).values())
    assert not await scalar(
        case.h,
        """SELECT EXISTS(SELECT 1 FROM app.outbox_events WHERE workspace_id=:w)
               OR EXISTS(SELECT 1 FROM app.messages WHERE workspace_id=:w AND direction='OUTBOUND')
               OR EXISTS(SELECT 1 FROM platform.service_request_agent_intents WHERE workspace_id=:w)""",
        w=A,
    )
    assert not case.wire.sent and not case.session.shop.requests


async def assert_uncommitted(case):
    saved = await state(case)
    assert saved["result"] is saved["selected_kind"] is saved["escalation_id"] is None
    assert not await scalar(
        case.h,
        """SELECT EXISTS(SELECT 1 FROM platform.intake_state WHERE workspace_id=:w)
               OR EXISTS(SELECT 1 FROM app.escalations WHERE workspace_id=:w)
               OR EXISTS(SELECT 1 FROM platform.intake_escalation_links WHERE workspace_id=:w)""",
        w=A,
    )
    await assert_no_external_effects(case)


async def assert_one_task(case):
    saved = await state(case)
    assert (saved["status"], saved["selected_kind"], saved["task_status"]) == (
        "SUCCEEDED",
        "handoff",
        "PENDING",
    )
    assert saved["conversation_id"] == case.session.cid
    assert saved["message_id"] is saved["outbox_id"] is saved["send_job_id"] is None
    [fact] = saved["summary"]["facts"]
    assert (saved["summary"]["category"], saved["summary"]["status"], fact["value"]) == (
        "COVER_UP",
        "OWNER_HANDOFF",
        "розой",
    )
    url = f"/api/v1/workspaces/{A}/escalations"
    card = await owner_get(case.session.owner, f"{url}/{saved['escalation_id']}")
    assert card["summary_current"] and card["can_resolve"]
    assert card["policy"] == "PRELIMINARY_INTAKE_OWNER_V1"
    assert card["client_id"] == str(saved["client_id"])
    listed = await owner_get(case.session.owner, f"{url}?status=PENDING")
    assert [item["escalation_id"] for item in listed["items"]] == [str(saved["escalation_id"])]
    await assert_no_external_effects(case)
    return saved


@pytest.mark.parametrize("stage", ["before", "after"])
async def test_handoff_commit_and_restart(handoff, monkeypatch, stage):
    case = handoff
    reached = []

    async def interrupt(name):
        if name == f"cover_up_handoff_{stage}_commit":
            reached.append(name)
            raise SQLAlchemyError("Synthetic interruption at handoff commit")

    with monkeypatch.context() as patch:
        patch.setattr(case.h.kernel, "checkpoint", interrupt)
        await case.worker.execute(case.claim)

    assert reached and case.wire.processing == ["VISION", "MODEL"]
    if stage == "after":
        saved = await assert_one_task(case)
        before = await counts(case.h)
    else:
        await assert_uncommitted(case)

    embeddings = len(case.session.embeddings.requests)
    probes = case.wire.probes
    await case.session.send(case.event)
    restarted, model = case.start()
    await restarted.execute(case.claim)
    assert not await restarted.run_once() and not await restarted.run_once(ai_only=True)
    assert not model.requests and case.wire.vision_calls == 1 and case.wire.probes == probes
    assert len(case.session.embeddings.requests) == embeddings
    if stage == "after":
        assert await assert_one_task(case) == saved
        assert await counts(case.h) == before
    else:
        await assert_uncommitted(case)


@pytest.mark.parametrize(
    "change,expected",
    [
        ("edit", Code.AI_STALE),
        ("takeover", Code.AI_STALE),
        ("claim", Code.STALE_CLAIM),
        ("rights", "RIGHTS_REJECTED"),
    ],
)
async def test_commit_revalidates_telegram_handoff(handoff, monkeypatch, change, expected):
    case = handoff
    database = case.worker.ai.database
    commit = database._commit_cover_up_handoff
    operation = WorkerUnitOfWork.commit_telegram_cover_up_handoff
    rejected = []

    async def during_observation():
        if change == "takeover":
            receipt = await owner(case.h, case.session.cid, "TAKEOVER")
            assert receipt["result"]["accepted_mode"] == "HUMAN"
        elif change == "claim":
            await case.h.kernel.retry(case.claim, Code.DEPENDENCY_UNAVAILABLE)
            assert await scalar(
                case.h,
                "SELECT claim_token IS NULL FROM platform.messaging_jobs WHERE id=:job",
                job=case.claim.job_id,
            )
        elif change == "edit":
            edited = deepcopy(case.event["business_message"])
            edited.update(caption="Я уточнил детали перекрытия", edit_date=edited["date"] + 1)
            ingress = TelegramIngress(case.h.kernel, case.worker.telegram.settings.bot_id)
            receipt = await ingress.ingest_update(
                {"update_id": 100003, "edited_business_message": edited}, uuid4()
            )
            claimed = await claim_job(case.h, receipt.job_id)
            assert (await case.h.kernel.process_inbox(claimed)).code == "MATERIAL_PROCESSED"
        else:
            case.wire.can_reply = False

    async def observe_rejection(*args, **kwargs):
        try:
            return await commit(*args, **kwargs)
        except MessagingError as error:
            rejected.append(error.code)
            raise

    async def collect_rights_status(*args, **kwargs):
        result = await operation(*args, **kwargs)
        if result == {"code": "RIGHTS_REJECTED"}:
            rejected.append(result["code"])
        return result

    monkeypatch.setattr(database, "_commit_cover_up_handoff", observe_rejection)
    monkeypatch.setattr(WorkerUnitOfWork, "commit_telegram_cover_up_handoff", collect_rights_status)
    case.wire.before_probe = during_observation
    await case.worker.execute(case.claim)
    assert case.wire.before_probe is None and case.wire.processing == ["VISION", "MODEL"]
    assert rejected == [expected]
    await assert_uncommitted(case)


async def test_handoff_refreshes_rights_without_another_generation(handoff):
    case = handoff
    probes = case.wire.probes

    async def supersede_observation():
        await case.session.send(
            {
                "update_id": 100003,
                "business_connection": {
                    "id": EXTERNAL,
                    "user": {"id": int(OWNER), "is_bot": False},
                    "user_chat_id": int(OWNER),
                    "date": int(datetime.now(UTC).timestamp()),
                    "is_enabled": True,
                    "rights": {"can_reply": True},
                },
            }
        )

    case.wire.before_probe = supersede_observation
    await case.worker.execute(case.claim)
    assert case.wire.probes == probes + 2 and case.wire.processing == ["VISION", "MODEL"]
    await assert_one_task(case)


@pytest.mark.parametrize(
    "variant,expected",
    [
        ("commit", Code.NOT_ALLOWED),
        ("r2", Code.NOT_ALLOWED),
        ("text", Code.NOT_ALLOWED),
        ("intents", Code.NOT_ALLOWED),
        ("reason", Code.NOT_ALLOWED),
        ("caption", Code.INVALID_INPUT),
        ("foreign", Code.AI_STALE),
    ],
)
async def test_commit_rejects_unscoped_handoff_result(handoff, monkeypatch, variant, expected):
    case = handoff
    foreign = None
    if variant == "foreign":
        event = raw(100003, 503, value=CAPTION, chat="882", sender="882")
        await case.session.send(event)
        assert await case.worker.run_once()
        [foreign] = await query(
            case.h,
            """SELECT s->>'message_id' AS message_id,s->>'source_version' AS source_version
               FROM app.conversations c JOIN app.conversations own
                 ON (own.workspace_id,own.business_id)=(c.workspace_id,c.business_id)
               CROSS JOIN LATERAL jsonb_array_elements(
                 platform.intake_sources(c.workspace_id,c.business_id,c.id,c.client_id)
               ) s
               WHERE (own.workspace_id,own.id)=(:w,:c) AND c.client_id<>own.client_id
                 AND platform.intake_source_current(c.workspace_id,c.business_id,c.id,c.client_id,s)""",
            w=A,
            c=case.session.cid,
        )
    operation = WorkerUnitOfWork.commit_telegram_cover_up_handoff
    rejected = []

    async def commit(unit, run, probe, observation, candidate):
        candidate = deepcopy(candidate)
        source = candidate["intake"]["facts"][0]["source"]
        if variant == "text":
            candidate["text"] = "Цена согласована"
        elif variant == "intents":
            candidate["intents"] = [
                {
                    "name": "prepare_service_request",
                    "source": {key: source[key] for key in ("message_id", "source_version")},
                }
            ]
        elif variant == "reason":
            candidate["reason"] = "Произвольная причина"
        elif variant == "caption":
            source["quote"] = "розой за 100 ₽"
        elif variant == "foreign":
            source.update(foreign)
        try:
            if variant == "commit":
                return await unit.ai_runtime(
                    "COMMIT", {"run_id": str(run), "result": candidate}, delivery=True
                )
            if variant == "r2":
                return await unit.commit_telegram_service_request(
                    run, probe, observation, candidate
                )
            return await operation(unit, run, probe, observation, candidate)
        except MessagingError as error:
            rejected.append(error.code)
            raise

    monkeypatch.setattr(WorkerUnitOfWork, "commit_telegram_cover_up_handoff", commit)
    await case.worker.execute(case.claim)
    assert rejected == [expected] and case.wire.processing == ["VISION", "MODEL"]
    await assert_uncommitted(case)


async def test_populated_upgrade_preserves_handoff_and_keeps_private_execute(handoff):
    case = handoff
    await case.worker.execute(case.claim)
    before = await assert_one_task(case)
    async with case.h.migrator.connect() as connection:
        snapshot = await current_snapshot(connection)

    await _migrate("downgrade", "0059")
    try:
        async with case.h.migrator.connect() as connection:
            await assert_schema(connection, "0059", "client_request_withdrawal_schema_profile")
        assert await state(case) == before
    finally:
        await _migrate("upgrade", "0061")
    await case.h.runtime.check()
    async with case.h.migrator.connect() as connection:
        assert await current_snapshot(connection) == snapshot
    assert await assert_one_task(case) == before
