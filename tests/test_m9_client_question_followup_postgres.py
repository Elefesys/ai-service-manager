"""GJ-H, final admission races and the separate Telegram Business route."""

import asyncio
import json
from contextlib import aclosing
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.messaging.http_service import OwnerMessagingService
from asm.messaging.models import OutcomeKind
from asm.messaging.worker import Worker
from asm.telegram.adapter import TelegramRefresher
from m7_scheduling_fixtures import ZONE
from m8_payment_checkout_fixtures import ProviderWire
from m9_client_question_followup_fixtures import (
    FOLLOWUP,
    PROMPT,
    QUESTION,
    QuestionTelegramWire,
    enable,
    goal,
    prepare_telegram_question,
    question_chat,
    reach,
)
from test_auth_postgres import cookie, headers
from test_m3_1_native_context_postgres import claim_job, reconcile, scalar
from test_m4_reply_rights_postgres import telegram
from test_m4_runtime_postgres import owner
from test_m6_owner_decisions_postgres import owner_get
from test_m6_quote_acceptance_postgres import telegram_inbox
from test_m7_scheduling_intents_postgres import (
    configure_wide,
    offered,
    outgoing_status,
)
from test_m9_appointment_reminder_postgres import (
    approval_pg as approval_pg,
)
from test_m9_appointment_reminder_postgres import (
    assessment_pg as assessment_pg,
)
from test_m9_appointment_reminder_postgres import (
    auth as auth,
)
from test_m9_appointment_reminder_postgres import (
    db as db,
)
from test_m9_appointment_reminder_postgres import (
    drain,
    execute,
    fresh_worker,
    setup_agreement,
)
from test_m9_appointment_reminder_postgres import (
    intake_pg as intake_pg,
)
from test_m9_appointment_reminder_postgres import (
    portfolio_runtime_pg as portfolio_runtime_pg,
)
from test_m9_appointment_reminder_postgres import (
    pricing_pg as pricing_pg,
)
from test_m9_appointment_reminder_postgres import (
    scheduling_pg as scheduling_pg,
)
from test_m9_appointment_reminder_postgres import (
    search_pg as search_pg,
)
from test_m9_appointment_reminder_postgres import (
    seeded as seeded,
)
from test_m9_appointment_reminder_postgres import (
    service_request_pg as service_request_pg,
)
from test_tenancy_postgres import BA, BA2, BB, A, B

pytestmark = pytest.mark.integration
TASKS = f"/api/v1/workspaces/{A}/businesses/{BA}/reminder-tasks"


def proof(case, **values):
    print(
        "M9.2A", json.dumps({"case": case, **values}, ensure_ascii=False, default=str), flush=True
    )


async def business_facts(h):
    return await scalar(
        h,
        """SELECT jsonb_build_object(
          'appointments',coalesce((SELECT jsonb_agg(a ORDER BY id) FROM app.appointments a),'[]'),
          'allocations',coalesce((SELECT jsonb_agg(a ORDER BY id) FROM app.resource_allocations a),'[]'),
          'holds',coalesce((SELECT jsonb_agg(h ORDER BY id) FROM app.reservation_holds h),'[]'),
          'movements',coalesce((SELECT jsonb_agg(m ORDER BY id) FROM app.payment_movements m),'[]'),
          'manual_movements',coalesce((SELECT jsonb_agg(m ORDER BY id) FROM platform.manual_payment_movements m),'[]'))""",
    )


