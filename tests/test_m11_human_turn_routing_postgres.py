"""Exercise the closed claim route with PostgreSQL and an enabled synthetic worker."""

from contextlib import contextmanager
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from asm.messaging import database as messaging_db
from asm.messaging.database import worker_active
from asm.messaging.errors import MessagingError
from asm.messaging.results import HumanTurnJobClaim, TurnJobClaim
from generic_pg_schema import assert_current_schema, assert_schema
from m5_knowledge_search_fixtures import publication
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_3a_g1_fixtures import CLARIFICATION, event, report, snapshot
from m11_a1_fixtures import drain
from sqlalchemy import event as sql_event
from sqlalchemy.exc import SQLAlchemyError
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, incoming, policy, read, scalar
from test_m3_1_turns_postgres import seal
from test_m4_delivery_postgres import application, source_turn
from test_m4_runtime_postgres import owner
from test_m11_turn_vision_postgres import KNOWLEDGE, compose, enable
from test_m11_turn_vision_postgres import approval_pg as approval_pg
from test_m11_turn_vision_postgres import assessment_pg as assessment_pg
from test_m11_turn_vision_postgres import db as db
from test_m11_turn_vision_postgres import flow as flow
from test_m11_turn_vision_postgres import intake_pg as intake_pg
from test_m11_turn_vision_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m11_turn_vision_postgres import pricing_pg as pricing_pg
from test_m11_turn_vision_postgres import search_pg as search_pg
from test_m11_turn_vision_postgres import seeded as seeded
from test_m11_turn_vision_postgres import service_request_pg as service_request_pg
from test_tenancy_postgres import A

pytestmark = pytest.mark.integration


@contextmanager
def observe_enqueues(h):
    jobs = []
    engine = h.runtime.engine.sync_engine

    def before_cursor(_connection, _cursor, statement, params, _context, _many):
        if "SELECT platform.ai_delivery_enqueue(" in statement:
            jobs.append(params["job"])

    sql_event.listen(engine, "before_cursor_execute", before_cursor)
    try:
        yield jobs
    finally:
        sql_event.remove(engine, "before_cursor_execute", before_cursor)


async def turn_jobs(h, turn):
    return await query(
        h,
        """SELECT id,step,status,error_code,turn_outcome,attempt_count,completed_at,
                  claim_token,lease_until,worker_id
             FROM platform.messaging_jobs WHERE (workspace_id,turn_id)=(:w,:t) ORDER BY created_at,id""",
        w=A,
        t=turn["id"],
    )


async def turn_for_message(h, message_id):
    [turn] = await query(
        h,
        """SELECT t.id,t.ingress_control_mode,t.control_generation,t.activation_fence_seq
             FROM app.conversation_turns t JOIN app.conversation_turn_messages m
               ON (m.workspace_id,m.turn_id)=(t.workspace_id,t.id)
            WHERE (m.workspace_id,m.message_id)=(:w,:m)""",
        w=A,
        m=message_id,
    )
    return turn


def assert_turn_completed(jobs, outcome):
    assert [(j["step"], j["turn_outcome"]) for j in jobs] == [
        ("GROUP", "GROUPED"),
        ("TEST_CONSUME", outcome),
    ]
    for job in jobs:
        assert job["status"] == "SUCCEEDED" and job["attempt_count"] == 1 and job["completed_at"]
        assert (
            job["error_code"]
            is job["claim_token"]
            is job["lease_until"]
            is job["worker_id"]
            is None
        )


