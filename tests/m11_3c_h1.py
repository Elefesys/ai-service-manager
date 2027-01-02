"""C8 H1 after 0065. Four Telegram journeys across a real one-minute deadline."""

import asyncio
import re
from contextlib import AsyncExitStack
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import m11_1b_fixtures
import m11_a1
import pytest
from asm.foundation import Settings
from asm.messaging.database import worker_active
from m7_scheduling_fixtures import POLICY
from m8_payment_obligation_fixtures import fixed_price, terms
from m9_client_question_followup_fixtures import FOLLOWUP, PROMPT
from m10_ops_recovery_fixtures import recovery_operator, workspace_path
from m11_1b import sent_quote
from m11_1b_fixtures import journey, photo_request
from m11_2e_f1 import OPS_PREFIX, ORIGIN, browser_session, login, ops_incidents
from m11_3a_g1 import by_id
from m11_3a_g1_fixtures import snapshot, views
from m11_3c_h1_fixtures import (
    H1Wire,
    chromium,
    delivery_totals,
    observe_timer,
    report,
    restart_worker,
    timer_worker,
    wait_due,
)
from m11_3c_replied_before_due import ASK, run_until_timer
from m11_a1 import ZONE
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
from m11_a1_fixtures import drain, reply, scheduling_action, verify_agreement
from test_m2_1_postgres import query
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_intents_postgres import SchedulingFake
from test_m7_scheduling_owner_day_postgres import day_route
from test_m9_appointment_reminder_postgres import execute
from test_tenancy_postgres import BA, UA, A

pytestmark = pytest.mark.integration
TIMER = "SEND_CLIENT_QUESTION_FOLLOWUP"
REPLY = "Завтра"
EMPTY_OPS = (False, {"count": 0, "items": []})


async def timer(h, job_id):
    [row] = await query(
        h,
        """SELECT f.id,f.conversation_id,f.client_id,f.connection_id,f.chat_id,f.run_id,f.control_generation,
                  f.question_outbox_id,f.question_outbox_version,f.source_message_id,f.source_version,
                  f.request_id,f.session_id,f.sent_at,f.due_at,f.expires_at,f.deferred_until,
                  f.skip_reason,f.message_id,f.dispatch_started_at,j.outbox_id,j.available_at,j.completed_at,
                  j.status,j.error_code,j.attempt_count,j.lease_until,j.worker_id,j.last_attempt_id,
                  j.claim_token IS NOT NULL AS claimed,coalesce(j.telegram_probe_claim=j.claim_token,false) AS probe_bound,
                  b.status AS delivery,b.attempt_id AS outbox_attempt,b.provider_message_id
             FROM platform.client_question_followups f JOIN platform.messaging_jobs j
               ON (j.workspace_id,j.id)=(f.workspace_id,f.id)
             LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
            WHERE (f.workspace_id,f.id)=(:w,:job)""",
        w=A,
        job=job_id,
    )
    return dict(row)


async def inbound(h, event):
    [row] = await query(
        h,
        """SELECT r.id AS receipt,r.connection_id,i.id AS inbox,i.status AS inbox_status,i.result_code,
                  i.received_at,i.completed_at,i.message_id,j.id AS job,j.status AS job_status,
                  m.conversation_id,m.provider_message_id,m.occurred_at
             FROM platform.telegram_update_receipts r JOIN platform.inbox_events i
               ON (i.workspace_id,i.id,i.connection_id)=(r.workspace_id,r.inbox_id,r.connection_id)
             JOIN platform.messaging_jobs j ON (j.workspace_id,j.inbox_id,j.kind)
               =(i.workspace_id,i.id,'PROCESS_INBOX')
             LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(i.workspace_id,i.message_id)
            WHERE r.workspace_id=:w AND r.update_id=:update AND r.result_code='QUEUED'""",
        w=A,
        update=str(event["update_id"]),
    )
    if row["inbox_status"] == "PROCESSED":
        assert row["result_code"] == "PROCESSED" and row["job_status"] == "SUCCEEDED"
        assert row["provider_message_id"] == str(event["business_message"]["message_id"])
    return dict(row)