@pytest.mark.parametrize("reply", ["after-followup", "while-claimed", "before-due"])
async def test_m9_date_reply_continuity(scheduling_pg, auth, reply):
    h = scheduling_pg
    token, rose, _, chat = await question_chat(h, auth)
    now = await scalar(h, "SELECT clock_timestamp()")
    zones = map(
        ZoneInfo,
        (
            "Pacific/Honolulu",
            "America/New_York",
            "UTC",
            "Europe/Moscow",
            "Asia/Novosibirsk",
            "Pacific/Auckland",
        ),
    )
    zone = next(zone for zone in zones if 1 <= now.astimezone(zone).hour <= 9)
    await configure_wide(h, auth, token, rose, timezone=zone.key, offer_ttl=30)
    await enable(h, zone=zone.key)
    midnight = datetime.combine(now.astimezone(zone).date(), datetime.min.time(), zone)
    initial_at = midnight - timedelta(minutes=6)
    message, _, question = await chat.say(QUESTION, occurred_at=initial_at)
    original = await goal(h, question["outbox_id"])
    assert question["text"] == PROMPT and (await outgoing_status(h, question))["status"] == "SENT"
    assert original["due_at"] - original["sent_at"] == timedelta(minutes=10)
    reply_at = original["due_at"] + timedelta(seconds=-1 if reply == "before-due" else 1)
    assert original["request_id"] == UUID(rose.selection.request_id)
    assert original["session_id"] == UUID(rose.selection.session_id)
    assert original["source_message_id"] == question["source_message_id"]
    assert original["conversation_id"] == chat.conversation
    before = await business_facts(h)
    assert original["available_at"] == original["due_at"]
    from sqlalchemy import text

    async with h.runtime.engine.begin() as conn:
        before_due = (
            await conn.execute(
                text("SELECT platform.messaging_claim('m9-before-due',:cutoff,:due,:cursor)"),
                {
                    "cutoff": original["due_at"] - timedelta(seconds=1),
                    "due": original["available_at"],
                    "cursor": UUID(int=original["id"].int - 1),
                },
            )
        ).scalar_one()
    assert before_due.get("id") != str(original["id"])
    assert chat.wire.texts == [PROMPT]

    if reply == "after-followup":
        async with reach(h, original):
            await chat.worker.execute(await claim_job(h, original["id"]))
        assert chat.wire.texts == [PROMPT, FOLLOWUP]
        _, _, answer = await chat.say("Завтра", occurred_at=reply_at)
    elif reply == "while-claimed":
        reached, release = asyncio.Event(), asyncio.Event()

        async def barrier(stage):
            if stage == "client_question_before_permit":
                reached.set()
                await release.wait()

        worker = Worker(MessagingDatabase(h.runtime.engine, barrier=barrier), chat.wire)
        async with reach(h, original), asyncio.timeout(12):
            claim = await claim_job(h, original["id"])
            async with asyncio.TaskGroup() as work:
                work.create_task(worker.execute(claim))
                try:
                    await reached.wait()
                    incoming, receipt = await chat.enqueue("Завтра", occurred_at=reply_at)
                    assert (
                        await scalar(
                            h,
                            "SELECT status FROM platform.inbox_events WHERE id=:id",
                            id=receipt.inbox_id,
                        )
                        == "PENDING"
                    )
                    assert chat.wire.texts == [PROMPT]
                finally:
                    release.set()
            assert (await goal(h, question["outbox_id"]))["job_status"] == "READY"
            assert chat.wire.texts == [PROMPT]
        _, _, answer = await chat.respond(incoming, receipt)
        async with reach(h, original):
            await worker.execute(await claim_job(h, original["id"]))
    else:
        _, _, answer = await chat.say("Завтра", occurred_at=reply_at)
        async with reach(h, original):
            await chat.worker.execute(await claim_job(h, original["id"]))

    options = offered(answer, zone.key)
    assert answer["selection"]["request_id"] == rose.selection.request_id
    assert answer["selection"]["session_id"] == rose.selection.session_id
    assert options["date"] == midnight.date().isoformat()
    assert [
        datetime.fromisoformat(option["visit_start"]).astimezone(zone).strftime("%H:%M")
        for option in options["options"]
    ] == [
        "12:00",
        "12:15",
        "12:30",
        "12:45",
    ]
    assert (await chat.calendar(auth, options["date"]))["entries"] == []
    assert (await chat.repeat_input(message)).code == "DUPLICATE"
    await drain(Worker(MessagingDatabase(h.runtime.engine), chat.wire))
    after = await goal(h, question["outbox_id"])
    sent = reply == "after-followup"
    assert (
        after["id"] == original["id"]
        and after["question_outbox_id"] == original["question_outbox_id"]
    )
    assert after["delivery"] == ("SENT" if sent else None)
    assert after["skip_reason"] == (None if sent else "REPLIED")
    assert chat.wire.texts == [PROMPT, *([FOLLOWUP] if sent else []), answer["text"]]
    assert chat.wire.effects == chat.wire.calls == 2 + sent and await business_facts(h) == before
    proof(
        reply,
        date=options["date"],
        time_zone=zone.key,
        sent_at=original["sent_at"].astimezone(zone),
        due_at=original["due_at"].astimezone(zone),
        request=after["request_id"],
        session=after["session_id"],
        question_outbox=question["outbox_id"],
        followup_outbox=after["outbox_id"],
        reply_outbox=answer["outbox_id"],
        question_calls=1,
        followup_calls=int(sent),
        answer_calls=1,
        texts=chat.wire.texts,
        slots=options["options"],
        calendar=before,
        goal=after["id"],
        source_occurred_at=initial_at,
        reply_occurred_at=reply_at,
    )


