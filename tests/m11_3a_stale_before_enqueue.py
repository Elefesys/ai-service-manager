"""G1: a real AI turn loses its generation at TAKEOVER before any AI job exists."""

import asyncio
from uuid import UUID

import pytest
from asm.messaging.errors import MessagingError
from asm.messaging.results import TurnJobClaim
from asm.messaging.worker import run
from m10_ops_recovery_fixtures import recovery_operator
from m11_2e_f1 import OPS_PREFIX, ORIGIN, Settings, browser_session, login, ops_incidents
from m11_3a_g1 import (
    CLARIFICATION,
    by_id,
    control_body,
    counters,
    event,
    open_case,
    owner_command,
    prefix,
    report,
    snapshot,
    views,
)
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
from m11_a1_fixtures import drain
from sqlalchemy import event as sql_event
from test_m2_1_postgres import query

pytestmark = pytest.mark.integration


async def follow(h, worker, workspace, job_id):
    """Allow live leases and retries to expire naturally. No updates to queue state or clock."""
    stop = asyncio.Event()
    runner = asyncio.create_task(
        run(
            "worker",
            worker.database,
            h.adapter,
            stop,
            files=worker.files,
            telegram=worker.telegram,
            ai=worker.ai,
        )
    )
    scheduler = asyncio.create_task(run("scheduler", worker.database, h.adapter, stop))
    try:
        async with asyncio.timeout(300):
            previous = None
            while True:
                [job] = await query(
                    h,
                    """SELECT status,attempt_count,error_code,lease_until
                      FROM platform.messaging_jobs WHERE (workspace_id,id)=(:w,:j)""",
                    w=workspace,
                    j=job_id,
                )
                state = (job["status"], job["attempt_count"])
                if state != previous:
                    report("C0_progress", job_id=job_id, **job)
                    previous = state
                if job["status"] in {"SUCCEEDED", "DEAD"}:
                    return
                await asyncio.sleep(0.15)
    finally:
        stop.set()
        await asyncio.gather(runner, scheduler)


@pytest.mark.parametrize("at_takeover", ["claimed", "ready"])
async def test_takeover_before_enqueue(scheduling_pg, auth, monkeypatch, at_takeover):
    h = scheduling_pg
    async with open_case(h, auth, monkeypatch) as s:
        operator = await s.stack.enter_async_context(recovery_operator(h.migrator))
        ops = await s.stack.enter_async_context(browser_session(Settings(auth_origins=(ORIGIN,))))
        assert (
            await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        ).status_code == 200
        empty = (False, {"count": 0, "items": []})
        assert await ops_incidents(ops) == empty
        start = await s.start()
        worker, model = start()
        assert worker.ai.config.prompt_revision == "conversation_v9"
        metrics = counters(s, model)
        original = event(100002, 502, CLARIFICATION)
        await s.send(original)
        async with asyncio.timeout(12):
            while True:
                await worker.run_once()
                before = await snapshot(h, s.cid)
                ready = [
                    j
                    for j in before["jobs"]
                    if j["step"] == "TEST_CONSUME" and j["status"] == "READY"
                ]
                if ready:
                    break
                await asyncio.sleep(0.08)
        [source] = ready
        [message] = [m for m in before["messages"] if m["provider_message_id"] == "502"]
        member = by_id(before["turn_messages"], message["id"], "message_id")
        turn = by_id(before["turns"], member["turn_id"])
        assert source["turn_id"] == turn["id"] and source["attempt_count"] == 0
        assert turn["control_generation"] == 2 and turn["activation_fence_seq"] is not None
        current, _, _ = await views(s)
        assert current["control_mode"] == "AI" and int(current["control_generation"]) == 2
        held = None
        if at_takeover == "claimed":
            held = await worker.database.claim_job(worker.worker_id)
            assert type(held) is TurnJobClaim and held.job_id == source["id"]
            assert held.step == "TEST_CONSUME" and held.attempt_count == 1

        receipt = await owner_command(
            s.owner, s.token, prefix(s.cid) + "/takeover", control_body(current)
        )
        assert receipt["accepted_mode"] == "HUMAN" and int(receipt["accepted_generation"]) == 3
        ws = UUID(receipt["workspace_id"])
        refusals = []

        def observe(ctx):
            if "platform.ai_delivery_enqueue(" in (ctx.statement or ""):
                exc = ctx.original_exception
                refusals.append((exc.sqlstate, exc.diag.message_primary))

        engine = worker.database._engine.sync_engine
        sql_event.listen(engine, "handle_error", observe)
        escaped = None
        try:
            if held is None:
                await follow(h, worker, ws, source["id"])
            else:
                try:
                    await worker.execute(held)
                except MessagingError as exc:
                    escaped = exc.code.value
        finally:
            sql_event.remove(engine, "handle_error", observe)

        after = await snapshot(h, s.cid)
        job = by_id(after["jobs"], source["id"])
        dead, health = await ops_incidents(ops)
        report(
            "C0_result",
            at_takeover=at_takeover,
            conversation=s.cid,
            message=message["id"],
            turn=turn["id"],
            job=job["id"],
            status=job["status"],
            attempts=job["attempt_count"],
            outcome=job["turn_outcome"],
            error=job["error_code"],
            leased=bool(job["lease_until"]),
            refusals=refusals,
            escaped=escaped,
            ops_dead=dead,
            ops_count=health["count"],
            incidents=[(i["id"], i["reason_code"]) for i in health["items"]],
            before=metrics,
            after=counters(s, model),
        )
        control, _, items = await views(s)
        assert control["control_mode"] == "HUMAN" and int(control["control_generation"]) == 3
        assert by_id(items, message["id"], "message_id")["current"]["text"] == CLARIFICATION
        assert not after["runs"] and not after["ai_deliveries"] and not after["outbox"]
        assert counters(s, model) == metrics and after["commercial"] == before["commercial"]
        assert [j["step"] for j in after["jobs"] if j["turn_id"] == turn["id"]] == [
            "GROUP",
            "TEST_CONSUME",
        ]
        assert (job["status"], job["turn_outcome"], job["attempt_count"], escaped) == (
            "SUCCEEDED",
            "STALE",
            1,
            None,
        )
        assert (
            job["completed_at"]
            and job["error_code"] is job["worker_id"] is job["lease_until"] is None
        )
        [released] = await query(
            h,
            """SELECT claim_token IS NULL AS released
            FROM platform.messaging_jobs WHERE (workspace_id,id)=(:w,:j)""",
            w=ws,
            j=job["id"],
        )
        assert released["released"] and (dead, health) == empty
        await s.send(original)
        fresh, fresh_model = start()
        assert await fresh.database.recover_expired() == 0
        await drain(h, fresh)
        assert await snapshot(h, s.cid) == after and await ops_incidents(ops) == empty
        assert not fresh_model.requests and counters(s, model) == metrics