def no_dispatch(state):
    assert all(
        state[field] is None
        for field in (
            "message_id",
            "outbox_id",
            "dispatch_started_at",
            "outbox_attempt",
            "last_attempt_id",
            "delivery",
        )
    )


def assert_transport(s, text, provider_id, target):
    [(at, body, ack)] = [entry for entry in s.wire.effects if entry[1]["text"] == text]
    assert body == {"text": text, "chat_id": target["chat_id"], "business_connection_id": EXTERNAL}
    assert ack == provider_id
    assert [(at, body)] == [entry for entry in s.wire.posts if entry[1]["text"] == text]
    return at


async def outbox(h, box_id):
    [row] = await query(
        h,
        """SELECT id,message_id,kind,connection_id,status,attempt_id,provider_message_id,completed_at
                FROM app.outbox_events WHERE (workspace_id,id)=(:w,:box)""",
        w=A,
        box=box_id,
    )
    return dict(row)


async def prepare(h, s, monkeypatch, case):
    request = await photo_request(h, s)
    quote = await sent_quote(h, s, request, price=400_000, minutes=65)
    [consent] = [
        line for line in s.wire.sent[-1]["text"].splitlines() if line.startswith("Принимаю Q-")
    ]
    assert consent == f"Принимаю {quote['code']}" and quote["material"]["deposit"]["mode"] == "NONE"
    start = await s.start()
    worker, agreement_model = start()
    await asyncio.sleep(1.05)
    consent_event = reply(100003, 503, consent)
    await s.send(consent_event)
    await drain(h, worker)
    agreement = await verify_agreement(h, s.owner, request.url + "/quote", quote, consent)
    assert not agreement_model.requests

    monkeypatch.setattr(m11_a1, "A1Model", SchedulingFake)
    worker, question_model = start()
    ask_event = reply(100004, 504, ASK)
    await s.send(ask_event)
    question = await scheduling_action(h, s.cid, ASK, await run_until_timer(h, worker))
    assert len(question_model.requests) == 1 and question["delivery_status"] == "SENT"
    assert (
        question["result"]["outcome"] == "CLARIFICATION"
        and question["result"]["preference"]["question"] == "DATE"
    )
    job = await scalar(
        h,
        "SELECT id FROM platform.client_question_followups WHERE question_outbox_id=:id",
        id=question["outbox_id"],
    )
    target = await timer(h, job)
    source = await inbound(h, ask_event)
    photo = await inbound(h, request.event)
    [photo_run] = await query(
        h,
        """SELECT r.id,r.media_pin FROM platform.ai_runs r JOIN platform.service_request_agent_intents i
               ON (i.workspace_id,i.run_id)=(r.workspace_id,r.id)
            WHERE (r.workspace_id,r.conversation_id)=(:w,:c)
              AND (i.request_id,i.source_message_id)=(:request,:message)""",
        w=A,
        c=s.cid,
        request=request.effect["request_id"],
        message=photo["message_id"],
    )
    assert photo_run["media_pin"]["message_id"] == str(photo["message_id"])
    box = await outbox(h, question["outbox_id"])
    assert source["message_id"] == question["source_message_id"] == target["source_message_id"]
    assert question["source_version"] == target["source_version"]
    assert source["conversation_id"] == target["conversation_id"] == s.cid
    assert source["connection_id"] == box["connection_id"] == target["connection_id"]
    assert str(target["client_id"]) == request.detail["client_id"] == s.resumed["client_id"]
    assert (
        str(target["request_id"])
        == request.detail["request_id"]
        == question["selection"]["request_id"]
    )
    assert (
        str(target["session_id"]) == agreement["session_id"] == question["selection"]["session_id"]
    )
    assert target["run_id"] == question["run_id"] and target["question_outbox_id"] == box["id"]
    assert target["due_at"] == target["available_at"] == target["sent_at"] + timedelta(minutes=1)
    assert target["sent_at"] == box["completed_at"] and box["status"] == "SENT"
    assert target["status"] == "READY" and target["attempt_count"] == 0 and not target["claimed"]
    assert target["skip_reason"] is None and question["text"] == PROMPT
    assert_transport(s, PROMPT, box["provider_message_id"], target)
    no_dispatch(target)
    before_due = await scalar(h, "SELECT clock_timestamp()")
    assert before_due < target["due_at"] and delivery_totals(s.wire)["followup"] == {
        "posts": 0,
        "effects": 0,
    }
    report(
        case,
        "question",
        conversation=s.cid,
        client=target["client_id"],
        photo_inbox=photo["inbox"],
        photo_message=photo["message_id"],
        vision=s.wire.vision_calls,
        photo_run=photo_run["id"],
        vision_analysis=photo_run["media_pin"]["analysis_id"],
        quote=quote["quote_id"],
        acceptance=agreement["acceptance_id"],
        order=agreement["order_id"],
        request=target["request_id"],
        session=target["session_id"],
        source_inbox=source["inbox"],
        source_message=source["message_id"],
        source_version=target["source_version"],
        run=target["run_id"],
        question_message=box["message_id"],
        question_outbox=box["id"],
        timer=target["id"],
        sent=target["sent_at"],
        due=target["due_at"],
        at=before_due,
        counters=delivery_totals(s.wire),
    )
    return SimpleNamespace(
        target=target,
        quote=quote,
        agreement=agreement,
        source=source,
        box=box,
        events=(request.event, consent_event, ask_event),
        models=(request.model, agreement_model, question_model),
    )