@pytest.mark.usefixtures("approval_pg")
@pytest.mark.parametrize("when", ["initial", "takeover", "consume-after-resume"])
async def test_human_ingress_with_v9_enabled(flow, when):
    h, cid, wire, _, _, ingress, _, _ = flow
    _, _, embeddings = await publication(h, [KNOWLEDGE], bundle=terms("NONE", fixed_price(400_000)))
    if when != "initial":
        await enable(h, cid)
        assert (await owner(h, cid, "TAKEOVER"))["result"]["accepted_mode"] == "HUMAN"
    start = await compose(flow, v9=True, embeddings=embeddings.client)
    worker, model = start()
    assert worker.ai.config.prompt_revision == "conversation_v9"
    initial = await read(h, cid)
    assert initial["control_mode"] == "HUMAN"
    original = event(100002, 502, CLARIFICATION)
    baseline = await snapshot(h, cid)
    embedding_calls = len(embeddings.requests)
    with observe_enqueues(h) as enqueues:
        receipt = await ingress.ingest_update(original, uuid4())
        received = await h.kernel.process_inbox(await claim_job(h, receipt.job_id))
        assert received.code == "PROCESSED" and received.message_id is not None
        turn = await turn_for_message(h, received.message_id)
        assert int(initial["control_generation"]) == turn["control_generation"]
        assert turn["ingress_control_mode"] == "HUMAN" and turn["activation_fence_seq"] is None

        # Seal the consume work before Resume. The normal worker claims it after Resume.
        if when == "consume-after-resume":
            await seal(h, turn["id"])
            assert [j["status"] for j in await turn_jobs(h, turn)] == ["SUCCEEDED", "READY"]
            await enable(h, cid)
        expected = await read(h, cid)
        await drain(h, worker)
        closed = await turn_jobs(h, turn)
        assert_turn_completed(closed, "STALE")
        assert not enqueues and not model.requests and not wire.vision_calls and not wire.sent
        assert len(embeddings.requests) == embedding_calls
        saved = await snapshot(h, cid)
        for field in ("runs", "ai_deliveries", "outbox"):
            assert saved[field] == baseline[field]
        assert saved["commercial"] == baseline["commercial"] | {
            "messages": baseline["commercial"]["messages"] + 1
        }
        actual = await read(h, cid)
        for field in ("control_mode", "control_generation", "context_version", "current_revision"):
            assert actual[field] == expected[field]

        assert (await ingress.ingest_update(original, uuid4())).code == "DUPLICATE"
        restarted, restarted_model = start()
        assert await restarted.database.recover_expired() == 0
        await drain(h, restarted)
        assert await snapshot(h, cid) == saved and await turn_jobs(h, turn) == closed
        assert not enqueues and not restarted_model.requests and not wire.sent
        report(
            "human_r1",
            case=when,
            message=received.message_id,
            turn=turn["id"],
            jobs=[j["id"] for j in closed],
            ingress_generation=initial["control_generation"],
            current_generation=actual["control_generation"],
            current_mode=actual["control_mode"],
            ai_enqueues=0,
        )

        if when != "consume-after-resume":
            return
        fresh = event(100003, 503, "Хочу новую татуировку: flower forearm 20 mm linework.")
        assert (await ingress.ingest_update(fresh, uuid4())).code == "ACCEPTED"
        await drain(h, restarted)
        result = await snapshot(h, cid)
        [run] = result["runs"]
        [delivery] = result["ai_deliveries"]
        [quote_outbox] = result["outbox"]
        [sent] = wire.sent
        assert len(restarted_model.requests) == 1 and not model.requests
        source = await scalar(
            h, "SELECT source_job_id FROM platform.ai_deliveries WHERE job_id=:j", j=run["job_id"]
        )
        assert enqueues == [source]
        assert run["turn_id"] != turn["id"] and run["result"] == "no_reply"
        assert str(run["control_generation"]) == expected["control_generation"]
        assert run["job_id"] == delivery["job_id"]
        assert (quote_outbox["kind"], quote_outbox["status"]) == ("SEND_QUOTE_TEXT", "SENT")
        assert str(sent["chat_id"]) == result["conversation"][0]["provider_chat_id"]
        assert restarted_model.answer.reason == "REQUEST_PREPARATION"
        [message] = [row for row in result["messages"] if row["provider_message_id"] == "503"]
        [prepared] = await query(
            h,
            "SELECT request_id,quote_id,source_message_id FROM platform.service_request_agent_intents WHERE run_id=:r",
            r=run["id"],
        )
        assert prepared["source_message_id"] == message["id"]
        assert result["commercial"]["service_requests"] == result["commercial"]["quotes"] == 1
        assert await turn_jobs(h, turn) == closed
        assert (await ingress.ingest_update(fresh, uuid4())).code == "DUPLICATE"
        final, final_model = start()
        await drain(h, final)
        assert not final_model.requests and len(wire.sent) == 1 and len(enqueues) == 1
        assert await snapshot(h, cid) == result
        report(
            "fresh_ai_r1",
            run=run["id"],
            turn=run["turn_id"],
            enqueues=1,
            request=prepared["request_id"],
            quote=prepared["quote_id"],
            sends=1,
        )


