"""M9.3-R1 over the normal Telegram Business ingress, calendar and delivery."""

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from asm.ai.contracts import AdapterResponse, ServiceIntentGatewayConfig
from asm.messaging.errors import Code, MessagingError
from asm.messaging.http_service import OwnerMessagingService
from asm.telegram.adapter import TelegramRefresher
from generic_pg_schema import retire_fixture_dispatches
from m9_3_reminder_route_fixtures import LIST_REQUEST, new_chat, pick_delivered, report, shop
from test_auth_postgres import cookie
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, control, reconcile, scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_reschedule_postgres import cancel, submit
from test_m8_payment_reconciliation_postgres import movements, notify
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_appointment_reminder_postgres import (
    ZONE,
    drain,
    facts,
    fresh_worker,
    reach_due,
    reminder,
    service_job,
)
from test_m9_appointment_reminder_postgres import approval_pg as approval_pg
from test_m9_appointment_reminder_postgres import assessment_pg as assessment_pg
from test_m9_appointment_reminder_postgres import auth as auth
from test_m9_appointment_reminder_postgres import db as db
from test_m9_appointment_reminder_postgres import intake_pg as intake_pg
from test_m9_appointment_reminder_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m9_appointment_reminder_postgres import pricing_pg as pricing_pg
from test_m9_appointment_reminder_postgres import scheduling_pg as scheduling_pg
from test_m9_appointment_reminder_postgres import search_pg as search_pg
from test_m9_appointment_reminder_postgres import seeded as seeded
from test_m9_appointment_reminder_postgres import service_request_pg as service_request_pg
from test_m9_client_question_followup_postgres import TASKS
from test_tenancy_postgres import BA, BA2, BB, A, B

pytestmark = pytest.mark.integration


async def after_restart(h, scenario, booked):
    assert (await scenario.chat.repeat_input(booked.inbound)).code == "DUPLICATE"
    async with fresh_worker(scenario.wire, scenario.provider) as worker:
        await worker.database.recover_expired()
        await drain(worker)
    return dict(await reminder(h, booked.appointment))


@pytest.mark.parametrize("case", ["none", "paid", "unknown"])
async def test_m9_3_same_chat_delivery(scheduling_pg, auth, payment_webhook, case):
    h = scheduling_pg
    async with new_chat(h, auth, paid=case == "paid") as scenario:
        paid = case == "paid"
        webhook = payment_webhook[0] if paid else None
        booked = await pick_delivered(h, scenario, webhook=webhook)
        wire, goal = scenario.wire, booked.goal
        assert (
            goal["due_at"]
            == goal["available_at"]
            == booked.original["visit_start"] - timedelta(minutes=30)
        )
        assert booked.original["busy_start"].astimezone(ZONE).strftime("%H:%M") == "15:45"
        money = await movements(h)
        payment_calls = shop(scenario.provider)
        assert payment_calls == (
            {"shop_get": 2, "payment_get": 1, "post": 1}
            if paid
            else {"shop_get": 0, "payment_get": 0, "post": 0}
        )
        await set_open_window(h, scenario.work, goal["due_at"])
        original_wire = list(wire.sent)
        wire.lost_ack = case == "unknown"
        async with (
            fresh_worker(wire, scenario.provider) as first,
            fresh_worker(wire, scenario.provider) as second,
        ):
            async with reach_due(h, goal, at=goal["due_at"] - timedelta(seconds=1), ready=False):
                await asyncio.gather(drain(first), drain(second))
                counts = [len(wire.reminders)]
            async with reach_due(h, goal):
                await asyncio.gather(drain(first), drain(second))
                counts.append(len(wire.reminders))
                delivered = dict(await reminder(h, booked.appointment))
                assert await after_restart(h, scenario, booked) == delivered
                counts.append(len(wire.reminders))
        assert counts == [0, 1, 1]
        assert wire.sent[:-1] == original_wire and len(wire.sent) == len(original_wire) + 1
        assert delivered["delivery"] == ("UNKNOWN" if case == "unknown" else "SENT")
        list_wire, confirmation_wire = original_wire[0], original_wire[-1]
        (sent_reminder,) = wire.reminders
        assert all(
            (body["chat_id"], body["business_connection_id"])
            == (list_wire["chat_id"], list_wire["business_connection_id"])
            for body in (*original_wire, sent_reminder)
        )
        wall = booked.original["visit_start"].astimezone(ZONE)
        assert sent_reminder["text"] == delivered["text"]
        assert delivered["text"] == f"Напоминание о визите: {wall:%d.%m.%Y %H:%M} ({ZONE.key})."
        assert (
            f"{wall:%d.%m.%Y}" in confirmation_wire["text"]
            and f"{wall:%H:%M}" in confirmation_wire["text"]
        )
        assert len([b for b in wire.sent if b["text"] == confirmation_wire["text"]]) == 1
        assert booked.confirmation != delivered["outbox_id"]
        current = await facts(h, booked.appointment, paid=paid)
        assert current == booked.original and await movements(h) == money
        assert shop(scenario.provider) == payment_calls
        if webhook is not None:
            assert await notify(webhook, money[0]["provider_id"]) == 200
            assert await movements(h) == money
        connection = await scalar(
            h,
            "SELECT connection_id FROM app.conversations WHERE id=:id",
            id=scenario.chat.conversation,
        )
        report(
            case,
            connection=connection,
            conversation=scenario.chat.conversation,
            recipient=list_wire["chat_id"],
            external_connection=list_wire["business_connection_id"],
            choice=f"Выбираю {booked.code}",
            list_outbox=booked.listing["outbox_id"],
            list_text=list_wire["text"],
            confirmation=booked.confirmation,
            confirmation_text=confirmation_wire["text"],
            reminder=delivered,
            transport_counts=counts,
            confirmation_count=1,
            calendar_before=booked.original,
            calendar_after=current,
            money=money,
            payments=payment_calls,
            new_payment_calls=0,
        )