async def drain_while_claimed(h, worker, timer_id):
    async with asyncio.timeout(14):
        while True:
            worked = await worker.run_once()
            if await worker.run_once(ai_only=True) or worked:
                continue
            jobs = await query(
                h,
                "SELECT id,kind,step,status,error_code FROM platform.messaging_jobs WHERE workspace_id=:w AND id<>:timer",
                w=A,
                timer=timer_id,
            )
            if all(row["status"] in {"SUCCEEDED", "DEAD"} for row in jobs):
                return jobs
            await asyncio.sleep(0.05)


async def answer_options(h, s, work, event, jobs):
    action = await scheduling_action(h, s.cid, REPLY, jobs)
    source = await inbound(h, event)
    assert (
        source["message_id"] == action["source_message_id"] and source["conversation_id"] == s.cid
    )
    assert source["received_at"] > work.target["sent_at"]
    assert action["delivery_status"] == "SENT" and action["intent"] == "list_availability"
    selection = action["selection"]
    assert (
        selection["conversation_id"],
        selection["client_id"],
        selection["request_id"],
        selection["quote_id"],
        selection["order_id"],
        selection["session_id"],
    ) == (
        str(s.cid),
        str(work.target["client_id"]),
        str(work.target["request_id"]),
        work.quote["quote_id"],
        work.agreement["order_id"],
        str(work.target["session_id"]),
    )
    offer = action["result"]["offer"]
    expected_date = work.source["occurred_at"].astimezone(ZONE).date() + timedelta(days=1)
    assert (offer["date"], offer["timezone"]) == (expected_date.isoformat(), ZONE.key)
    calendar = await owner_get(s.owner, day_route(expected_date))
    assert not calendar["entries"] and not calendar["history"] and calendar["timezone"] == ZONE.key
    expect_options = offer["options"]
    assert len(expect_options) == 4
    assert re.findall(r"S-[A-Z0-9]{6}", action["text"]) == [
        option["code"] for option in expect_options
    ]
    database_options = await query(
        h,
        """SELECT a.request_id,a.session_id,o.id,o.visit_start,o.visit_end,o.busy_start,o.busy_end,
                      EXISTS (SELECT 1 FROM app.resource_allocations l
                        WHERE (l.workspace_id,l.business_id,l.resource_id)=(a.workspace_id,a.business_id,a.resource_id)
                        AND l.released_at IS NULL AND l.occupied && tstzrange(o.busy_start,o.busy_end,'[)')) AS occupied
                 FROM app.availability_offers a JOIN app.availability_options o
                   ON (o.workspace_id,o.business_id,o.offer_id)=(a.workspace_id,a.business_id,a.id)
                WHERE (a.workspace_id,a.id)=(:w,:offer) ORDER BY o.visit_start""",
        w=A,
        offer=offer["offer_id"],
    )
    windows = []
    for offered, actual in zip(expect_options, database_options, strict=True):
        assert (actual["request_id"], actual["session_id"]) == (
            work.target["request_id"],
            work.target["session_id"],
        )
        assert not actual["occupied"] and str(actual["id"]) == offered["option_id"]
        start = actual["visit_start"].astimezone(ZONE)
        end = actual["visit_end"].astimezone(ZONE)
        assert (actual["visit_start"], actual["visit_end"]) == tuple(
            datetime.fromisoformat(offered[key]) for key in ("visit_start", "visit_end")
        )
        assert start.date() == end.date() == expected_date and 12 <= start.hour < 18
        assert end - start == timedelta(minutes=65)
        assert actual["visit_start"] - actual["busy_start"] == timedelta(minutes=15)
        assert actual["busy_end"] - actual["visit_end"] == timedelta(
            minutes=POLICY["buffer_after_minutes"]
        )
        busy_start = actual["busy_start"].astimezone(ZONE)
        busy_end = actual["busy_end"].astimezone(ZONE)
        assert any(
            span["start_minute"] <= busy_start.hour * 60 + busy_start.minute
            and busy_end.hour * 60 + busy_end.minute <= span["end_minute"]
            for span in calendar["working_intervals"]
        )
        windows.append(f"{start:%H:%M}–{end:%H:%M}")
    box = await outbox(h, action["outbox_id"])
    assert box["connection_id"] == work.target["connection_id"] and box["status"] == "SENT"
    assert_transport(s, action["text"], box["provider_message_id"], work.target)
    return SimpleNamespace(
        source=source,
        action=action,
        box=box,
        windows=windows,
        date=offer["date"],
        offer=offer["offer_id"],
    )