async def test_off_unused_keeps_the_existing_m3_result(search_pg):
    h = search_pg
    scope = {"external_connection_id": "conn-a2", "chat_id": "human-r1", "sender_id": "human-r1"}
    _, first, cid = await incoming(h, 701, **scope)
    worker, model = application(h)
    assert (await read(h, cid))["policy"] == "OFF_UNUSED"
    initial = await turn_for_message(h, first.message_id)
    with observe_enqueues(h) as enqueues:
        await drain(h, worker)
        assert_turn_completed(await turn_jobs(h, initial), "OBSERVED")

        deferred = await incoming(h, 702, process=False, **scope)
        resumed = (await owner(h, cid))["result"]
        assert resumed["accepted_mode"] == "AI"
        await drain(h, worker)
        deferred_message = await scalar(
            h, "SELECT message_id FROM platform.inbox_events WHERE id=:i", i=deferred.inbox_id
        )
        turn = await turn_for_message(h, deferred_message)
        assert (turn["ingress_control_mode"], turn["control_generation"]) == ("HUMAN", 1)
        assert_turn_completed(await turn_jobs(h, turn), "STALE")
        assert (await incoming(h, 702, process=False, **scope)).inbox_id == deferred.inbox_id
        assert not enqueues and not model.requests and h.adapter.calls == 0
    state = await read(h, cid)
    assert (state["control_mode"], state["control_generation"]) == (
        "AI",
        resumed["accepted_generation"],
    )


async def test_pending_human_turn_survives_populated_0062_upgrade(search_pg):
    h = search_pg
    async with h.migrator.connect() as c:
        schema = await assert_current_schema(c)
    await h.runtime.engine.dispose()
    await _migrate("downgrade", "0062")
    try:
        _, received, cid = await incoming(h, 703, chat_id="upgrade-human-r1")
        turn = await turn_for_message(h, received.message_id)
        await seal(h, turn["id"])
        jobs = await turn_jobs(h, turn)
        assert [j["status"] for j in jobs] == ["SUCCEEDED", "READY"]
        original = await snapshot(h, cid)
        async with h.migrator.connect() as c:
            await assert_schema(c, "0062", "cancelled_appointment_reminder_schema_profile")
        await _migrate("upgrade", "0063")
        async with h.migrator.connect() as c:
            await assert_schema(c, "0063", "human_turn_routing_schema_profile")
        assert await snapshot(h, cid) == original and await turn_jobs(h, turn) == jobs
    finally:
        await _migrate("upgrade", "0064")
    await h.runtime.check()
    async with h.migrator.connect() as c:
        assert await assert_current_schema(c) == schema
    assert await snapshot(h, cid) == original and await turn_jobs(h, turn) == jobs

    claimed = await h.kernel.claim_job("human-turn-upgrade")
    assert isinstance(claimed, HumanTurnJobClaim) and claimed.job_id == jobs[1]["id"]
    async with h.kernel.admit_job(claimed.job_id, claimed.claim_token) as unit:
        assert type(unit.claim) is TurnJobClaim and unit.claim.model_dump() == claimed.model_dump()
    with pytest.raises(MessagingError, match="STALE_CLAIM"):
        await h.kernel.process_turn(claimed.model_copy(update={"claim_token": uuid4()}))
    worker, model = application(h)
    await worker.execute(claimed)
    closed = await turn_jobs(h, turn)
    assert_turn_completed(closed, "STALE")
    with pytest.raises(MessagingError, match="STALE_CLAIM"):
        await worker.execute(claimed)
    assert await turn_jobs(h, turn) == closed and not model.requests and h.adapter.calls == 0


