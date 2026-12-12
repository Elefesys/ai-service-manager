"""Real PostgreSQL checks at the Telegram v9 service-request transaction boundary."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from asm.messaging.errors import Code, MessagingError
from generic_pg_schema import assert_current_schema, assert_schema
from m5_knowledge_search_fixtures import db as db
from m5_knowledge_search_fixtures import publication
from m5_knowledge_search_fixtures import search_pg as search_pg
from m5_knowledge_search_fixtures import seeded as seeded
from m8_payment_obligation_fixtures import fixed_price, terms
from sqlalchemy.exc import SQLAlchemyError
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL, OWNER
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m3_1_provenance_postgres import raw
from test_m4_runtime_postgres import owner
from test_m5_intake_postgres import intake_pg as intake_pg
from test_m5_portfolio_runtime_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m6_agent_intents_postgres import OWNER_DECISION, PREPARE, effects, result
from test_m6_owner_decisions_postgres import approval_pg as approval_pg
from test_m6_pricing_postgres import pricing_pg as pricing_pg
from test_m6_service_assessments_postgres import assessment_pg as assessment_pg
from test_m6_service_requests_postgres import service_request_pg as service_request_pg
from test_m11_turn_vision_postgres import (
    KNOWLEDGE,
    analyses,
    compose,
    enable,
    photo,
    queued,
)
from test_m11_turn_vision_postgres import flow as flow
from test_tenancy_postgres import A

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def turn(flow, approval_pg):
    _, cid, wire, _, tg, ingress, bare, _ = flow
    h = approval_pg
    bundle = terms("FIXED_DEPOSIT", fixed_price(400_000), amount=50_000)
    _, _, embeddings = await publication(h, [KNOWLEDGE], bundle=bundle)
    await enable(h, cid)
    start = await compose(flow, v9=True, embeddings=embeddings.client)
    worker, model = start()
    claim = await queued(flow, worker, photo())
    return SimpleNamespace(
        h=h,
        cid=cid,
        wire=wire,
        telegram=tg,
        ingress=ingress,
        bare=bare,
        start=start,
        worker=worker,
        model=model,
        claim=claim,
    )


async def assert_no_commercial_effect(turn):
    assert not any((await effects(turn.h, turn.cid)).values())
    assert not turn.wire.sent
    assert not await scalar(
        turn.h,
        """SELECT EXISTS(SELECT 1 FROM app.service_assessments WHERE workspace_id=:w)
            OR EXISTS(SELECT 1 FROM app.price_calculations WHERE workspace_id=:w)
            OR EXISTS(SELECT 1 FROM platform.service_request_agent_intents WHERE workspace_id=:w)
            OR EXISTS(SELECT 1 FROM app.outbox_events WHERE workspace_id=:w)""",
        w=A,
    )


@pytest.mark.parametrize("change", ["takeover", "rights", "edited"])
async def test_commit_revalidates_current_turn_and_telegram_rights(turn, change):
    async def during_rights_lookup():
        if change == "takeover":
            receipt = await owner(turn.h, turn.cid, "TAKEOVER")
            assert receipt["result"]["accepted_mode"] == "HUMAN"
        elif change == "rights":
            turn.wire.can_reply = False
        else:
            edit = raw(100003, 502, kind="EDIT", value="Исправление размера: 80 mm")
            receipt = await turn.ingress.ingest_update(edit, uuid4())
            claim = await claim_job(turn.h, receipt.job_id)
            assert (await turn.h.kernel.process_inbox(claim)).code == "MATERIAL_PROCESSED"

    turn.wire.before_probe = during_rights_lookup
    await turn.worker.execute(turn.claim)
    assert turn.wire.before_probe is None
    assert turn.wire.vision_calls == len(turn.model.requests) == 1
    assert await scalar(
        turn.h,
        "SELECT result IS NULL FROM platform.ai_runs WHERE job_id=:job",
        job=turn.claim.job_id,
    )
    await assert_no_commercial_effect(turn)


async def test_commit_refreshes_a_superseded_rights_observation(turn):
    async def change_connection():
        receipt = await turn.ingress.ingest_update(
            {
                "update_id": 100003,
                "business_connection": {
                    "id": EXTERNAL,
                    "user": {"id": int(OWNER), "is_bot": False},
                    "user_chat_id": int(OWNER),
                    "date": 1789990000,
                    "is_enabled": True,
                    "rights": {"can_reply": True},
                },
            },
            uuid4(),
        )
        assert receipt.code == "ACCEPTED"
        await assert_no_commercial_effect(turn)

    turn.wire.before_probe = change_connection
    await turn.worker.execute(turn.claim)
    receipt = await result(turn.worker, turn.claim)
    assert receipt.service_intents.quote_id is not None
    assert turn.wire.probes == 2 and turn.wire.vision_calls == len(turn.model.requests) == 1
    assert (await effects(turn.h, turn.cid))["requests"] == 1 and not turn.wire.sent


@pytest.mark.parametrize("variant", ["direct", "owner-decision", "combined", "calendar", "foreign"])
async def test_runtime_rejects_unconfirmed_or_out_of_scope_result(turn, variant):
    foreign_source = None
    if variant == "foreign":
        other = await turn.ingress.ingest_update(
            raw(100003, 503, value="Другой клиент", chat="882", sender="882"), uuid4()
        )
        await turn.bare.execute(await claim_job(turn.h, other.job_id))
        [foreign_source] = await query(
            turn.h,
            """SELECT s->>'message_id' AS message_id, s->>'source_version' AS source_version
            FROM app.conversations c JOIN app.conversations own ON
              (own.workspace_id,own.business_id)=(c.workspace_id,c.business_id)
            CROSS JOIN LATERAL jsonb_array_elements(
              platform.intake_sources(c.workspace_id,c.business_id,c.id,c.client_id)
            ) s
            WHERE (own.workspace_id,own.id)=(:w,:c) AND c.client_id<>own.client_id
              AND platform.intake_source_current(c.workspace_id,c.business_id,c.id,c.client_id,s)""",
            w=A,
            c=turn.cid,
        )

    rejected = []

    async def before_observation():
        candidate = turn.model.answer.model_dump(mode="json")
        intent = candidate["intents"][0]
        run = await scalar(
            turn.h, "SELECT id FROM platform.ai_runs WHERE job_id=:job", job=turn.claim.job_id
        )
        if variant == "owner-decision":
            intent["name"] = OWNER_DECISION
        elif variant == "combined":
            candidate["intents"].append({**intent, "name": OWNER_DECISION})
        elif variant == "foreign":
            candidate["intents"][0]["source"] = dict(foreign_source)
        elif variant == "calendar":
            candidate = {
                "kind": "reply",
                "text": "Время подтверждено",
                "reason": None,
                "intake": {
                    "service_id": None,
                    "category": "FAQ_ONLY",
                    "switch_request": False,
                    "facts": [],
                },
            }
        else:
            assert intent["name"] == PREPARE

        probe = await turn.h.kernel.ai_reply_probe(turn.claim, run)
        observed = await turn.telegram.observe(
            probe.bot_identity, probe.external_connection_id, probe.owner_user_id
        )
        with pytest.raises(MessagingError) as error:
            async with turn.h.kernel.admit_job(turn.claim.job_id, turn.claim.claim_token) as unit:
                if variant in {"direct", "calendar"}:
                    await unit.ai_runtime(
                        "COMMIT", {"run_id": str(run), "result": candidate}, delivery=True
                    )
                else:
                    await unit.commit_telegram_service_request(run, probe, observed, candidate)
        assert error.value.code == (Code.AI_STALE if variant == "foreign" else Code.NOT_ALLOWED)
        rejected.append(error.value.code)
        turn.wire.can_reply = False

    turn.wire.before_probe = before_observation
    await turn.worker.execute(turn.claim)
    assert len(rejected) == 1 and len(turn.model.requests) == 1
    await assert_no_commercial_effect(turn)


@pytest.mark.parametrize("when", ["before", "after"])
async def test_service_request_rollback_and_winning_receipt(turn, monkeypatch, when):
    checkpoint = turn.h.kernel.checkpoint
    interrupted = []

    async def interrupt(name):
        await checkpoint(name)
        if name != f"service_intents_{when}_commit":
            return
        assert not turn.wire.sent
        if when == "before":
            await assert_no_commercial_effect(turn)
        else:
            assert (await effects(turn.h, turn.cid))["requests"] == 1
            assert (await effects(turn.h, turn.cid))["deliveries"] == 1
            assert (
                await scalar(
                    turn.h, "SELECT status FROM app.outbox_events WHERE workspace_id=:w", w=A
                )
                == "PENDING"
            )
        interrupted.append(name)
        raise SQLAlchemyError("Controlled interruption of the worker at the commercial commit")

    with monkeypatch.context() as patch:
        patch.setattr(turn.h.kernel, "checkpoint", interrupt)
        await turn.worker.execute(turn.claim)
    assert len(interrupted) == 1
    if when == "before":
        await assert_no_commercial_effect(turn)
        return

    first = await result(turn.worker, turn.claim)
    restarted, model = turn.start()
    await restarted.execute(turn.claim)
    assert await result(restarted, turn.claim) == first
    assert (await effects(turn.h, turn.cid))["requests"] == 1 and not model.requests
    assert turn.wire.vision_calls == 1 and not turn.wire.sent


async def test_populated_0056_upgrade_preserves_request_and_current_constraints(turn):
    await turn.worker.execute(turn.claim)
    receipt = await result(turn.worker, turn.claim)

    async def snapshot():
        rows = await query(
            turn.h,
            "SELECT to_jsonb(d) AS request FROM app.service_requests d WHERE id=:request",
            request=receipt.service_intents.request_id,
        )
        assert len(rows) == 1
        return rows, await effects(turn.h, turn.cid), await analyses(turn.h, turn.cid)

    before = await snapshot()
    await _migrate("downgrade", "0056")
    try:
        async with turn.h.migrator.connect() as connection:
            await assert_schema(connection, "0056", "turn_vision_schema_profile")
        assert await snapshot() == before
    finally:
        await _migrate("upgrade", "0057")
    async with turn.h.migrator.connect() as connection:
        await assert_current_schema(connection)
    assert await snapshot() == before
