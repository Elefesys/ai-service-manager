"""Recheck a delivered question at send admission and across a schema upgrade."""

import asyncio

import pytest
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.messaging.worker import Worker
from generic_pg_schema import assert_current_schema, assert_schema
from m9_client_question_followup_fixtures import (
    FOLLOWUP,
    PROMPT,
    QUESTION,
    enable,
    goal,
    question_chat,
    reach,
)
from sqlalchemy.ext.asyncio import create_async_engine
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, incoming, scalar
from test_m9_appointment_reminder_postgres import approval_pg as approval_pg
from test_m9_appointment_reminder_postgres import assessment_pg as assessment_pg
from test_m9_appointment_reminder_postgres import auth as auth
from test_m9_appointment_reminder_postgres import db as db
from test_m9_appointment_reminder_postgres import drain, execute
from test_m9_appointment_reminder_postgres import intake_pg as intake_pg
from test_m9_appointment_reminder_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m9_appointment_reminder_postgres import pricing_pg as pricing_pg
from test_m9_appointment_reminder_postgres import scheduling_pg as scheduling_pg
from test_m9_appointment_reminder_postgres import search_pg as search_pg
from test_m9_appointment_reminder_postgres import seeded as seeded
from test_m9_appointment_reminder_postgres import service_request_pg as service_request_pg

pytestmark = pytest.mark.integration


async def job(h, target):
    [row] = await query(
        h,
        """SELECT id,status,error_code,attempt_count,available_at,completed_at,outbox_id,
                  lease_until,claim_token,worker_id,last_attempt_id,
                  telegram_probe_claim,telegram_probe_generation,telegram_probe_version
           FROM platform.messaging_jobs WHERE (workspace_id,id)=(:ws,:id)""",
        ws=target["workspace_id"],
        id=target["id"],
    )
    return dict(row)


async def assert_replied(h, target, scheduled):
    after = await goal(h, target["question_outbox_id"])
    assert dict(after) == dict(target) | {
        "job_status": "SUCCEEDED",
        "skip_reason": "REPLIED",
        "available_at": scheduled["available_at"],
    }
    assert after["message_id"] is after["outbox_id"] is after["dispatch_started_at"] is None
    result = await job(h, target)
    assert result["completed_at"] is not None
    assert result == scheduled | {
        "status": "SUCCEEDED",
        "attempt_count": 1,
        "completed_at": result["completed_at"],
    }
    return result


async def restart_and_drain(h, wire):
    engine = create_async_engine(h.runtime.engine.url, hide_parameters=True)
    try:
        worker = Worker(MessagingDatabase(engine), wire)
        recovered = await worker.database.recover_expired()
        await drain(worker)
        return recovered
    finally:
        await engine.dispose()


@pytest.mark.parametrize("when", ["processed", "waiting_inbox", "lost_claim"])
async def test_reply_at_final_admission_keeps_one_goal(scheduling_pg, auth, when):
    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    await enable(h)
    _, _, question = await chat.say(QUESTION)
    target = await goal(h, question["outbox_id"])
    assert chat.wire.texts == [PROMPT] and target["delivery"] is None
    reached, release = asyncio.Event(), asyncio.Event()

    async def barrier(stage):
        if stage == "client_question_before_permit":
            reached.set()
            await release.wait()

    worker = Worker(MessagingDatabase(h.runtime.engine, barrier=barrier), chat.wire)
    async with reach(h, target), asyncio.timeout(16):
        scheduled = await job(h, target)
        claim = await claim_job(h, target["id"])

        async def execute_claim():
            if when == "lost_claim":
                with pytest.raises(MessagingError) as error:
                    await worker.execute(claim)
                assert error.value.code == Code.STALE_CLAIM
            else:
                await worker.execute(claim)

        async with asyncio.TaskGroup() as work:
            work.create_task(execute_claim())
            try:
                await reached.wait()
                incoming, receipt = await chat.enqueue("Завтра")
                if when == "waiting_inbox":
                    assert (
                        await scalar(
                            h,
                            "SELECT status FROM platform.inbox_events WHERE id=:id",
                            id=receipt.inbox_id,
                        )
                        == "PENDING"
                    )
                    assert chat.wire.texts == [PROMPT]
                else:
                    _, _, answer = await chat.respond(incoming, receipt)
                if when == "lost_claim":
                    assert (
                        await execute(
                            h,
                            """UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second'
                           WHERE id=:id AND status='RUNNING'""",
                            id=target["id"],
                        )
                        == 1
                    )
            finally:
                release.set()

        if when == "waiting_inbox":
            pending = await job(h, target)
            assert pending["available_at"] > scheduled["available_at"]
            assert pending == scheduled | {"available_at": pending["available_at"]}
            assert (await goal(h, question["outbox_id"]))["skip_reason"] is None
            assert chat.wire.texts == [PROMPT]
            _, _, answer = await chat.respond(incoming, receipt)
        elif when == "lost_claim":
            stale = await job(h, target)
            assert stale["status"] == "RUNNING" and stale["completed_at"] is None
            assert stale["outbox_id"] is None
            assert (await goal(h, question["outbox_id"]))["skip_reason"] is None
            assert await worker.database.recover_expired() == 1
            assert (await job(h, target))["status"] == "READY"

    if when != "processed":
        async with reach(h, target):
            scheduled = await job(h, target)
            await worker.execute(await claim_job(h, target["id"]))
    closed = await assert_replied(h, target, scheduled)

    assert answer["delivery_status"] == "SENT"
    assert answer["selection"]["session_id"] == str(target["session_id"])
    assert answer["selection"]["request_id"] == str(target["request_id"])
    assert answer["result"]["offer"]["options"]
    assert (await chat.repeat_input(incoming)).code == "DUPLICATE"
    assert await restart_and_drain(h, chat.wire) == 0
    assert await job(h, target) == closed
    assert await assert_replied(h, target, scheduled) == closed
    assert chat.wire.texts == [PROMPT, answer["text"]]
    assert chat.wire.calls == chat.wire.effects == 2