@pytest.mark.usefixtures("approval_pg")
async def test_takeover_finishes_claimed_ai_turn_before_enqueue_and_resume_stays_fresh(flow):
    h, cid, wire, _, _, ingress, _, _ = flow
    _, _, embeddings = await publication(h, [KNOWLEDGE], bundle=terms("NONE", fixed_price(400_000)))
    await enable(h, cid)
    start = await compose(flow, v9=True, embeddings=embeddings.client)
    worker, model = start()
    original = event(100002, 502, CLARIFICATION)
    receipt = await ingress.ingest_update(original, uuid4())
    received = await h.kernel.process_inbox(await claim_job(h, receipt.job_id))
    turn = await turn_for_message(h, received.message_id)
    assert turn["ingress_control_mode"] == "AI" and turn["control_generation"] == 2
    await seal(h, turn["id"])
    _, source = await turn_jobs(h, turn)
    claim = await claim_job(h, source["id"])
    assert (await owner(h, cid, "TAKEOVER"))["result"]["accepted_mode"] == "HUMAN"

    with observe_enqueues(h) as enqueues:
        await worker.execute(claim)
        closed = await turn_jobs(h, turn)
        assert_turn_completed(closed, "STALE")
        assert enqueues == [claim.job_id] and not model.requests and not wire.sent
        assert (await ingress.ingest_update(original, uuid4())).code == "DUPLICATE"
        restarted, restarted_model = start()
        await enable(h, cid)
        await drain(h, restarted)
        assert await turn_jobs(h, turn) == closed and not restarted_model.requests
        assert enqueues == [claim.job_id] and not wire.sent

        fresh = event(100003, 503, "Хочу новую татуировку: flower forearm 20 mm linework.")
        assert (await ingress.ingest_update(fresh, uuid4())).code == "ACCEPTED"
        await drain(h, restarted)
        [run] = (await snapshot(h, cid))["runs"]
        assert run["turn_id"] != turn["id"] and run["control_generation"] == 4
        assert len(enqueues) == 2 and len(restarted_model.requests) == len(wire.sent) == 1
        assert await turn_jobs(h, turn) == closed
        report("fresh_ai_r2", stale_job=claim.job_id, run=run["id"], turn=run["turn_id"], sends=1)


async def test_stale_recheck_rolls_back_current_turn_and_preserves_superseded(search_pg):
    h = search_pg
    cid, claim, _ = await source_turn(h)
    assert (await read(h, cid))["policy"] == "OFF_UNUSED"
    turn = {"id": claim.turn_id}
    siblings = [job for job in await turn_jobs(h, turn) if job["id"] != claim.job_id]
    statement = "SELECT status,turn_input,version FROM platform.messaging_jobs WHERE id=:j"
    before = await query(h, statement, j=claim.job_id)
    assert before[0]["status"] == "RUNNING" and before[0]["turn_input"] is None
    for candidate, code in (
        (claim, "AI_STALE"),
        (claim.model_copy(update={"claim_token": uuid4()}), "STALE_CLAIM"),
        (claim.model_copy(update={"turn_id": uuid4()}), "INVALID_INPUT"),
    ):
        with pytest.raises(MessagingError, match=f"^{code}$"):
            await h.kernel.finish_stale_turn(candidate)
    assert await query(h, statement, j=claim.job_id) == before

    # Force the revision race in this synthetic fixture without replacing the claim.
    await query(
        h,
        "UPDATE app.conversation_turns SET revision=revision+1 WHERE id=:t RETURNING id",
        t=claim.turn_id,
    )
    worker, model = application(h)
    await worker.execute(claim)
    jobs = await turn_jobs(h, turn)
    assert_turn_completed(
        [job for job in jobs if job["step"] in ("GROUP", "TEST_CONSUME")], "SUPERSEDED"
    )
    assert [job for job in jobs if job["id"] != claim.job_id] == siblings
    assert not model.requests and h.adapter.calls == 0