async def take_timer(h, worker, target):
    reached = await wait_due(h, target["due_at"])
    claim = await worker.database.claim_job(worker.worker_id)
    assert claim.kind == TIMER and claim.job_id == target["id"] and reached >= target["due_at"]
    return claim


async def race(h, s, work, worker, delivery, reached, release, case, trace):
    target = work.target
    claim = await take_timer(h, delivery, target)
    task = asyncio.create_task(delivery.execute(claim))
    try:
        async with asyncio.timeout(17):
            await reached.wait()
            state = await timer(h, target["id"])
            at = await scalar(h, "SELECT clock_timestamp()")
            assert state["status"] == "RUNNING" and state["claimed"] and state["probe_bound"]
            assert state["attempt_count"] == 1 and state["worker_id"] == delivery.worker_id
            assert target["due_at"] <= at < state["lease_until"] and trace == [
                ("probe", claim.job_id)
            ]
            assert await scalar(
                h,
                "SELECT claim_token=:token FROM platform.messaging_jobs WHERE id=:job",
                token=claim.claim_token,
                job=claim.job_id,
            )
            no_dispatch(state)
            assert delivery.database._engine.pool is not worker.database._engine.pool
            assert delivery_totals(s.wire)["followup"] == {"posts": 0, "effects": 0}
            report(
                case,
                "claimed",
                timer=claim.job_id,
                at=at,
                lease=state["lease_until"],
                due=state["due_at"],
                permits=0,
            )
            event = reply(100005, 505, REPLY)
            await s.send(event)
            pending = await inbound(h, event)
            assert (
                at <= pending["received_at"]
                and pending["inbox_status"] == "PENDING"
                and pending["message_id"] is None
            )
            if case == "processed":
                await drain_while_claimed(h, worker, target["id"])
            observed = await inbound(h, event)
            expected = "PROCESSED" if case == "processed" else "PENDING"
            assert observed["inbox_status"] == expected and not task.done()
            assert await timer(h, target["id"]) == state
            assert delivery_totals(s.wire)["followup"] == {"posts": 0, "effects": 0}
            released_at = await scalar(h, "SELECT clock_timestamp()")
            assert released_at < state["lease_until"]
            report(
                case,
                "before_release",
                inbox=observed["inbox"],
                inbox_status=expected,
                received=observed["received_at"],
                processed=observed["completed_at"],
                at=released_at,
            )
    finally:
        release.set()
        await task
    post_check = await timer(h, target["id"])
    no_dispatch(post_check)
    assert (
        not post_check["claimed"] and post_check["lease_until"] is post_check["worker_id"] is None
    )
    assert post_check["due_at"] == target["due_at"]
    assert trace == [("probe", claim.job_id), ("begin", claim.job_id)]
    if case == "waiting_inbox":
        assert post_check["status"] == "READY" and post_check["attempt_count"] == 0
        assert (
            post_check["skip_reason"]
            is post_check["completed_at"]
            is post_check["error_code"]
            is None
        )
        assert (
            post_check["available_at"] > released_at
            and post_check["available_at"] > target["due_at"]
        )
        assert (await inbound(h, event))["inbox_status"] == "PENDING"
        report(
            case,
            "wait_for_inbox",
            next_check=post_check["available_at"],
            due=post_check["due_at"],
            status=post_check["status"],
            stored_attempts=post_check["attempt_count"],
            permits=0,
        )
        inbox_claim = await worker.database.claim_job(worker.worker_id)
        assert inbox_claim.kind == "PROCESS_INBOX" and inbox_claim.job_id == pending["job"]
        await worker.execute(inbox_claim)
        assert (await inbound(h, event))["inbox_status"] == "PROCESSED"
    else:
        assert post_check["status"] == "SUCCEEDED" and post_check["skip_reason"] == "REPLIED"
        assert released_at <= post_check["completed_at"] < state["lease_until"]
        assert (
            observed["completed_at"] <= released_at
            and post_check["available_at"] == target["due_at"]
        )
    return event, post_check["available_at"]