@pytest.mark.parametrize("case", ["outbound_only", "foreign_dialog"])
async def test_non_reply_keeps_its_prior_outcome(scheduling_pg, auth, case):
    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    await enable(h)
    _, _, question = await chat.say(QUESTION)
    target = await goal(h, question["outbox_id"])
    if case == "outbound_only":
        # Record an unrelated system delivery. A manual send takes over the
        # conversation and would reject earlier, without checking activity.
        assert (
            await execute(
                h,
                """WITH later AS (
                       INSERT INTO app.messages(workspace_id,conversation_id,connection_id,
                           provider_chat_id,direction,content_type,text,occurred_at)
                       VALUES(:ws,:conversation,:connection,:chat,'OUTBOUND','TEXT',
                           'Системное уведомление',clock_timestamp())
                       RETURNING workspace_id,connection_id,id
                   )
                   INSERT INTO app.outbox_events(workspace_id,connection_id,message_id,kind,
                       status,attempt_id,provider_message_id,dispatch_started_at,completed_at)
                   SELECT workspace_id,connection_id,id,'SEND_APPOINTMENT_REMINDER',
                       'SENT',gen_random_uuid(),'m11-unrelated-send',statement_timestamp(),statement_timestamp()
                   FROM later""",
                ws=target["workspace_id"],
                conversation=target["conversation_id"],
                connection=target["connection_id"],
                chat=target["chat_id"],
            )
            == 1
        )
    else:
        foreign_receipt, processed, other = await incoming(
            h,
            9138,
            **(
                chat.scope
                | {"chat_id": "m11-other-chat", "sender_id": "m11-other-client", "text": "Завтра"}
            ),
        )
        assert other is not None and other != chat.conversation and processed.code == "PROCESSED"
        assert (
            await scalar(
                h,
                "SELECT connection_id FROM platform.inbox_events WHERE id=:id",
                id=foreign_receipt.inbox_id,
            )
            == target["connection_id"]
        )

    async with reach(h, target):
        await chat.worker.execute(await claim_job(h, target["id"]))
    after = await goal(h, question["outbox_id"])
    result = await job(h, target)
    if case == "outbound_only":
        assert (after["skip_reason"], result["status"], result["error_code"]) == (
            "REPLIED",
            "DEAD",
            "NOT_ALLOWED",
        )
        assert after["message_id"] is result["outbox_id"] is None
        assert chat.wire.texts == [PROMPT]
    else:
        assert after["skip_reason"] is None and after["delivery"] == "SENT"
        assert result["status"] == "SUCCEEDED"
        assert chat.wire.texts == [PROMPT, FOLLOWUP]
    assert await restart_and_drain(h, chat.wire) == 0
    assert await job(h, target) == result
    assert chat.wire.calls == chat.wire.effects == len(chat.wire.texts)


async def test_upgrade_0064_preserves_pending_followup_and_historical_dead(scheduling_pg, auth):
    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    await h.runtime.engine.dispose()
    await _migrate("downgrade", "0064")
    try:
        await enable(h)
        _, _, question = await chat.say(QUESTION)
        historical = await goal(h, question["outbox_id"])
        _, _, first_answer = await chat.say("Завтра")
        async with reach(h, historical):
            await chat.worker.execute(await claim_job(h, historical["id"]))
        historical = await goal(h, question["outbox_id"])
        dead = await job(h, historical)
        assert historical["skip_reason"] == "REPLIED" and dead["status"] == "DEAD"
        assert dead["error_code"] == "NOT_ALLOWED"

        _, _, question = await chat.say(QUESTION)
        original = await goal(h, question["outbox_id"])
        _, _, answer = await chat.say("Завтра")
        ready = await job(h, original)
        assert ready["status"] == "READY" and ready["available_at"] == original["due_at"]
        async with h.migrator.connect() as connection:
            await assert_schema(connection, "0064", "stale_ai_generation_schema_profile")
    finally:
        await _migrate("upgrade", "0065")

    await h.runtime.check()
    async with h.migrator.connect() as connection:
        await assert_current_schema(connection)
    assert await goal(h, original["question_outbox_id"]) == original
    assert await job(h, original) == ready
    assert await goal(h, historical["question_outbox_id"]) == historical
    assert await job(h, historical) == dead

    async with reach(h, original):
        scheduled = await job(h, original)
        await chat.worker.execute(await claim_job(h, original["id"]))
    await assert_replied(h, original, scheduled)
    assert chat.wire.texts == [PROMPT, first_answer["text"], PROMPT, answer["text"]]
    assert await job(h, historical) == dead
    assert (
        await scalar(
            h,
            "SELECT count(*) FROM platform.client_question_followups WHERE conversation_id=:id",
            id=chat.conversation,
        )
        == 2
    )