async def test_off_unused_stale_after_second_resume_replays_lost_ack(search_pg, monkeypatch):
    h = search_pg
    cid, claim, _ = await source_turn(h)
    await owner(h, cid, "TAKEOVER")
    await owner(h, cid, "RESUME")
    current = await read(h, cid)
    assert (current["policy"], current["control_mode"], current["control_generation"]) == (
        "OFF_UNUSED",
        "AI",
        "4",
    )
    turn = {"id": claim.turn_id}
    siblings = [job for job in await turn_jobs(h, turn) if job["id"] != claim.job_id]
    worker, model = application(h)
    stages = []

    async def lose_ack(stage):
        stages.append(stage)
        if stage == "turn_finalize_after_commit":
            assert not worker_active()
            raise SQLAlchemyError("lost acknowledgement after M3 COMMIT")

    replay = AsyncMock(wraps=h.kernel.replay_turn)
    with monkeypatch.context() as lose:
        lose.setattr(h.kernel, "_barrier", lose_ack)
        lose.setattr(h.kernel, "replay_turn", replay)
        with observe_enqueues(h) as enqueues:
            await worker.execute(claim)
    assert enqueues == [claim.job_id] and not model.requests and h.adapter.calls == 0
    assert stages.count("turn_finalize_before_commit") == 1
    assert stages.count("turn_finalize_after_commit") == 1
    replay.assert_awaited_once_with(claim.job_id, claim.claim_token)

    closed = await turn_jobs(h, turn)
    assert_turn_completed(
        [job for job in closed if job["step"] in ("GROUP", "TEST_CONSUME")], "STALE"
    )
    assert [job for job in closed if job["id"] != claim.job_id] == siblings
    restarted, restarted_model = application(h)
    receipt = await restarted.database.replay_turn(claim.job_id, claim.claim_token)
    assert receipt.code == "STALE" and receipt.input_control_generation == 2
    assert (
        await scalar(
            h,
            "SELECT count(*) FROM platform.turn_consumer_receipts WHERE job_id=:j",
            j=claim.job_id,
        )
        == 1
    )
    assert await restarted.database.recover_expired() == 0
    assert await turn_jobs(h, turn) == closed and not restarted_model.requests
    with pytest.raises(MessagingError, match="^STALE_CLAIM$"):
        await restarted.database.replay_turn(claim.job_id, uuid4())
    report("r3_lost_ack", job=claim.job_id, turn=claim.turn_id, outcome=receipt.code, attempts=1)


async def test_stale_snapshot_and_finalization_fail_closed(search_pg, monkeypatch):
    h = search_pg
    cid, claim, _ = await source_turn(h)
    await owner(h, cid, "TAKEOVER")
    statement = "SELECT status,version,turn_input FROM platform.messaging_jobs WHERE id=:j"
    before = await query(h, statement, j=claim.job_id)
    assert before[0]["turn_input"] is None
    execute = messaging_db.call

    async def corrupt_snapshot(connection, sql, params):
        raw = await execute(connection, sql, params)
        if "SELECT platform.turn_execute(" in sql:
            assert raw["stale_ai_generation"] is True
            return raw | damage
        return raw

    with monkeypatch.context() as corrupt:
        corrupt.setattr(messaging_db, "call", corrupt_snapshot)
        for damage in (
            {"stale_ai_generation": False},
            {"stale_ai_generation": 1},
            {"stale_ai_generation": "true"},
            {"stale_ai_generation": None},
            {"schema_version": "2"},
            {"job_id": str(uuid4())},
            {"workspace_id": str(uuid4())},
            {"connection_id": str(uuid4())},
            {"turn_id": str(uuid4())},
            {"turn_revision": claim.turn_revision + 1},
            {"snapshot_digest": "0" * 64},
        ):
            with pytest.raises(MessagingError, match="^INVALID_INPUT$"):
                await h.kernel.finish_stale_turn(claim)
            assert await query(h, statement, j=claim.job_id) == before

    async def unexpected_observed(connection, sql, params):
        raw = await execute(connection, sql, params)
        if "SELECT platform.turn_consumer_finalize(" in sql:
            assert raw["code"] == "STALE"
            return raw | {"code": "OBSERVED"}
        return raw

    with monkeypatch.context() as corrupt:
        corrupt.setattr(messaging_db, "call", unexpected_observed)
        with pytest.raises(MessagingError, match="^INVALID_INPUT$"):
            await h.kernel.finish_stale_turn(claim)
    [prepared] = await query(h, statement, j=claim.job_id)
    assert prepared["status"] == "RUNNING" and prepared["turn_input"]["schema_version"] == 2
    assert "stale_ai_generation" not in prepared["turn_input"]

    foreign = uuid4()
    with pytest.raises(MessagingError, match="^STALE_CLAIM$"):
        await h.kernel.finish_stale_turn(claim.model_copy(update={"claim_token": foreign}))

    async def expire_before_finalization(stage):
        if stage == "turn_after_commit":
            assert not worker_active()
            await query(
                h,
                "UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=:j RETURNING id",
                j=claim.job_id,
            )

    with monkeypatch.context() as expire:
        expire.setattr(h.kernel, "_barrier", expire_before_finalization)
        with pytest.raises(MessagingError, match="^STALE_CLAIM$"):
            await h.kernel.finish_stale_turn(claim)
    with pytest.raises(MessagingError, match="^STALE_CLAIM$"):
        await h.kernel.replay_turn(claim.job_id, claim.claim_token)
    assert await query(h, statement, j=claim.job_id) == [prepared]