async def restart(h, s, original):
    async with AsyncExitStack() as stack:
        worker, adapter = restart_worker(h, s, original, stack)
        assert worker.database._engine.pool is not original.database._engine.pool
        assert worker.worker_id != original.worker_id
        assert await worker.database.recover_expired() == 0
        await drain(h, worker)
        assert not adapter.requests


async def replay(h, s, worker, target, events):
    before = await snapshot(h, s.cid)
    states = [await inbound(h, event) for event in events]
    transport = (
        list(s.wire.calls),
        list(s.wire.posts),
        list(s.wire.effects),
        len(s.embeddings.requests),
    )
    for event in events:
        await s.send(event)
    await restart(h, s, worker)
    assert [await inbound(h, event) for event in events] == states
    assert await timer(h, target["id"]) == target and await snapshot(h, s.cid) == before
    assert (s.wire.calls, s.wire.posts, s.wire.effects, len(s.embeddings.requests)) == transport


@pytest.mark.parametrize("case", ["silent", "before_due", "processed", "waiting_inbox"])
@pytest.mark.asyncio
async def test_m11_3c_h1(scheduling_pg, auth, monkeypatch, case):
    h = scheduling_pg

    async def offline(_transport, _request):
        pytest.fail("Unexpected request outside the synthetic boundaries")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", offline)
    monkeypatch.setattr(m11_1b_fixtures, "Wire", H1Wire)
    await execute(
        h,
        """INSERT INTO platform.client_question_followup_policies(
        workspace_id,business_id,revision,enabled,delay_minutes,useful_minutes,
        policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes,owner_user_account_id)
        VALUES(:w,:b,1,true,1,30,:zone,0,0,0,:u)""",
        w=A,
        b=BA,
        zone=ZONE.key,
        u=UA,
    )
    async with (
        journey(h, auth, monkeypatch, terms("NONE", fixed_price(400_000)), paid=False) as s,
        recovery_operator(h.migrator) as operator,
        browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
        AsyncExitStack() as stack,
    ):
        assert (
            await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        ).status_code == 200
        assert await ops_incidents(ops) == EMPTY_OPS
        work = await prepare(h, s, monkeypatch, case)
        target = work.target
        assert await ops_incidents(ops) == EMPTY_OPS
        report(case, "ops_before_due", has_dead_jobs=False, dead=0)

        worker, answer_model = (await s.start())()
        trace = []
        reached, release = asyncio.Event(), asyncio.Event()

        async def barrier(stage):
            if stage == "client_question_before_permit":
                assert not worker_active()
                reached.set()
                await release.wait()

        raced = case in {"processed", "waiting_inbox"}
        delivery = timer_worker(h, worker, stack, barrier if raced else None)
        next_check = target["due_at"]
        with observe_timer(delivery, trace), observe_timer(worker, trace):
            if raced:
                event, next_check = await race(
                    h, s, work, worker, delivery, reached, release, case, trace
                )
                answer = await answer_options(h, s, work, event, await drain(h, worker))
            elif case == "before_due":
                await asyncio.sleep(1.05)
                event = reply(100005, 505, REPLY)
                await s.send(event)
                answer = await answer_options(h, s, work, event, await run_until_timer(h, worker))
                assert answer.box["completed_at"] < target["due_at"]
                assert await ops_incidents(ops) == EMPTY_OPS
                await delivery.execute(await take_timer(h, delivery, target))
            else:
                await delivery.execute(await take_timer(h, delivery, target))
                sent = await timer(h, target["id"])
                assert sent["delivery"] == "SENT" and sent["status"] == "SUCCEEDED"
                sent_at = assert_transport(s, FOLLOWUP, sent["provider_message_id"], target)
                assert (
                    target["due_at"]
                    <= sent["dispatch_started_at"]
                    <= sent_at
                    <= sent["completed_at"]
                )
                await replay(h, s, worker, sent, (work.events[-1],))
                report(
                    case,
                    "silence_after_restart",
                    **delivery_totals(s.wire)["followup"],
                    post_at=sent_at,
                    outbox=sent["outbox_id"],
                    message=sent["message_id"],
                    attempt=sent["outbox_attempt"],
                )
                await asyncio.sleep(1.05)
                event = reply(100005, 505, REPLY)
                await s.send(event)
                answer = await answer_options(h, s, work, event, await drain(h, worker))

        closed = await timer(h, target["id"])
        assert (
            closed["status"] == "SUCCEEDED"
            and closed["attempt_count"] == 1
            and closed["error_code"] is None
        )
        assert closed["lease_until"] is closed["worker_id"] is None and not closed["claimed"]
        assert closed["completed_at"] >= target["due_at"]
        assert closed["available_at"] == next_check and closed["due_at"] == target["due_at"]
        assert all(
            closed[field] == target[field]
            for field in (
                "id",
                "conversation_id",
                "question_outbox_id",
                "question_outbox_version",
                "sent_at",
                "expires_at",
                "session_id",
                "request_id",
            )
        )
        steps = [step for step, job in trace if job == target["id"]]
        if case == "silent":
            assert closed == sent and closed["skip_reason"] is None
            assert (
                closed["outbox_attempt"] == closed["last_attempt_id"] and closed["last_attempt_id"]
            )
            assert (
                steps == ["probe", "begin"]
                and answer.source["received_at"] > closed["completed_at"]
            )
        else:
            no_dispatch(closed)
            assert (
                closed["skip_reason"] == "REPLIED"
                and closed["completed_at"] >= answer.source["completed_at"]
            )
            assert (
                steps
                == (
                    {
                        "before_due": ["probe"],
                        "processed": ["probe", "begin"],
                        "waiting_inbox": ["probe", "begin", "probe"],
                    }[case]
                )
            )
        assert (
            await scalar(
                h,
                "SELECT count(*) FROM platform.client_question_followups WHERE workspace_id=:w",
                w=A,
            )
            == 1
        )
        assert len(answer_model.requests) == 1 and s.wire.vision_calls == 1 and not s.shop.requests
        expected = {"quote": 1, "question": 1, "options": 1, "followup": int(case == "silent")}
        totals = delivery_totals(s.wire)
        assert totals == {
            kind: {"posts": count, "effects": count} for kind, count in expected.items()
        }
        assert len(s.wire.effects) == len(s.wire.posts) == sum(expected.values())
        saved = await snapshot(h, s.cid)
        assert all(j["status"] == "SUCCEEDED" for j in saved["jobs"])
        assert len(saved["outbox"]) == sum(expected.values())
        assert all(
            saved["commercial"][key] == 0
            for key in (
                "reservation_holds",
                "appointments",
                "payment_obligations",
                "payment_checkout_attempts",
                "payment_movements",
                "fiscal_receipt_obligations",
            )
        )
        assert (
            await scalar(
                h, "SELECT count(*) FROM app.resource_allocations WHERE workspace_id=:w", w=A
            )
            == 0
        )
        assert (
            len(saved["runs"])
            == sum(len(model.requests) for model in (*work.models, answer_model))
            == 3
        )
        assert await ops_incidents(ops) == EMPTY_OPS
        report(
            case,
            "result",
            timer=closed["id"],
            due=closed["due_at"],
            next_check=closed["available_at"],
            completed=closed["completed_at"],
            job_status=closed["status"],
            skip=closed["skip_reason"],
            attempts=closed["attempt_count"],
            claimed=closed["claimed"],
            steps=steps,
            followup_message=closed["message_id"],
            followup_outbox=closed["outbox_id"],
            followup_dispatch=closed["dispatch_started_at"],
            followup_attempt=closed["outbox_attempt"],
            response_inbox=answer.source["inbox"],
            response_message=answer.source["message_id"],
            answer_run=answer.action["run_id"],
            answer_message=answer.box["message_id"],
            answer_outbox=answer.box["id"],
            answer_sent=answer.box["completed_at"],
            date=answer.date,
            zone=ZONE.key,
            offer=answer.offer,
            windows=answer.windows,
            counters=totals,
            has_dead_jobs=False,
            dead=0,
        )

        await replay(h, s, worker, closed, (*work.events, event))
        assert await ops_incidents(ops) == EMPTY_OPS
        report(
            case,
            "replayed",
            events=4,
            recovered=0,
            timer=closed["id"],
            counters=delivery_totals(s.wire),
            dead=0,
        )

        _, _, messages = await views(s)
        customer = by_id(messages, answer.source["message_id"], "message_id")
        assert customer["direction"] == "INBOUND" and customer["current"]["text"] == REPLY
        for box, expected_text in ((work.box, PROMPT), (answer.box, answer.action["text"])):
            row = by_id(messages, box["message_id"], "message_id")
            assert row["current"]["text"] == expected_text and row["delivery"]["status"] == "SENT"
        assert sum(row["current"]["text"] == FOLLOWUP for row in messages) == expected["followup"]
        if closed["message_id"]:
            assert (
                by_id(messages, closed["message_id"], "message_id")["delivery"]["status"] == "SENT"
            )
        health = (await ops.get(workspace_path() + "/health")).json()
        await chromium(
            s,
            auth,
            operator,
            case,
            dict(
                label=health["workspace"]["label"],
                timer=target["id"],
                question=work.box["message_id"],
                prompt=PROMPT,
                reply=answer.source["message_id"],
                answer=answer.box["message_id"],
                options_text=answer.action["text"],
                followup=closed["message_id"],
                followup_text=FOLLOWUP,
                message_count=len(messages),
            ),
        )