async def unavailable(h, auth, scenario, booked, cause):
    goal = booked.goal
    wire = scenario.wire
    initial = len(wire.sent)
    await set_open_window(
        h,
        scenario.work,
        await scalar(h, "SELECT clock_timestamp()"),
        age=timedelta(hours=25 if cause == "closed" else 1),
    )
    wire.can_reply = cause != "revoked"
    async with fresh_worker(wire, scenario.provider) as worker:
        await service_job(h, worker, goal["id"])
    after = dict(await reminder(h, booked.appointment))
    assert after["skip_reason"] == "ROUTE_UNAVAILABLE" and after["outbox_id"] is None
    assert await after_restart(h, scenario, booked) == after
    assert len(wire.sent) == initial
    (task,) = (await owner_get(auth, TASKS))["items"]
    assert task["id"] == str(goal["id"]) and task["appointment_id"] == str(booked.appointment)
    assert task["conversation_id"] == str(scenario.chat.conversation)
    assert task["client_id"] == scenario.work.selection.client_id
    assert task["reason"] == "ROUTE_UNAVAILABLE" and task["kind"] == "APPOINTMENT"
    assert task["route_detail"] == (
        "REPLY_WINDOW_EXPIRED" if cause == "closed" else "REPLY_RIGHTS_MISSING"
    )
    service = OwnerMessagingService(auth.service, "TEST", TelegramRefresher(scenario.transport))
    with pytest.raises(MessagingError) as rejected:
        await service.send(
            cookie(auth), A, scenario.chat.conversation, "Проверка допуска ответа", "m93-console"
        )
    assert rejected.value.code == Code.NOT_ALLOWED and len(wire.sent) == initial
    assert await facts(h, booked.appointment) == booked.original
    return task


@pytest.mark.parametrize("cause", ["closed", "revoked"])
async def test_m9_3_current_task(scheduling_pg, auth, cause):
    h = scheduling_pg
    async with new_chat(h, auth) as scenario:
        booked = await pick_delivered(h, scenario)
        async with reach_due(h, booked.goal, freeze_telegram=False):
            task = await unavailable(h, auth, scenario, booked, cause)
            assert (await owner_get(auth, TASKS))["items"] == [task]
            assert (await owner_get(auth, TASKS.replace(str(BA), str(BA2))))["items"] == []
            denied = await auth.client.get(TASKS.replace(str(A), str(B)).replace(str(BA), str(BB)))
            assert denied.status_code == 403
        async with reach_due(h, booked.goal, at=booked.goal["expires_at"], ready=False):
            assert (await owner_get(auth, TASKS))["items"] == []
        report(cause, task=task, worker_sends=0, console_sends=0, calendar=booked.original)


async def legacy_projection(h, auth, scenario, booked):
    goal, wire = booked.goal, scenario.wire
    async with reach_due(h, goal):
        async with fresh_worker(wire, scenario.provider) as worker:
            await service_job(h, worker, goal["id"])
        old = dict(await reminder(h, booked.appointment))
        assert old["skip_reason"] == "ROUTE_UNAVAILABLE" and old["outbox_id"] is None
        assert (await owner_get(auth, TASKS))["items"] == []
    await _migrate("upgrade", "0050")
    async with reach_due(h, goal, ready=False):
        (task,) = (await owner_get(auth, TASKS))["items"]
        assert task["route_detail"] == "UNAVAILABLE" and task["id"] == str(goal["id"])
        assert task["appointment_id"] == str(booked.appointment)
        assert task["conversation_id"] == str(scenario.chat.conversation)
        assert await after_restart(h, scenario, booked) == old and wire.sent == []
        assert (await owner_get(auth, TASKS))["items"] == [task]
    assert await facts(h, booked.appointment) == booked.original
    return task