@pytest.mark.parametrize(
    "case",
    [
        "disabled",
        "original-unknown",
        "changed-question",
        "edited-source",
        "withdrawn",
        "human",
        "resume",
        "at-expiry",
        "late",
    ],
)
async def test_m9_stale_or_disabled_does_not_send(scheduling_pg, auth, case):
    h = scheduling_pg
    _, rose, _, chat = await question_chat(h, auth)
    await enable(h, enabled=case != "disabled")
    _, _, question = await chat.say(QUESTION, send=False)
    assert question["delivery_status"] == "PENDING"
    assert await goal(h, question["outbox_id"]) is None
    if case == "original-unknown":
        chat.wire.outcome = OutcomeKind.UNKNOWN
    await chat.worker.execute(await claim_job(h, question["send_job_id"]))
    target = await goal(h, question["outbox_id"])
    if case in {"disabled", "original-unknown"}:
        assert target is None
        delivery = await outgoing_status(h, question)
        assert delivery["status"] == ("SENT" if case == "disabled" else "UNKNOWN")
        assert chat.wire.texts == [PROMPT]
        proof(case, question=delivery["status"], followup_calls=0)
        return
    assert target is not None
    if case == "changed-question":
        await execute(
            h,
            """UPDATE platform.scheduling_turn_actions
            SET result=jsonb_set(result,'{preference,period}','"EVENING"')
            WHERE run_id=:run""",
            run=target["run_id"],
        )
    elif case == "edited-source":
        from test_m3_1_provenance_postgres import shared_controlled_apply

        async with shared_controlled_apply(h, question["source_message_id"]) as mutate:
            await mutate()
    elif case == "withdrawn":
        await execute(
            h,
            "UPDATE platform.quote_delivery_intents SET hold_reason='REVOKED' WHERE quote_id=:quote",
            quote=UUID(rose.selection.quote_id),
        )
    elif case in {"human", "resume"}:
        await owner(h, chat.conversation, "TAKEOVER")
        if case == "resume":
            await reconcile(h, chat.conversation)
            await owner(h, chat.conversation)
    now = {"at-expiry": target["expires_at"], "late": target["expires_at"] + timedelta(days=3)}.get(
        case
    )
    async with reach(h, target, now=now):
        await chat.worker.execute(await claim_job(h, target["id"]))
    finished = await goal(h, question["outbox_id"])
    expected = {
        "human": "HUMAN",
        "resume": "CONTROL_CHANGED",
        "at-expiry": "EXPIRED",
        "late": "EXPIRED",
    }
    assert finished["skip_reason"] == expected.get(case, "STALE_QUESTION")
    assert finished["outbox_id"] is None and chat.wire.texts == [PROMPT]
    proof(case, goal=target["id"], skip=finished["skip_reason"], followup_calls=0)


