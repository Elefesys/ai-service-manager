"""C8 G1: verify takeover before applying a command and reproduce the first HUMAN failure."""

import asyncio
import json
from datetime import datetime

import pytest
from asm.messaging.worker import run
from m11_3a_g1_fixtures import (
    CLARIFICATION,
    TEXT,
    ai_claim,
    console,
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
from m11_a1 import verify_analysis
from m11_a1_fixtures import drain
from sqlalchemy import event as sql_event
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
COMMERCIAL = (
    "service_requests",
    "service_assessments",
    "price_calculations",
    "quotes",
    "quote_acceptances",
    "service_orders",
    "service_sessions",
    "reservation_holds",
    "appointments",
    "payment_obligations",
    "payment_checkout_attempts",
    "payment_movements",
    "fiscal_receipt_obligations",
)


def by_id(rows, value, key="id"):
    [row] = [row for row in rows if str(row[key]) == str(value)]
    return row


def no_commercial(saved):
    assert {key: saved["commercial"][key] for key in COMMERCIAL} == dict.fromkeys(COMMERCIAL, 0)


async def browser_state(browser, label, public, *, reload):
    control, context, messages = public
    assert (
        await browser(
            "observe",
            label=label,
            mode=control["control_mode"],
            fact=context["current_revision"]["text"],
            reload=reload,
            messages=[
                {
                    "id": item["message_id"],
                    "text": item["current"]["text"],
                    "direction": item["direction"],
                    "delivery": item["delivery"]["status"] if item["delivery"] else None,
                    "error": item["delivery"]["error_code"] if item["delivery"] else None,
                }
                for item in messages
            ],
        )
        == "observed"
    )


async def takeover_before_write(h, s, browser, worker, model):
    await s.send(event(100002, 502, TEXT, photo=True))
    claim = await ai_claim(worker)
    gate, release = asyncio.Event(), asyncio.Event()
    admissions, rejections = [], []
    engine = worker.database._engine.sync_engine

    async def hold_rights():
        gate.set()
        await release.wait()

    def before_cursor(_connection, _cursor, statement, params, _context, _many):
        if (
            "SELECT platform.ai_delivery_command(" in statement
            and params["operation"] == "TELEGRAM_PREPARE_SERVICE_REQUEST"
        ):
            admissions.append(str(params["job"]))

    def handle_error(context):
        if "SELECT platform.ai_delivery_command(" in (context.statement or ""):
            exc = context.original_exception
            rejections.append((exc.sqlstate, exc.diag.message_primary))

    sql_event.listen(engine, "before_cursor_execute", before_cursor)
    sql_event.listen(engine, "handle_error", handle_error)
    s.wire.before_probe = hold_rights
    doing = asyncio.create_task(worker.execute(claim))
    try:
        try:
            async with asyncio.timeout(12):
                await gate.wait()
            assert not doing.done() and s.wire.before_probe is None
            before = await snapshot(h, s.cid)
            paused = by_id(before["jobs"], claim.job_id)
            reached_at = await scalar(h, "SELECT clock_timestamp()")
            assert paused["status"] == "RUNNING" and paused["lease_until"] > reached_at
            assert paused["attempt_count"] == 1 and paused["worker_id"]
            assert not admissions and paused["last_attempt_id"] is None
            metrics = counters(s, model)
            assert (metrics["model"], metrics["send"], metrics["accepted"]) == (1, 0, 0)
            assert s.wire.can_reply and before["rights"][0]["can_reply"]
            assert before["rights"][0]["is_enabled"]
            [input_fact] = model.seen
            [saved_run] = before["runs"]
            [provider] = before["provider_calls"]
            [original] = before["conversation"]
            turn = by_id(before["turns"], saved_run["turn_id"])
            member = by_id(before["turn_messages"], input_fact["message"], "message_id")
            assert (saved_run["job_id"], saved_run["turn_id"], saved_run["turn_revision"]) == (
                claim.job_id,
                claim.turn_id,
                claim.turn_revision,
            )
            assert turn["id"] == member["turn_id"] == claim.turn_id
            assert turn["revision"] == claim.turn_revision
            assert (
                saved_run["control_generation"]
                == turn["control_generation"]
                == original["control_generation"]
                == int(s.resumed["accepted_generation"])
            )
            assert original["control_mode"] == "AI"
            assert str(saved_run["resume_receipt_id"]) == s.resumed["receipt_id"]
            assert saved_run["native_revision"] == str(before["contexts"][0]["id"])
            assert provider["run_id"] == saved_run["id"] and provider["completed_at"]
            assert saved_run["calls_used"] == 1 and saved_run["result"] is None
            assert saved_run["selected_at"] is None and before["outbox"] == []
            pin = saved_run["media_pin"]
            assert pin["message_id"] == input_fact["message"]
            knowledge = next(
                value
                for m in model.requests[0].request.messages
                if m.role == "context"
                and (value := json.loads(m.text)).get("revision") == "business_knowledge_v3"
            )
            assert knowledge["analysis"]["status"] == "ANALYSED"
            assert knowledge["analysis"]["analysis_id"] == pin["analysis_id"]
            media = await owner_get(
                s.owner,
                f"/api/v1/workspaces/{A}/businesses/{BA}/portfolio/conversations/{s.cid}",
            )
            await verify_analysis(h, s.wire, media, pin)
            no_commercial(before)
            report(
                "rights_wait",
                at=reached_at,
                lease_until=paused["lease_until"],
                conversation=s.cid,
                run=saved_run["id"],
                turn=turn["id"],
                turn_revision=turn["revision"],
                job=claim.job_id,
                context_version=saved_run["context_version"],
                generation=saved_run["control_generation"],
                message=input_fact["message"],
                source_version=input_fact["source_version"],
                result=input_fact["result"],
                outbox=paused["outbox_id"],
                attempt_id=None,
                analysis=pin["analysis_id"],
                file=pin["file_id"],
                file_version=pin["file_version"],
                provider_result=provider["result"],
                counters=metrics,
            )
            response = await browser("takeover")
            assert response["status"] == 200 and response["body"]["outcome"] == "ACCEPTED"
            receipt = response["body"]["result"]
            control, context, _ = await views(s)
            accepted_at = datetime.fromisoformat(receipt["accepted_at"])
            committed = await scalar(h, "SELECT clock_timestamp()")
            assert reached_at <= accepted_at <= committed < paused["lease_until"]
            assert not doing.done() and not admissions and counters(s, model)["send"] == 0
            assert receipt["operation"] == "TAKEOVER" and receipt["previous_mode"] == "AI"
            assert control["control_mode"] == receipt["accepted_mode"] == "HUMAN"
            assert int(control["control_generation"]) == original["control_generation"] + 1
            assert receipt["context_version"] == control["context_version"]
            assert context["current_revision"]["revision_id"] == str(
                original["human_context_revision_id"]
            )
            report(
                "takeover_committed",
                http=response["status"],
                observed_at=committed,
                control_generation=control["control_generation"],
                context_version=control["context_version"],
                revision=context["current_revision"]["revision_id"],
                receipt=receipt["receipt_id"],
                audit=receipt["audit_event_id"],
                accepted_at=receipt["accepted_at"],
                transport_paused=True,
            )
        finally:
            release.set()
            await doing
    finally:
        sql_event.remove(engine, "before_cursor_execute", before_cursor)
        sql_event.remove(engine, "handle_error", handle_error)
        s.wire.before_probe = None

    await drain(h, worker)
    after = await snapshot(h, s.cid)
    terminal = by_id(after["jobs"], claim.job_id)
    assert admissions == [str(claim.job_id)] and rejections == [("P2001", "AI_STALE")]
    assert terminal["status"] in {"SUCCEEDED", "DEAD"} and terminal["lease_until"] is None
    assert terminal["attempt_count"] == 1 and terminal["last_attempt_id"] is None
    assert terminal["completed_at"] < paused["lease_until"]
    for field in ("inbox", "messages", "rights", "runs", "ai_deliveries"):
        assert after[field] == before[field]
    assert counters(s, model) == metrics and after["outbox"] == []
    no_commercial(after)
    assert (await views(s))[0]["control_mode"] == "HUMAN"
    report("old_command_finished", job=terminal, rejection=rejections, counters=metrics)


async def human_ingress(h, s, worker, model, *, update_id, provider_message):
    before = await snapshot(h, s.cid)
    metrics = counters(s, model)
    generation = before["conversation"][0]["control_generation"]
    assert before["conversation"][0]["control_mode"] == "HUMAN"
    calls, denied = [], []
    engine = worker.database._engine.sync_engine

    def before_cursor(_connection, _cursor, statement, params, _context, _many):
        if "SELECT platform.ai_delivery_enqueue(" in statement:
            calls.append(params["job"])

    def handle_error(context):
        if "SELECT platform.ai_delivery_enqueue(" in (context.statement or ""):
            exc = context.original_exception
            denied.append(
                {
                    "sqlstate": exc.sqlstate,
                    "reason": exc.diag.message_primary,
                    "location": exc.diag.context.splitlines()[0],
                }
            )

    await s.send(event(update_id, provider_message, CLARIFICATION))
    sql_event.listen(engine, "before_cursor_execute", before_cursor)
    sql_event.listen(engine, "handle_error", handle_error)
    stop = asyncio.Event()
    loop = asyncio.create_task(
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
    try:
        async with asyncio.timeout(12):
            while True:
                current = await snapshot(h, s.cid)
                material = [
                    row
                    for row in current["messages"]
                    if row["provider_message_id"] == str(provider_message)
                ]
                if material and (
                    denied or all(j["status"] in {"SUCCEEDED", "DEAD"} for j in current["jobs"])
                ):
                    break
                await asyncio.sleep(0.04)
        loop_alive = not loop.done()
    finally:
        stop.set()
        try:
            await loop
        finally:
            sql_event.remove(engine, "before_cursor_execute", before_cursor)
            sql_event.remove(engine, "handle_error", handle_error)

    after = await snapshot(h, s.cid)
    state, context, visible = await views(s)
    [material] = material
    inbound = by_id(after["inbox"], material["id"], "message_id")
    public = by_id(visible, material["id"], "message_id")
    assert inbound["status"] == "PROCESSED" and public["direction"] == "INBOUND"
    assert public["delivery"] is None and public["current"]["text"] == CLARIFICATION
    assert state["control_mode"] == "HUMAN" and int(state["control_generation"]) == generation
    member = by_id(after["turn_messages"], material["id"], "message_id")
    turn = by_id(after["turns"], member["turn_id"])
    assert turn["control_generation"] == generation and turn["activation_fence_seq"] is None
    assert after["runs"] == before["runs"] and after["ai_deliveries"] == before["ai_deliveries"]
    assert counters(s, model) == metrics and after["outbox"] == before["outbox"]
    no_commercial(after)
    new_jobs = [j for j in after["jobs"] if j["turn_id"] == turn["id"]]
    report(
        "human_ingress",
        conversation=s.cid,
        mode=state["control_mode"],
        generation=generation,
        context_version=state["context_version"],
        native_revision=context["current_revision"]["revision_id"],
        message=material["id"],
        inbox=inbound["id"],
        inbound_status=inbound["status"],
        inbound_result=inbound["result_code"],
        turn=turn,
        jobs=new_jobs,
        enqueues=calls,
        errors=denied,
        now=await scalar(h, "SELECT clock_timestamp()"),
        has_resume_for_turn=any(
            r["operation"] == "RESUME" and r["accepted_generation"] == generation
            for r in after["controls"]
        ),
        loop_alive=loop_alive,
        counters=metrics,
    )
    assert not denied, (
        "C8-M11.3A-01: an accepted HUMAN input goes through AI enqueue and leaves a running job"
    )
    assert all(j["status"] == "SUCCEEDED" and not j["error_code"] for j in new_jobs)


@pytest.mark.asyncio
async def test_m11_3a_g1_command(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    async with open_case(h, auth, monkeypatch) as s:
        start = await s.start()
        worker, model = start()
        async with console(s, auth) as browser:
            await browser_state(browser, "initial", await views(s), reload=False)
            await takeover_before_write(h, s, browser, worker, model)
            await browser_state(browser, "takeover", await views(s), reload=True)
            await human_ingress(h, s, worker, model, update_id=100003, provider_message=503)


@pytest.mark.asyncio
async def test_m11_3a_g1_human_ingress_minimal(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    async with open_case(h, auth, monkeypatch) as s:
        start = await s.start()
        worker, model = start()
        current, _, _ = await views(s)
        receipt = await owner_command(
            s.owner,
            s.token,
            prefix(s.cid) + "/takeover",
            control_body(current),
        )
        assert receipt["accepted_mode"] == "HUMAN"
        report("minimal_takeover", http=200, **receipt)
        await human_ingress(h, s, worker, model, update_id=100002, provider_message=502)
