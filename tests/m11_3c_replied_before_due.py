"""C0 H1. What does Ops see when the client answered before a real TEST deadline?"""

import asyncio
from datetime import timedelta

import httpx
import m11_a1
import pytest
import test_tenancy_postgres as tenant
from asm.foundation import Settings
from m8_payment_obligation_fixtures import fixed_price, terms
from m9_client_question_followup_fixtures import FOLLOWUP, PROMPT, goal
from m10_ops_recovery_fixtures import recovery_operator
from m11_1b import sent_quote
from m11_1b_fixtures import journey, photo_request, record
from m11_2e_f1 import OPS_PREFIX, ORIGIN, browser_session, login, ops_incidents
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
from test_m3_1_native_context_postgres import scalar
from test_m7_scheduling_intents_postgres import SchedulingFake
from test_m9_appointment_reminder_postgres import execute

pytestmark = pytest.mark.integration
ASK = "Когда можно завтра или послезавтра после обеда?"


async def run_until_timer(h, worker):
    async with asyncio.timeout(26):
        while True:
            worked = await worker.run_once()
            if await worker.run_once(ai_only=True) or worked:
                continue
            jobs = await query(
                h,
                """SELECT id,kind,step,status,error_code,attempt_count,available_at>clock_timestamp() AS future
                FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY created_at""",
                w=tenant.A,
            )
            if all(
                j["status"] in ("SUCCEEDED", "DEAD")
                or (
                    j["kind"] == "SEND_CLIENT_QUESTION_FOLLOWUP"
                    and j["status"] == "READY"
                    and j["future"]
                )
                for j in jobs
            ):
                return jobs
            await asyncio.sleep(0.1)


@pytest.mark.asyncio
async def test_replied_before_due(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg

    async def offline(_transport, _request):
        pytest.fail("Unexpected external request")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", offline)
    # A one-minute initial business policy is allowed by schema 0047.
    await execute(
        h,
        """INSERT INTO platform.client_question_followup_policies(
        workspace_id,business_id,revision,enabled,delay_minutes,useful_minutes,
        policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes,owner_user_account_id)
        VALUES(:w,:b,1,true,1,30,:zone,0,0,0,:u)""",
        w=tenant.A,
        b=tenant.BA,
        zone=m11_a1.ZONE.key,
        u=tenant.UA,
    )
    async with (
        journey(h, auth, monkeypatch, terms("NONE", fixed_price(400_000)), paid=False) as s,
        recovery_operator(h.migrator) as operator,
        browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
    ):
        assert (
            await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        ).status_code == 200
        empty = (False, {"count": 0, "items": []})
        assert await ops_incidents(ops) == empty
        request = await photo_request(h, s)
        quote = await sent_quote(h, s, request, price=400_000, minutes=65)
        [consent] = [t for t in s.wire.sent[-1]["text"].splitlines() if t.startswith("Принимаю Q-")]
        assert consent == f"Принимаю {quote['code']}"
        start = await s.start()
        worker, _ = start()
        await asyncio.sleep(1.05)
        await s.send(reply(100003, 503, consent))
        await drain(h, worker)
        await verify_agreement(h, s.owner, request.url + "/quote", quote, consent)

        # The model names the intent and source only. M7 resolves the date and session.
        monkeypatch.setattr(m11_a1, "A1Model", SchedulingFake)
        worker, model = start()
        await s.send(reply(100004, 504, ASK))
        jobs = await run_until_timer(h, worker)
        first = await scheduling_action(h, s.cid, ASK, jobs)
        assert len(model.requests) == 1
        assert first["result"]["outcome"] == "CLARIFICATION"
        assert first["result"]["preference"]["question"] == "DATE"
        assert (
            s.wire.sent[-1]["text"] == first["text"] == PROMPT
            and first["delivery_status"] == "SENT"
        )
        target = await goal(h, first["outbox_id"])
        assert (
            target["due_at"] == target["available_at"] == target["sent_at"] + timedelta(minutes=1)
        )
        assert target["job_status"] == "READY" and not target["message_id"]
        record(
            "C0_question",
            target=target["id"],
            source=first["source_message_id"],
            conversation=s.cid,
            question=target["question_outbox_id"],
            session=target["session_id"],
            request=target["request_id"],
            sent=target["sent_at"],
            due=target["due_at"],
        )
        await asyncio.sleep(1.05)
        worker, model = (await s.start())()
        await s.send(reply(100005, 505, "Завтра"))
        jobs = await run_until_timer(h, worker)
        answer = await scheduling_action(h, s.cid, "Завтра", jobs)
        assert len(model.requests) == 1
        assert answer["selection"]["request_id"] == str(target["request_id"])
        assert answer["selection"]["session_id"] == str(target["session_id"])
        assert answer["result"]["offer"]["options"] and answer["delivery_status"] == "SENT"
        sent = [v["text"] for v in s.wire.sent]
        assert sent[1:] == [PROMPT, answer["text"]]
        before = await ops_incidents(ops)
        now = await scalar(h, "SELECT clock_timestamp()")
        assert now < target["due_at"] and before == empty
        record(
            "C0_before",
            now=now,
            ops=before,
            job=target["id"],
            options=answer["text"],
            outbox=answer["outbox_id"],
            reply=answer["source_message_id"],
        )

        await asyncio.sleep((target["due_at"] - now).total_seconds() + 0.1)
        await drain(h, worker)
        after = await goal(h, first["outbox_id"])
        assert after["id"] == target["id"] and after["skip_reason"] == "REPLIED"
        assert after["outbox_id"] is after["message_id"] is after["dispatch_started_at"] is None
        assert [v["text"] for v in s.wire.sent] == sent and FOLLOWUP not in sent
        [job] = await query(
            h,
            """SELECT status,error_code,attempt_count,lease_until,completed_at
                  FROM platform.messaging_jobs WHERE id=:j""",
            j=target["id"],
        )
        ops_after = await ops_incidents(ops)
        record(
            "C0_after",
            job=target["id"],
            state=dict(job),
            ops=ops_after,
            reason=after["skip_reason"],
            followups=0,
            outbox=after["outbox_id"],
        )
        assert ops_after == empty, "H1: REPLIED without a send should not raise an Ops incident"
        assert job["status"] == "SUCCEEDED" and job["error_code"] is None
        assert job["attempt_count"] == 1 and job["lease_until"] is None and job["completed_at"]
        assert after["due_at"] == target["due_at"]
        assert after["available_at"] == target["available_at"]