@pytest.mark.parametrize("case", ["open", "closed", "lost-response", "crash-before-permit"])
async def test_m9_telegram_question_route(scheduling_pg, auth, case):
    h = scheduling_pg
    wire, provider = QuestionTelegramWire(), ProviderWire()
    work = await setup_agreement(h, auth, enabled=False)
    await enable(h)
    async with aclosing(telegram(wire.request)) as transport:
        initial_worker, delivery, event = await prepare_telegram_question(h, work, transport)
        assert await goal(h, delivery["outbox_id"]) is None
        await initial_worker.execute(await claim_job(h, delivery["send_job_id"]))
        target = await goal(h, delivery["outbox_id"])
        assert target is not None and [body["text"] for body in wire.sent] == [PROMPT]
        assert (
            await scalar(
                h, "SELECT status FROM app.outbox_events WHERE id=:id", id=delivery["outbox_id"]
            )
            == "SENT"
        )
        assert (
            target["workspace_id"],
            target["business_id"],
            str(target["client_id"]),
            str(target["conversation_id"]),
        ) == (A, BA, work.selection.client_id, work.selection.conversation_id)
        connection = await scalar(
            h,
            "SELECT connection_id FROM app.conversations WHERE id=:id",
            id=target["conversation_id"],
        )
        assert target["connection_id"] == connection
        wire.lost_ack = case == "lost-response"
        if case == "closed":
            await execute(
                h,
                """UPDATE app.conversations SET last_client_inbound_at=clock_timestamp()-interval '25 hours'
                WHERE id=:id""",
                id=target["conversation_id"],
            )
        probes_before = wire.probes
        initial_facts = await business_facts(h)

        if case == "crash-before-permit":
            async with reach(h, target):
                claimed = await claim_job(h, target["id"])
                assert claimed.outbox_id is None
            await execute(
                h,
                """UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second'
                WHERE id=:id""",
                id=target["id"],
            )
            async with fresh_worker(wire, provider) as restarted:
                assert await restarted.database.recover_expired() == 1
            assert wire.followups == []

        async with (
            reach(h, target),
            fresh_worker(wire, provider) as first,
            fresh_worker(wire, provider) as second,
        ):
            await asyncio.gather(first.run_once(), second.run_once())
        result = await goal(h, delivery["outbox_id"])
        assert result["id"] == target["id"]
        assert result["delivery"] == {"closed": None, "lost-response": "UNKNOWN"}.get(case, "SENT")
        assert len(wire.followups) == int(case != "closed")
        if wire.followups:
            assert wire.followups[0]["chat_id"] == target["chat_id"]
            assert (
                wire.followups[0]["business_connection_id"]
                == wire.sent[0]["business_connection_id"]
            )
        calls = (wire.probes - probes_before, len(wire.followups))
        assert calls == (1, int(case != "closed"))
        assert (await telegram_inbox(h, event)).code == "DUPLICATE"
        async with fresh_worker(wire, provider) as restarted:
            await drain(restarted)
            assert await restarted.database.recover_expired() == 0
        assert (wire.probes - probes_before, len(wire.followups)) == calls
        tasks = (await owner_get(auth, TASKS))["items"]
        if case == "closed":
            assert result["skip_reason"] == "ROUTE_UNAVAILABLE"
            assert len(tasks) == 1
            assert tasks[0]["route_detail"] == "REPLY_WINDOW_EXPIRED"
            assert tasks[0]["id"] == str(target["id"])
            assert tasks[0]["question_outbox_id"] == str(delivery["outbox_id"])
            assert tasks[0]["conversation_id"] == str(target["conversation_id"])
            assert (await owner_get(auth, TASKS))["items"] == tasks
            assert (await owner_get(auth, TASKS.replace(str(BA), str(BA2))))["items"] == []
            blocked = await auth.client.get(TASKS.replace(str(A), str(B)).replace(str(BA), str(BB)))
            assert blocked.status_code in {403, 404}
            service = OwnerMessagingService(auth.service, "TEST", TelegramRefresher(transport))
            manual_start = (wire.probes, len(wire.sent))
            with pytest.raises(MessagingError) as error:
                await service.send(
                    cookie(auth),
                    A,
                    target["conversation_id"],
                    "Проверка окна",
                    "m92-console-closed",
                )
            assert error.value.code == Code.NOT_ALLOWED
            manual_calls = (wire.probes - manual_start[0], len(wire.sent) - manual_start[1])
            assert manual_calls == (1, 0)
        else:
            assert tasks == []
            manual_calls = None
        assert await business_facts(h) == initial_facts and provider.requests == []
        proof(
            case,
            question=delivery["outbox_id"],
            goal=target["id"],
            conversation=target["conversation_id"],
            connection=connection,
            recipient=target["client_id"],
            business=BA,
            workspace=A,
            delivery=result["delivery"],
            followup_outbox=result["outbox_id"],
            rights_calls=calls[0],
            send_calls=calls[1],
            console=manual_calls,
            owner_tasks=tasks,
            new_payment_calls=len(provider.requests),
        )