async def test_m9_3_upgrade_legacy_route(scheduling_pg, auth):
    h = scheduling_pg
    async with new_chat(h, auth, controlled=True) as scenario:
        await retire_fixture_dispatches(h, A, conversation_ids=(scenario.chat.conversation,))
        await _migrate("downgrade", "0049")
        try:
            booked = await pick_delivered(h, scenario)
            task = await legacy_projection(h, auth, scenario, booked)
        finally:
            await _migrate("upgrade", "0057")
        async with reach_due(h, booked.goal, at=booked.goal["expires_at"], ready=False):
            assert (await owner_get(auth, TASKS))["items"] == []
        async with reach_due(h, booked.goal, ready=False):
            appointment = SimpleNamespace(appointment_id=str(booked.appointment))
            assert (await submit(h, cancel(scenario.work, appointment))).outcome == "CANCELLED"
            assert (await owner_get(auth, TASKS))["items"] == []
        report("populated-upgrade", before=[], after=task, calendar=booked.original, worker_sends=0)


@pytest.mark.parametrize("case", ["0049", "rights-before-pick", "human-resume", "canceled"])
async def test_m9_3_route_boundaries(scheduling_pg, auth, case):
    h = scheduling_pg
    async with new_chat(h, auth) as scenario:
        chat, wire = scenario.chat, scenario.wire
        if case == "0049":
            await retire_fixture_dispatches(h, A, conversation_ids=(chat.conversation,))
            await _migrate("downgrade", "0049")
            try:
                start = len(wire.sent)
                _, claim, listing = await chat.say(LIST_REQUEST)
                assert listing is None and len(wire.sent) == start
                assert (
                    await scalar(
                        h,
                        "SELECT count(*) FROM platform.ai_runs WHERE job_id=:job",
                        job=claim.job_id,
                    )
                    == 0
                )
                report("0049-before", conversation=chat.conversation, lists=0, calendar_commands=0)
            finally:
                await _migrate("upgrade", "0057")
        elif case == "rights-before-pick":
            _, _, listing = await chat.say(LIST_REQUEST)
            from test_m7_scheduling_intents_postgres import offered

            code = offered(listing, ZONE.key)["options"][0]["code"]
            wire.can_reply = False
            _, _, result = await chat.say(f"Выбираю {code}")
            assert result is None and len(wire.sent) == 1
            assert await scalar(h, "SELECT count(*) FROM app.reservation_holds") == 0
            assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0
            assert (
                await scalar(h, "SELECT can_reply FROM platform.telegram_connection_state") is False
            )
            report(case, code=code, new_calendar_facts=0, sends=0)
        else:
            booked = await pick_delivered(h, scenario)
            if case == "human-resume":
                await control(h, chat.conversation, "TAKEOVER")
                await reconcile(h, chat.conversation, value="Клиент подтвердил выбор времени")
                await control(h, chat.conversation, "RESUME")
            else:
                appointment = SimpleNamespace(appointment_id=str(booked.appointment))
                assert (await submit(h, cancel(scenario.work, appointment))).outcome == "CANCELLED"
            original = await facts(h, booked.appointment)
            await set_open_window(h, scenario.work, booked.goal["due_at"])
            async with reach_due(h, booked.goal):
                async with fresh_worker(wire, scenario.provider) as worker:
                    await worker.execute(await claim_job(h, booked.goal["id"]))
                await after_restart(h, scenario, booked)
            assert wire.reminders == [] and await facts(h, booked.appointment) == original
            report(case, sends=0, calendar=original)


@pytest.mark.parametrize("case", ["conversation_v8", "non-calendar"])
async def test_m9_3_telegram_admission_stays_calendar_only(scheduling_pg, auth, case):
    h = scheduling_pg
    async with new_chat(h, auth, policy=False) as scenario:
        chat = scenario.chat
        await chat.start()
        if case == "conversation_v8":
            chat.worker.ai.config = ServiceIntentGatewayConfig.model_validate(
                chat.worker.ai.config.model_dump()
                | {
                    "prompt_revision": "conversation_v8",
                    "schema_revision": "conversation_result_v4",
                }
            )
        else:

            async def answer(request):
                chat.model.requests.append(request)
                return AdapterResponse(
                    kind="OUTPUT",
                    output_json=json.dumps(
                        {
                            "kind": "reply",
                            "text": "Обычный ответ из модели",
                            "reason": None,
                            "intake": {
                                "service_id": None,
                                "category": "FAQ_ONLY",
                                "switch_request": False,
                                "facts": [],
                            },
                        }
                    ),
                )

            chat.model.complete = answer

        _, claim, listing = await chat.say(LIST_REQUEST)
        assert listing is None and not scenario.wire.sent
        assert len(chat.model.requests) == int(case == "non-calendar")
        assert (
            await scalar(
                h,
                "SELECT selected_kind FROM platform.ai_deliveries WHERE job_id=:job",
                job=claim.job_id,
            )
            is None
        )
        report(case, sends=0, model_calls=len(chat.model.requests))
