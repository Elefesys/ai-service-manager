"""C8 G1: OWNER takeover, reconciliation and a fresh turn in two real Telegram paths."""

import asyncio
from contextlib import AsyncExitStack, contextmanager
from datetime import datetime

import pytest
from asm.foundation import Settings
from m10_ops_recovery_fixtures import recovery_operator
from m10_platform_ops_fixtures import OPS_PREFIX, browser_session
from m11_2e_f1 import ops_incidents
from m11_3a_g1 import (
    COMMERCIAL,
    browser_state,
    by_id,
    human_ingress,
    no_commercial,
    takeover_before_write,
)
from m11_3a_g1_fixtures import OLD_FACT, ai_claim, counters, event, snapshot, views
from m11_3a_g1_r4_fixtures import (
    FRESH_FACTS,
    FRESH_QUESTION,
    MANUAL,
    NEW_FACT,
    NEW_REPLY,
    OLD_QUESTION,
    OLD_REPLY,
    accepted,
    console,
    new_worker,
    open_case,
    post,
    report,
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
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import scalar
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_m6_quote_delivery_postgres import delivery
from test_m6_service_requests_api_postgres import route
from test_m10_platform_ops_postgres import ORIGIN, login
from test_tenancy_postgres import UA, A

pytestmark = pytest.mark.integration
EMPTY_OPS = (False, {"count": 0, "items": []})


@contextmanager
def observe_jobs(worker, *functions):
    calls = []
    selects = tuple(f"SELECT platform.{function}(" for function in functions)

    def observe(_connection, _cursor, statement, params, _context, _many):
        if statement.startswith(selects):
            calls.append(params["job"])

    engine = worker.database._engine.sync_engine
    sql_event.listen(engine, "before_cursor_execute", observe)
    try:
        yield calls
    finally:
        sql_event.remove(engine, "before_cursor_execute", observe)


async def see(browser, label, public, *, reload=True):
    context = public[1]

    async def verify(phase, **data):
        replaced = OLD_FACT if context["current_revision"]["text"] == NEW_FACT else None
        return await browser(phase, replaced=replaced, **data)

    await browser_state(verify, label, public, reload=reload)


async def ops_matches(ops, saved):
    jobs = {str(j["id"]): j["error_code"] for j in saved["jobs"] if j["status"] == "DEAD"}
    flagged, health = await ops_incidents(ops)
    assert flagged is bool(jobs) and len(jobs) == health["count"]
    assert {row["id"]: row["reason_code"] for row in health["items"]} == jobs
    response = await ops.get(f"{OPS_PREFIX}/workspaces/{A}/health")
    assert response.status_code == 200 and response.json()["jobs"]["expired_leases"]["count"] == 0
    return flagged, health


def bind_run(saved, model_input, resume, claim):
    run = by_id(saved["runs"], claim.job_id, "job_id")
    turn = by_id(saved["turns"], run["turn_id"])
    item = by_id(saved["turn_messages"], model_input["message"], "message_id")
    assert run["turn_id"] == turn["id"] == item["turn_id"] == claim.turn_id
    assert run["turn_revision"] == turn["revision"] == claim.turn_revision
    assert (
        run["control_generation"]
        == turn["control_generation"]
        == int(resume["accepted_generation"])
    )
    assert str(run["resume_receipt_id"]) == resume["receipt_id"] and turn["activation_fence_seq"]
    assert run["calls_used"] == 1
    return run


async def takeover_before_send(h, s, browser, worker, model):
    await s.send(event(100002, 502, OLD_QUESTION))
    generation = await ai_claim(worker)
    await worker.execute(generation)
    selected = await snapshot(h, s.cid)
    [candidate] = selected["ai_deliveries"]
    [model_input] = model.seen
    old_run = bind_run(selected, model_input, s.resumed, generation)
    report(
        "ordinary_reply_selected",
        conversation=s.cid,
        run=old_run["id"],
        result=old_run["result"],
        selected=candidate["selected_kind"],
        job=by_id(selected["jobs"], generation.job_id),
    )
    assert old_run["result"] == candidate["selected_kind"] == "reply"
    assert old_run["native_revision"] == str(selected["contexts"][0]["id"])
    assert by_id(selected["jobs"], generation.job_id)["status"] == "SUCCEEDED"
    claim = await worker.database.claim_job(worker.worker_id)
    assert claim.kind == "SEND_AI_TEXT" and claim.job_id == candidate["send_job_id"]

    gate, release = asyncio.Event(), asyncio.Event()

    async def hold_rights():
        gate.set()
        await release.wait()

    s.wire.before_probe = hold_rights
    with observe_jobs(worker, "ai_delivery_begin") as begins:
        doing = asyncio.create_task(worker.execute(claim))
        try:
            async with asyncio.timeout(12):
                await gate.wait()
            assert not doing.done() and s.wire.before_probe is None and not begins
            assert s.wire.can_reply
            paused = await snapshot(h, s.cid)
            [conversation] = paused["conversation"]
            [box] = paused["outbox"]
            held = by_id(paused["jobs"], claim.job_id)
            reached_at = await scalar(h, "SELECT clock_timestamp()")
            assert conversation["control_mode"] == "AI" and conversation["control_generation"] == 2
            assert paused["rights"][0]["can_reply"] and paused["rights"][0]["is_enabled"]
            assert held["status"] == "RUNNING" and held["lease_until"] > reached_at
            assert (
                held["attempt_count"] == 1 and held["worker_id"] and held["last_attempt_id"] is None
            )
            assert await scalar(
                h,
                "SELECT claim_token IS NOT NULL FROM platform.messaging_jobs WHERE id=:j",
                j=claim.job_id,
            )
            assert box["id"] == claim.outbox_id == candidate["outbox_id"]
            assert box["message_id"] == candidate["message_id"]
            assert (box["status"], box["attempt_id"], box["provider_message_id"]) == (
                "PENDING",
                None,
                None,
            )
            old_in_console = by_id((await views(s))[2], candidate["message_id"], "message_id")
            assert old_in_console["current"]["text"] == OLD_REPLY
            assert old_in_console["delivery"]["status"] == "PENDING"
            benchmark = counters(s, model)
            assert (benchmark["model"], benchmark["send"], benchmark["accepted"]) == (1, 0, 0)
            report(
                "before_send_admission",
                conversation=s.cid,
                at=reached_at,
                lease_until=held["lease_until"],
                turn=old_run["turn_id"],
                run=old_run["id"],
                generation_job=generation.job_id,
                message=box["message_id"],
                input_message=model_input["message"],
                outbox=box["id"],
                job=claim.job_id,
                generation=conversation["control_generation"],
                version=conversation["version"],
                attempts=held["attempt_count"],
                permits=0,
                counters=benchmark,
            )

            command = await browser("takeover")
            receipt = accepted(command, "TAKEOVER_before_send")
            control, context, _ = await views(s)
            accepted_at = datetime.fromisoformat(receipt["accepted_at"])
            committed = await scalar(h, "SELECT clock_timestamp()")
            assert reached_at <= accepted_at <= committed < held["lease_until"]
            assert not doing.done() and not begins and counters(s, model) == benchmark
            assert receipt["operation"] == "TAKEOVER" and receipt["previous_mode"] == "AI"
            assert control["control_mode"] == receipt["accepted_mode"] == "HUMAN"
            assert control["control_generation"] == receipt["accepted_generation"] == "3"
            assert (
                control["context_version"]
                == receipt["context_version"]
                == str(conversation["version"])
            )
            assert context["current_revision"]["revision_id"] == str(
                conversation["human_context_revision_id"]
            )
            report(
                "takeover_before_send",
                conversation=s.cid,
                receipt=receipt["receipt_id"],
                audit=receipt["audit_event_id"],
                at=receipt["accepted_at"],
                observed=committed,
                generation=3,
                context_version=control["context_version"],
            )
        finally:
            release.set()
            await doing
            s.wire.before_probe = None

    await drain(h, worker)
    stopped = await snapshot(h, s.cid)
    terminal = by_id(stopped["jobs"], claim.job_id)
    [failed] = stopped["outbox"]
    assert begins == [claim.job_id]
    assert terminal["completed_at"] < held["lease_until"] and terminal["lease_until"] is None
    assert (terminal["status"], terminal["error_code"], terminal["attempt_count"]) == (
        "DEAD",
        "NOT_ALLOWED",
        1,
    )
    assert terminal["last_attempt_id"] is None
    assert failed["id"] == box["id"] and failed["message_id"] == box["message_id"]
    assert (
        failed["status"],
        failed["error_code"],
        failed["attempt_id"],
        failed["provider_message_id"],
    ) == (
        "FAILED",
        "NOT_ALLOWED",
        None,
        None,
    )
    for field in ("inbox", "messages", "rights", "runs", "ai_deliveries", "provider_calls"):
        assert stopped[field] == paused[field]
    assert counters(s, model) == benchmark and not s.wire.acknowledged
    no_commercial(stopped)
    shown = by_id((await views(s))[2], failed["message_id"], "message_id")
    assert shown["current"]["text"] == OLD_REPLY and shown["delivery"]["status"] == "FAILED"
    report(
        "old_send_finished",
        conversation=s.cid,
        job=terminal,
        outbox=failed,
        permits=0,
        counters=benchmark,
    )


async def human_jobs(h, s, worker, model):
    with observe_jobs(worker, "ai_delivery_enqueue", "ai_provider_enqueue") as enqueues:
        await human_ingress(h, s, worker, model, update_id=100003, provider_message=503)
    assert not enqueues
    saved = await snapshot(h, s.cid)
    clarification = by_id(saved["messages"], "503", "provider_message_id")
    member = by_id(saved["turn_messages"], clarification["id"], "message_id")
    jobs = [j for j in saved["jobs"] if j["turn_id"] == member["turn_id"]]
    assert [j["step"] for j in jobs] == ["GROUP", "TEST_CONSUME"]
    assert (jobs[0]["turn_outcome"], jobs[1]["turn_outcome"]) == ("GROUPED", "STALE")
    for job in jobs:
        assert job["status"] == "SUCCEEDED" and job["attempt_count"] == 1 and job["completed_at"]
        assert job["lease_until"] is job["worker_id"] is job["error_code"] is None
        assert await scalar(
            h, "SELECT claim_token IS NULL FROM platform.messaging_jobs WHERE id=:j", j=job["id"]
        )
    report("human_route", conversation=s.cid, message=clarification["id"], jobs=jobs, ai_enqueues=0)
    return saved


def checked_delivery(s, state, message, text, index):
    box = by_id(state["outbox"], message["message_id"], "message_id")
    job = by_id(state["jobs"], box["id"], "outbox_id")
    [conversation] = state["conversation"]
    assert (box["status"], job["status"], job["attempt_count"], job["last_outcome"]) == (
        "SENT",
        "SUCCEEDED",
        1,
        "SUCCESS",
    )
    assert box["attempt_id"] and box["attempt_id"] == job["last_attempt_id"]
    assert message["delivery"]["status"] == "SENT" and message["delivery"]["error_code"] is None
    assert message["direction"] == "OUTBOUND" and message["current"]["text"] == text
    sent = s.wire.sent[index]
    ack = s.wire.acknowledged[index]
    assert sent == {
        "text": text,
        "chat_id": conversation["provider_chat_id"],
        "business_connection_id": EXTERNAL,
    }
    assert str(ack["chat"]["id"]) == conversation["provider_chat_id"]
    assert (
        ack["business_connection_id"] == EXTERNAL
        and str(ack["message_id"]) == box["provider_message_id"]
    )
    return {
        "message": box["message_id"],
        "outbox": box["id"],
        "send_job": job["id"],
        "attempt": box["attempt_id"],
        "provider_message": box["provider_message_id"],
    }


async def owner_reply(h, s, browser, worker, model, before):
    [original] = before["conversation"]
    command = await browser("manual", text=MANUAL)
    written = accepted(command, "MANUAL", 202)
    queued = await snapshot(h, s.cid)
    [receipt] = await query(
        h,
        """SELECT id, actor_user_account_id, message_id, outbox_id, audit_event_id
                FROM platform.messaging_command_receipts WHERE (workspace_id,id)=(:w,:id)""",
        w=A,
        id=written["receipt_id"],
    )
    assert (
        written["message_id"] == str(receipt["message_id"])
        and receipt["actor_user_account_id"] == UA
    )
    assert by_id(queued["outbox"], receipt["outbox_id"])["status"] == "PENDING"
    [after_command] = queued["conversation"]
    assert after_command["control_mode"] == "HUMAN"
    # A newly accepted manual intent advances the fence even in HUMAN.
    assert after_command["control_generation"] == original["control_generation"] + 1
    assert counters(s, model)["send"] == 0

    await drain(h, worker)
    saved = await snapshot(h, s.cid)
    public = await views(s)
    control, _, messages = public
    message = by_id(messages, written["message_id"], "message_id")
    delivered = checked_delivery(s, saved, message, MANUAL, 0)
    assert control["control_mode"] == "HUMAN"
    assert control["control_generation"] == str(after_command["control_generation"])
    assert by_id(saved["messages"], written["message_id"])["manual_author"] == UA
    assert saved["runs"] == before["runs"] and saved["ai_deliveries"] == before["ai_deliveries"]
    assert (model.calls_entered, len(s.wire.sent), len(s.wire.acknowledged)) == (1, 1, 1)
    no_commercial(saved)
    report(
        "manual_delivered",
        conversation=s.cid,
        receipt=receipt["id"],
        author=UA,
        audit=receipt["audit_event_id"],
        generation=control["control_generation"],
        context_version=control["context_version"],
        **delivered,
        counters=counters(s, model),
    )
    await see(browser, "manual", public)
    return command


async def reconcile_and_resume(h, s, browser, worker, model):
    prior, base, _ = await views(s)
    before = await snapshot(h, s.cid)
    metrics = counters(s, model)
    reconciliation = await browser("reconcile", text=NEW_FACT)
    revised = accepted(reconciliation, "reconcile")
    public = await views(s)
    current, context, _ = public
    assert (
        current["control_mode"] == "HUMAN"
        and current["control_generation"] == prior["control_generation"]
    )
    assert int(current["context_version"]) == int(prior["context_version"]) + 1
    assert revised["reviewed_ingress_checkpoint"] == base["ingress_checkpoint"]
    assert revised["reviewed_input_state_hash"] == base["input_state_hash"]
    assert revised["revision_id"] == context["current_revision"]["revision_id"]
    assert context["current_revision"]["text"] == NEW_FACT
    assert context["current_revision"]["actor_user_account_id"] == str(UA)
    assert revised["previous_revision_id"] == base["current_revision"]["revision_id"]
    saved = await snapshot(h, s.cid)
    assert saved["contexts"][:-1] == before["contexts"] and len(saved["contexts"]) == 2
    assert saved["contexts"][-1]["previous_revision_id"] == before["contexts"][0]["id"]
    for field in ("jobs", "runs", "outbox", "messages"):
        assert saved[field] == before[field]
    assert counters(s, model) == metrics
    report(
        "reconciled",
        conversation=s.cid,
        mode=current["control_mode"],
        generation=current["control_generation"],
        context_version=current["context_version"],
        revision=revised["revision_id"],
        previous=revised["previous_revision_id"],
        audit=revised["audit_event_id"],
    )
    await see(browser, "reconciled", public, reload=False)

    command = await browser("resume")
    resumed = accepted(command, "explicit_resume")
    await drain(h, worker)
    state = await views(s)
    current, context, _ = state
    after = await snapshot(h, s.cid)
    assert current["control_mode"] == resumed["accepted_mode"] == "AI"
    assert current["control_generation"] == resumed["accepted_generation"]
    assert int(current["control_generation"]) == int(prior["control_generation"]) + 1
    assert (
        current["context_version"]
        == resumed["context_version"]
        == revised["accepted_context_version"]
    )
    assert context["current_revision"]["revision_id"] == revised["revision_id"]
    assert (
        after["controls"][:-1] == saved["controls"]
        and after["controls"][-1]["activation_fence_seq"]
    )
    for field in ("jobs", "runs", "outbox", "messages", "contexts"):
        assert after[field] == saved[field]
    assert counters(s, model)["send"] == metrics["send"] and model.calls_entered == 1
    report(
        "resumed",
        conversation=s.cid,
        mode=current["control_mode"],
        generation=current["control_generation"],
        context_version=current["context_version"],
        revision=revised["revision_id"],
        receipt=resumed["receipt_id"],
        audit=resumed["audit_event_id"],
    )
    await see(browser, "resumed", state)
    return reconciliation, command


async def fresh_request(h, s, model, saved, run, boundary, messages):
    assert run["result"] == "no_reply" and boundary["result"] == "prepare_service_request"
    [effect] = await query(
        h,
        """SELECT run_id,request_id,request_revision,source_message_id,quote_id,phase
              FROM platform.service_request_agent_intents WHERE workspace_id=:w""",
        w=A,
    )
    assert effect["run_id"] == run["id"] and effect["phase"] == "DONE"
    assert str(effect["source_message_id"]) == boundary["message"]
    endpoint = route(s.cid)
    [card] = (await owner_get(s.owner, endpoint + "/cards"))["items"]
    detail = await owner_get(s.owner, f"{endpoint}?request_id={effect['request_id']}")
    assert detail["conversation_id"] == str(s.cid) and detail["client_id"] == s.resumed["client_id"]
    assert card["request_id"] == detail["request_id"] == str(effect["request_id"])
    assert card["revision"] == detail["revision"] == str(effect["request_revision"]) == "1"
    assert detail["intent_source"] == model.answer.intents[0].source.model_dump(mode="json")
    assert {row["field"]: row["value"] for row in detail["facts"]} == FLOWER | {
        "approximate_size": "45 mm"
    }
    for row in detail["facts"]:
        assert row["source"]["message_id"] == boundary["message"]
        assert row["source"]["source_version"] == boundary["source_version"]
        assert row["status"] == "client-stated" and not row["conflict"]
    view = await owner_get(s.owner, f"{endpoint}/{effect['request_id']}/quote")
    quote = view["quote"]
    assert view["status"] == "SENT" and quote["quote_id"] == str(effect["quote_id"])
    assert (quote["material"]["amount_minor"], quote["material"]["occupied_minutes"]) == (
        400_000,
        65,
    )
    dispatch = await delivery(h, quote)
    output = by_id(messages, dispatch["message_id"], "message_id")
    created = {"service_requests", "service_assessments", "price_calculations", "quotes"}
    assert all(saved["commercial"][key] == int(key in created) for key in COMMERCIAL)
    return output, quote["text"], dict(effect)


async def continue_turn(h, s, browser, worker, model, stage, receipt):
    older = await snapshot(h, s.cid)
    await s.send(event(100004, 504, FRESH_FACTS if stage == "write" else FRESH_QUESTION))
    claim = await ai_claim(worker)
    admitted = (await views(s))[0]
    await worker.execute(claim)
    await drain(h, worker)

    outcome = await snapshot(h, s.cid)
    public = await views(s)
    control, context, messages = public
    assert (control["control_mode"], control["control_generation"]) == (
        "AI",
        receipt["accepted_generation"],
    )
    if len(model.seen) != 2:
        report(
            "fresh_model_boundary_incomplete",
            conversation=s.cid,
            job=by_id(outcome["jobs"], claim.job_id),
            run=by_id(outcome["runs"], claim.job_id, "job_id")["id"],
            entries=model.calls_entered,
            validated=len(model.seen),
            counters=counters(s, model),
        )
        pytest.fail("The fresh model call did not yield an input-validated result")
    first, newest = model.seen
    assert newest["context"] == "G1-R2" and newest["message"] != first["message"]
    assert newest["effective_size"] == "45 mm" and set(newest["authors"]) == {
        "OWNER_MANUAL",
        "CLIENT_INBOUND",
    }
    run = bind_run(outcome, newest, receipt, claim)
    assert run["native_revision"] == context["current_revision"]["revision_id"]
    assert run["context_version"] == int(admitted["context_version"])
    assert run["id"] != older["runs"][0]["id"] and run["turn_id"] != older["runs"][0]["turn_id"]
    assert outcome["runs"][0] == older["runs"][0]
    assert by_id(outcome["jobs"], claim.job_id)["status"] == "SUCCEEDED"
    for job in older["jobs"]:
        assert by_id(outcome["jobs"], job["id"]) == job
    for box in older["outbox"]:
        assert by_id(outcome["outbox"], box["id"]) == box

    request = None
    if stage == "write":
        output, output_text, request = await fresh_request(
            h, s, model, outcome, run, newest, messages
        )
    else:
        assert run["result"] == "reply"
        [selected] = [row for row in outcome["ai_deliveries"] if row["job_id"] == claim.job_id]
        output = by_id(messages, selected["message_id"], "message_id")
        output_text = NEW_REPLY
        no_commercial(outcome)
    dispatched = checked_delivery(s, outcome, output, output_text, 1)
    metrics = counters(s, model)
    assert (
        model.calls_entered,
        metrics["model"],
        metrics["send"],
        len(s.wire.acknowledged),
        metrics["shop"],
    ) == (
        2,
        2,
        2,
        2,
        0,
    )
    report(
        "fresh_turn",
        boundary=stage,
        conversation=s.cid,
        generation=run["control_generation"],
        context_version=run["context_version"],
        run=run["id"],
        generation_job=run["job_id"],
        turn=run["turn_id"],
        revision=run["native_revision"],
        resume=run["resume_receipt_id"],
        source=newest["message"],
        source_version=newest["source_version"],
        authors=newest["authors"],
        **dispatched,
        commercial=request,
        counters=metrics,
    )
    await see(browser, "fresh", public)


async def replay_and_restart(h, s, browser, worker, model, ops, commands, incoming, webhook):
    before = await snapshot(h, s.cid)
    public = await views(s)
    previous_ops = await ops_matches(ops, before)
    metrics = counters(s, model)
    assert len(commands) == 6 and len(incoming) == 4
    for event_body in incoming:
        await webhook(event_body)
    for original in commands:
        result = await post(
            s.owner,
            s.token,
            original["path"],
            original["command"],
            key=original["key"],
        )
        assert (result["status"], result["body"]) == (
            original["status"],
            original["body"] | {"outcome": "REPLAY"},
        )

    async with AsyncExitStack() as stack:
        restarted, fresh_model = new_worker(h, s, worker, stack)
        assert restarted.database._engine.pool is not worker.database._engine.pool
        recovered = await restarted.database.recover_expired()
        assert recovered == 0
        await drain(h, restarted)
        assert fresh_model.calls_entered == 0
    after = await snapshot(h, s.cid)
    changes = [field for field in before if before[field] != after[field]]
    assert not changes, f"Unexpected changes after repeats: {', '.join(changes)}"
    now = await views(s)
    for index in (0, 1):
        for field in ("control_mode", "control_generation", "context_version"):
            assert now[index][field] == public[index][field]
    assert now[1]["current_revision"] == public[1]["current_revision"] and now[2] == public[2]
    assert counters(s, model) == metrics and await ops_matches(ops, after) == previous_ops
    report(
        "replayed",
        conversation=s.cid,
        webhooks=len(incoming),
        owner_commands=len(commands),
        recovered=recovered,
        generation=now[0]["control_generation"],
        revision=now[1]["current_revision"]["revision_id"],
        jobs=len(after["jobs"]),
        outbox=len(after["outbox"]),
        dead=previous_ops[1]["count"],
        counters=metrics,
    )
    await see(browser, "replayed", now)


@pytest.mark.parametrize("stage", ["write", "send"])
@pytest.mark.asyncio
async def test_m11_3a_g1_r4(scheduling_pg, auth, monkeypatch, stage):
    h = scheduling_pg
    case = open_case(h, auth, monkeypatch, reply_profile=stage == "send")
    async with case as (s, commands, incoming, webhook):
        operator = await s.stack.enter_async_context(recovery_operator(h.migrator))
        ops = await s.stack.enter_async_context(browser_session(Settings(auth_origins=(ORIGIN,))))
        assert (
            await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        ).status_code == 200
        assert await ops_incidents(ops) == EMPTY_OPS
        start = await s.start()
        worker, model = start()
        report(
            "journey",
            boundary=stage,
            conversation=s.cid,
            prompt=worker.ai.settings.config.prompt_revision,
        )
        async with console(s, auth) as browser:
            await see(browser, "initial", await views(s), reload=False)

            async def capture(phase, **data):
                result = await browser(phase, **data)
                if phase == "takeover":
                    commands.append(result)
                return result

            if stage == "write":
                await takeover_before_write(h, s, capture, worker, model)
            else:
                await takeover_before_send(h, s, capture, worker, model)
            stopped = await snapshot(h, s.cid)
            incident = await ops_matches(ops, stopped)
            assert incident[1]["count"] == 1
            [fault] = incident[1]["items"]
            expected = "DEPENDENCY_UNAVAILABLE" if stage == "write" else "NOT_ALLOWED"
            assert fault["reason_code"] == expected
            report("old_job_in_ops", conversation=s.cid, job=fault["id"], reason=expected, count=1)
            await see(browser, "takeover", await views(s))

            human = await human_jobs(h, s, worker, model)
            assert await ops_matches(ops, human) == incident
            manual = await owner_reply(h, s, browser, worker, model, human)
            revision, resume = await reconcile_and_resume(h, s, browser, worker, model)
            commands.extend((manual, revision, resume))
            # Each turn uses a finite EVAL_ONLY admission. Earlier reservations stay recorded.
            fresh_start = await s.start()
            fresh_worker, same_adapter = fresh_start()
            assert same_adapter is model
            previous_admission = worker.ai.settings.session_id
            fresh_admission = fresh_worker.ai.settings.session_id
            assert fresh_admission != previous_admission
            report(
                "eval_admissions",
                conversation=s.cid,
                previous=previous_admission,
                fresh=fresh_admission,
            )
            await continue_turn(h, s, browser, fresh_worker, model, stage, resume["body"]["result"])
            assert await ops_matches(ops, await snapshot(h, s.cid)) == incident
            await replay_and_restart(
                h, s, browser, fresh_worker, model, ops, commands, incoming, webhook
            )