@pytest.mark.parametrize("case", ["quiet-defers-once", "quiet-expires", "frequency-limit"])
async def test_m9_followup_policy_is_bounded(scheduling_pg, auth, case):
    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    now = await scalar(h, "SELECT clock_timestamp()")
    due_wall = (now + timedelta(minutes=10)).astimezone(ZoneInfo(ZONE))
    minute = due_wall.hour * 60 + due_wall.minute
    quiet = ((minute - 5) % 1440, (minute + 10) % 1440)
    if case == "frequency-limit":
        await enable(h, interval=60)
    else:
        await enable(h, quiet=quiet, useful=5 if case == "quiet-expires" else 30)
    _, _, question = await chat.say(QUESTION)
    first = await goal(h, question["outbox_id"])
    async with reach(h, first):
        await chat.worker.execute(await claim_job(h, first["id"]))
    result = await goal(h, question["outbox_id"])
    if case == "quiet-defers-once":
        assert chat.wire.texts == [PROMPT]
        assert (
            result["job_status"] == "READY" and result["deferred_until"] == result["available_at"]
        )
        assert first["due_at"] < result["deferred_until"] < first["expires_at"]
        async with reach(h, result, now=result["deferred_until"]):
            await Worker(MessagingDatabase(h.runtime.engine), chat.wire).execute(
                await claim_job(h, first["id"])
            )
        last = await goal(h, question["outbox_id"])
        assert last["id"] == first["id"] and last["delivery"] == "SENT"
        assert last["deferred_until"] == result["deferred_until"]
        assert chat.wire.texts == [PROMPT, FOLLOWUP]
    elif case == "quiet-expires":
        assert result["skip_reason"] == "QUIET_HOURS" and result["deferred_until"] is None
        assert chat.wire.texts == [PROMPT]
    else:
        assert result["delivery"] == "SENT"
        _, _, question2 = await chat.say(QUESTION)
        second = await goal(h, question2["outbox_id"])
        async with reach(h, second):
            await chat.worker.execute(await claim_job(h, second["id"]))
        rejected = await goal(h, question2["outbox_id"])
        assert rejected["skip_reason"] == "FREQUENCY_LIMIT" and rejected["outbox_id"] is None
        assert chat.wire.texts == [PROMPT, FOLLOWUP, PROMPT]
    proof(
        case,
        goal=first["id"],
        deferred=result["deferred_until"],
        expires=first["expires_at"],
        calls=chat.wire.texts.count(FOLLOWUP),
    )