@pytest.mark.parametrize(
    "finalization", ["accepted", "job_id", "turn_id", "turn_revision", "not_allowed", "lost_ack"]
)
async def test_first_enable_between_stale_turn_transactions(search_pg, monkeypatch, finalization):
    h = search_pg
    cid, claim, _ = await source_turn(h)
    assert (await read(h, cid))["policy"] == "OFF_UNUSED"
    await owner(h, cid, "TAKEOVER")
    turn = {"id": claim.turn_id}
    before = await turn_jobs(h, turn)
    input_sql = "SELECT turn_input FROM platform.messaging_jobs WHERE id=:j"
    saved = None
    replies = []
    damage = {
        "job_id": {"job_id": str(uuid4())},
        "turn_id": {"turn_id": str(uuid4())},
        "turn_revision": {"turn_revision": claim.turn_revision + 1},
        "not_allowed": {"code": "NOT_ALLOWED"},
    }.get(finalization, {})
    lost_ack = SQLAlchemyError("lost acknowledgement after M3 COMMIT")
    execute = messaging_db.call

    async def enable_between_transactions(stage):
        nonlocal saved
        if stage == "turn_after_commit":
            assert not worker_active() and saved is None
            saved = await scalar(h, input_sql, j=claim.job_id)
            assert isinstance(saved, dict)
            assert saved["schema_version"] == 2 and saved["control_generation"] == 2
            assert "stale_ai_generation" not in saved
            result = (await policy(h, claim.connection_id, "ENABLE"))["result"]
            assert (result["change"], result["previous_policy"], result["accepted_policy"]) == (
                "ENABLED",
                "OFF_UNUSED",
                "ON",
            )
        elif stage == "turn_finalize_after_commit" and finalization == "lost_ack":
            raise lost_ack

    async def observe_finalize(connection, sql, params):
        raw = await execute(connection, sql, params)
        if "SELECT platform.turn_consumer_finalize(" in sql:
            assert (params["job"], params["token"]) == (claim.job_id, claim.claim_token)
            replies.append(raw)
            if damage:
                return raw | damage
        return raw

    worker, model = application(h)
    replay = AsyncMock(wraps=h.kernel.replay_turn)
    with monkeypatch.context() as boundary, observe_enqueues(h) as enqueues:
        boundary.setattr(h.kernel, "_barrier", enable_between_transactions)
        boundary.setattr(messaging_db, "call", observe_finalize)
        boundary.setattr(h.kernel, "replay_turn", replay)
        if damage:
            with pytest.raises(MessagingError, match="^INVALID_INPUT$"):
                await worker.execute(claim)
        elif finalization == "lost_ack":
            with pytest.raises(SQLAlchemyError) as escaped:
                await worker.execute(claim)
            assert escaped.value is lost_ack
            replay.assert_awaited_once_with(claim.job_id, claim.claim_token)
        else:
            await worker.execute(claim)

    assert replies == [
        {
            "code": "STALE",
            "job_id": str(claim.job_id),
            "turn_id": str(claim.turn_id),
            "turn_revision": claim.turn_revision,
        },
    ]
    assert saved is not None and await scalar(h, input_sql, j=claim.job_id) == saved
    assert (
        await scalar(
            h,
            "SELECT count(*) FROM platform.turn_consumer_receipts WHERE job_id=:j",
            j=claim.job_id,
        )
        == 0
    )
    assert enqueues == [claim.job_id] and not model.requests and h.adapter.calls == 0
    after = await turn_jobs(h, turn)
    if damage:
        assert after == before
    else:
        assert_turn_completed(
            [job for job in after if job["step"] in ("GROUP", "TEST_CONSUME")], "STALE"
        )
        assert [j for j in after if j["id"] != claim.job_id] == [
            j for j in before if j["id"] != claim.job_id
        ]