async def test_m9_foreign_client_cannot_replace_answer_or_authorize_send(scheduling_pg, auth):
    from test_m3_1_native_context_postgres import incoming

    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    await enable(h)
    _, _, question = await chat.say(QUESTION)
    target = await goal(h, question["outbox_id"])
    foreign = await incoming(
        h,
        9138,
        process=False,
        **(
            chat.scope
            | {
                "chat_id": "m92-foreign-chat",
                "sender_id": "m92-foreign-client",
                "text": "Завтра",
            }
        ),
    )
    assert (
        await scalar(
            h, "SELECT connection_id FROM platform.inbox_events WHERE id=:id", id=foreign.inbox_id
        )
        == target["connection_id"]
    )
    async with reach(h, target):
        claim = await claim_job(h, target["id"])
        for identity in ({"workspace_id": B}, {"connection_id": UUID(int=9211)}):
            with pytest.raises(MessagingError) as miss:
                await chat.worker.execute(claim.model_copy(update=identity))
            assert miss.value.code == Code.STALE_CLAIM
        assert chat.wire.texts == [PROMPT]
        await chat.worker.execute(claim)
    assert (await goal(h, question["outbox_id"]))["delivery"] == "SENT"
    assert chat.wire.texts == [PROMPT, FOLLOWUP]
    proof(
        "foreign-client",
        goal=target["id"],
        other_inbox=foreign.inbox_id,
        invalid_claim_sends=0,
        original_recipient_sends=1,
    )


async def route_attempt(h, task_id):
    return await scalar(
        h,
        """SELECT jsonb_build_object('job',j.status,'outcome',j.last_outcome,'error',j.last_error_code,
          'outbox',b.id,'status',b.status,'attempt',b.attempt_id,'provider_message',b.provider_message_id)
        FROM platform.messaging_jobs j LEFT JOIN app.outbox_events b
          ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
        WHERE j.id=:id""",
        id=task_id,
    )


async def two_closed_tasks(h, auth, case="closed"):
    from m8_payment_checkout_fixtures import accept_telegram_agreement
    from test_m9_appointment_reminder_postgres import (
        book,
        enable_policy,
        facts,
        owner_review,
        reach_due,
        reminder,
    )

    wire, provider = QuestionTelegramWire(), ProviderWire()
    async with aclosing(telegram(wire.request)) as transport:
        work = await setup_agreement(h, auth, enabled=False)
        await enable_policy(h)
        await enable(h)
        booking, selection, _, _, _ = await book(
            h, work, transport, day=datetime.now(UTC).date() + timedelta(days=4)
        )
        appointment = await reminder(h, UUID(booking.appointment_id))

        session = await auth.client.get("/api/v1/auth/session")
        assert session.status_code == 200
        asked = await accept_telegram_agreement(
            h, auth, headers(auth.client, session.json()["csrf_token"])
        )
        assert work.selection.conversation_id != asked.selection.conversation_id
        worker, delivery, question_event = await prepare_telegram_question(h, asked, transport)
        await worker.execute(await claim_job(h, delivery["send_job_id"]))
        question = await goal(h, delivery["outbox_id"])

        conversations = (work.selection.conversation_id, asked.selection.conversation_id)
        for recipient in conversations:
            await execute(
                h,
                """UPDATE app.conversations SET last_client_inbound_at=clock_timestamp()-make_interval(mins=>:age)
                WHERE id=:id""",
                id=UUID(recipient),
                age=1500 if case == "closed" else 10,
            )
        initial = await facts(h, UUID(booking.appointment_id))
        wire.refuse_reminders = case == "refused"
        wire.can_reply = case != "rights-missing"
        sent = int(case == "refused")
        attempts = {}
        async with fresh_worker(wire, provider) as live:
            before = (wire.probes, len(wire.sent))
            async with reach_due(h, appointment, freeze_telegram=False):
                await live.execute(await claim_job(h, appointment["id"]))
            assert (wire.probes - before[0], len(wire.sent) - before[1]) == (1, sent)
            attempts["appointment"] = await route_attempt(h, appointment["id"])

            before = (wire.probes, len(wire.sent))
            async with reach(h, question):
                await live.execute(await claim_job(h, question["id"]))
            assert (wire.probes - before[0], len(wire.sent) - before[1]) == (1, sent)
            attempts["question"] = await route_attempt(h, question["id"])
        assert wire.accepted_reminders == 0
        for attempt in attempts.values():
            assert attempt["job"] == "DEAD" and attempt["provider_message"] is None
            if sent:
                assert (attempt["status"], attempt["outcome"], attempt["error"]) == (
                    "FAILED",
                    "NOT_SENT_PERMANENT",
                    "NOT_ALLOWED",
                )
                assert attempt["attempt"] and attempt["outbox"]
            else:
                assert attempt["outbox"] is None and attempt["outcome"] is None

        review = await owner_review(h, UUID(booking.appointment_id))
        assert (review["id"], review["reason"]) == (str(appointment["id"]), "ROUTE_UNAVAILABLE")
        tasks = (await owner_get(auth, TASKS))["items"]
        proofs = {
            "appointment": appointment["id"],
            "question": question["id"],
            "attempts": attempts,
        }
        proof(
            f"r1-{case}-before-restart", **proofs, tasks=tasks, rights_calls=2, send_calls=2 * sent
        )

        calls = (wire.probes, len(wire.sent))
        assert (await telegram_inbox(h, selection)).code == "DUPLICATE"
        assert (await telegram_inbox(h, question_event)).code == "DUPLICATE"
        async with fresh_worker(wire, provider) as restarted:
            await drain(restarted)
            assert await restarted.database.recover_expired() == 0
        assert (wire.probes, len(wire.sent)) == calls
        assert await route_attempt(h, appointment["id"]) == attempts["appointment"]
        assert await route_attempt(h, question["id"]) == attempts["question"]
        assert await owner_review(h, UUID(booking.appointment_id)) == review
        assert await facts(h, UUID(booking.appointment_id)) == initial and provider.requests == []
        assert tasks == (await owner_get(auth, TASKS))["items"]
        proof(
            f"r1-{case}-after-restart",
            **proofs,
            tasks=tasks,
            visit=initial,
            rights_calls=2,
            send_calls=2 * sent,
            accepted=0,
            payments=0,
        )
        assert {task["id"] for task in tasks} == {str(question["id"]), str(appointment["id"])}
        assert {task["conversation_id"] for task in tasks} == set(conversations)
        detail = {
            "closed": "REPLY_WINDOW_EXPIRED",
            "rights-missing": "REPLY_RIGHTS_MISSING",
            "refused": "SEND_REFUSED",
        }[case]
        assert {task["route_detail"] for task in tasks} == {detail}
        by_kind = {task["kind"]: task for task in tasks}
        assert by_kind["APPOINTMENT"]["appointment_id"] == booking.appointment_id
        assert by_kind["APPOINTMENT"]["conversation_id"] == conversations[0]
        assert by_kind["DATE_QUESTION"]["question_outbox_id"] == str(delivery["outbox_id"])
        assert by_kind["DATE_QUESTION"]["conversation_id"] == conversations[1]
        assert (await owner_get(auth, TASKS.replace(str(BA), str(BA2))))["items"] == []
        if case == "rights-missing":
            # A later rights observation must not rewrite this attempt's diagnosis.
            await execute(
                h,
                "UPDATE platform.telegram_connection_state SET can_reply=true WHERE workspace_id=:ws",
                ws=A,
            )
            assert tasks == (await owner_get(auth, TASKS))["items"]
        async with reach(h, question, now=question["expires_at"], wake=False):
            assert (await owner_get(auth, TASKS))["items"] == [by_kind["APPOINTMENT"]]
        return tasks


@pytest.mark.parametrize("case", ["closed", "rights-missing", "refused"])
async def test_m9_owner_lists_distinct_closed_question_and_appointment(scheduling_pg, auth, case):
    await two_closed_tasks(scheduling_pg, auth, case)


@pytest.mark.parametrize("outcome", ["sent", "unknown", "refused"])
async def test_m9_upgrades_populated_0046_without_replaying_reminders(scheduling_pg, auth, outcome):
    from generic_pg_schema import assert_current_schema, assert_schema
    from test_m2_1_schema_postgres import _migrate
    from test_m9_appointment_reminder_policy_postgres import complete_reminder
    from test_m9_appointment_reminder_postgres import book, facts, reminder

    h = scheduling_pg
    wire, provider = QuestionTelegramWire(), ProviderWire()
    await _migrate("downgrade", "0046")
    try:
        async with aclosing(telegram(wire.request)) as transport:
            work = await setup_agreement(h, auth, enabled=True)
            booking, _, _, _, _ = await book(h, work, transport)
        appointment = UUID(booking.appointment_id)
        goal_before = await reminder(h, appointment)
        wire.lost_ack = outcome == "unknown"
        wire.refuse_reminders = outcome == "refused"
        saved = await complete_reminder(h, work, goal_before, wire, provider)
        assert saved["delivery"] == ("FAILED" if outcome == "refused" else outcome.upper())
        original_attempt = await route_attempt(h, goal_before["id"])
        before = await facts(h, appointment)
        async with h.migrator.connect() as conn:
            await assert_schema(conn, "0046", "appointment_reminder_policy_schema_profile")
    finally:
        await _migrate("upgrade", "0058")
    async with h.migrator.connect() as conn:
        await assert_current_schema(conn)
    await h.runtime.check()
    calls = (wire.probes, len(wire.sent))
    async with fresh_worker(wire, provider) as restarted:
        await drain(restarted)
        assert await restarted.database.recover_expired() == 0
    assert (wire.probes, len(wire.sent)) == calls and provider.requests == []
    assert await reminder(h, appointment) == saved
    assert await route_attempt(h, goal_before["id"]) == original_attempt
    assert await facts(h, appointment) == before
    assert await scalar(h, "SELECT count(*) FROM platform.client_question_followups") == 0
    tasks = (await owner_get(auth, TASKS))["items"]
    if outcome == "refused":
        assert len(tasks) == 1
        assert (tasks[0]["id"], tasks[0]["reason"], tasks[0]["route_detail"]) == (
            str(saved["id"]),
            "ROUTE_UNAVAILABLE",
            "SEND_REFUSED",
        )
    else:
        assert tasks == []
    proof(
        "upgrade-populated-0046",
        delivery=saved["delivery"],
        goal=saved["id"],
        appointment=appointment,
        outbox=saved["outbox_id"],
        tasks=tasks,
        new_rights_calls=0,
        sends_after_restart=0,
    )


@pytest.mark.parametrize("stale", ["unrelated-turn", "edited-origin"])
async def test_m9_sent_followup_cannot_revive_old_date_question(scheduling_pg, auth, stale):
    from test_m3_1_provenance_postgres import shared_controlled_apply

    h = scheduling_pg
    _, _, _, chat = await question_chat(h, auth)
    await enable(h)
    _, _, original = await chat.say(QUESTION)
    target = await goal(h, original["outbox_id"])
    async with reach(h, target):
        await chat.worker.execute(await claim_job(h, target["id"]))
    delivered = await goal(h, original["outbox_id"])
    assert delivered["delivery"] == "SENT"
    if stale == "unrelated-turn":
        _, _, intervening = await chat.say("Спасибо")
        assert intervening["result"]["preference"]["question"] == "WORK"
    else:
        async with shared_controlled_apply(h, original["source_message_id"]) as mutate:
            await mutate()
    _, _, answer = await chat.say("Завтра")
    assert answer["result"]["preference"]["question"] == "WORK"
    assert answer["selection"] is None
    assert (await goal(h, original["outbox_id"]))["outbox_id"] == delivered["outbox_id"]
    assert chat.wire.texts.count(FOLLOWUP) == 1
    assert not (await business_facts(h))["allocations"]
    proof(stale, followup=delivered["outbox_id"], answer=answer["text"], offered=0)
