"""M9.1B booking changes and dispatch policy through the durable worker."""

import asyncio
import json
from contextlib import aclosing
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from asm.messaging.errors import Code, MessagingError
from asm.messaging.http_service import OwnerMessagingService
from asm.telegram.adapter import TelegramRefresher
from generic_pg_schema import assert_current_schema
from m8_payment_checkout_fixtures import ProviderWire, SimulatedCrash
from m9_appointment_reminder_fixtures import OTHER_CONNECTION, accepted_work_for_reminder
from test_auth_postgres import cookie
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m4_reply_rights_postgres import telegram
from test_m6_quote_acceptance_postgres import telegram_inbox
from test_m7_scheduling_holds_postgres import CREATE_BLOCK, command_http, offer, pick
from test_m7_scheduling_reschedule_postgres import (
    cancel,
    move,
    reschedule_offer,
    submit,
    submit_reschedule_result,
)
from test_m7_scheduling_reschedule_postgres import (
    facts as calendar_facts,
)
from test_m8_paid_hold_postgres import assert_booked, job_and_outbox, start_checkout
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    movements,
    notify,
    worker_for,
)
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m9_appointment_reminder_postgres import (
    PREFIX,
    ZONE,
    TelegramWire,
    book,
    configure_calendar,
    drain,
    enable_policy,
    execute,
    facts,
    fresh_worker,
    new_agreement,
    owner_review,
    reach_due,
    reminder,
    service_job,
    setup_agreement,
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
from test_tenancy_postgres import BA2, A

pytestmark = pytest.mark.integration


def proof(case, **fields):
    print(
        "M9.1B", json.dumps({"case": case, **fields}, ensure_ascii=False, default=str), flush=True
    )


def at_moscow(windows, time):
    return next(
        option
        for option in windows.options
        if option.visit_start.astimezone(ZONE).strftime("%H:%M") == time
    )


async def book_time(h, work, day, time, key):
    option = at_moscow(await offer(h, work, day, key), time)
    booked = await pick(h, work, UUID(option.option_id), key + "-pick")
    assert booked.outcome == "CONFIRMED"
    return booked


async def set_open_window(h, work, instant, *, age=timedelta(hours=1)):
    assert (
        await execute(
            h,
            "UPDATE app.conversations SET last_client_inbound_at=:ts WHERE id=:conversation",
            ts=instant - age,
            conversation=UUID(work.selection.conversation_id),
        )
        == 1
    )


async def reminder_policy_state(h, goal):
    return await scalar(
        h,
        """SELECT jsonb_build_object('deferred_until',deferred_until,'dispatch_started_at',dispatch_started_at)
        FROM platform.appointment_reminders WHERE id=:id""",
        id=goal["id"],
    )


async def complete_reminder(h, work, goal, wire, provider, *, at=None):
    instant = at or goal["due_at"]
    await set_open_window(h, work, instant)
    async with reach_due(h, goal, at=instant), fresh_worker(wire, provider) as worker:
        await service_job(h, worker, goal["id"])
    return await reminder(h, goal["appointment_id"])


@pytest.mark.parametrize("case", ["refused", "rescheduled", "cancelled", "rescheduled-after-send"])
async def test_m9_appointment_bookings_change_during_worker_execution(scheduling_pg, auth, case):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    async with aclosing(telegram(wire.request)) as transport:
        token, work = await new_agreement(h, auth)
        await configure_calendar(auth, token, work, start_minute=585, step=30)
        await enable_policy(h)
        booked, inbound, confirmation, chat, _ = await book(h, work, transport, time="10:00")
        original_id = UUID(booked.appointment_id)
        original = await facts(h, original_id)
        current_day = booked.visit_start.astimezone(ZONE).date()
        assert original["busy_start"].astimezone(ZONE).strftime("%H:%M") == "09:45"
        old = await reminder(h, original_id)
        proposed = at_moscow(await reschedule_offer(h, work, booked, current_day), "12:00")
        confirm_calls, confirm_probes = len(wire.sent), wire.probes
        assert confirm_calls == 1 and not wire.reminders
        replacement = None

        async def change_booking():
            nonlocal replacement
            if case == "cancelled":
                cancel_visit = cancel(work, booked, key="m9-cancel")
                result = await submit(h, cancel_visit)
                assert result.outcome == "CANCELLED" and result == await submit(h, cancel_visit)
                return
            change = move(work, booked, proposed, key="m9-move")
            result = await submit(h, change)
            assert result.outcome == "RESCHEDULED" and result == await submit(h, change)
            replacement = result.booking
            assert replacement.previous_appointment_id == booked.appointment_id
            assert replacement.visit_start.astimezone(ZONE).strftime("%H:%M") == "12:00"
            assert replacement.allocation_id != booked.allocation_id

        async def after_send(name):
            if name == "before_finalize":
                assert len(wire.reminders) == 1
                await change_booking()

        if case == "refused":
            block = await command_http(
                auth,
                token,
                CREATE_BLOCK,
                "m9-block",
                {
                    "start": f"{current_day}T12:05:00+03:00",
                    "end": f"{current_day}T12:10:00+03:00",
                },
            )
            assert block.status_code == 200
            block_id = block.json()["block_id"]
            refusal = await submit_reschedule_result(h, work, booked, proposed, "m9-refuse")
            assert refusal == {
                "outcome": "CALENDAR_CONFLICT",
                "affected": [{"kind": "BLOCK", "id": block_id}],
            }
            freed = await command_http(
                auth, token, f"{CREATE_BLOCK}/{block_id}/release", "m9-release", {}
            )
            assert freed.status_code == 200
            assert await submit_reschedule_result(h, work, booked, proposed, "m9-refuse") == refusal
            assert await reminder(h, original_id) == old and await facts(h, original_id) == original
        elif case != "rescheduled-after-send":
            # The worker is already executing the job and has requested rights.
            wire.before_probe = change_booking

        await set_open_window(h, work, old["due_at"])
        barrier = after_send if case == "rescheduled-after-send" else None
        async with reach_due(h, old), fresh_worker(wire, provider, barrier=barrier) as worker:
            await service_job(h, worker, old["id"])
        old_result = await reminder(h, original_id)
        assert old_result["id"] == old["id"]
        assert old_result["skip_reason"] == (
            "CANCELLED" if case in {"rescheduled", "cancelled"} else None
        )
        expected_old = int(case in {"refused", "rescheduled-after-send"})
        assert old_result["delivery"] == ("SENT" if expected_old else None)
        assert len(wire.reminders) == expected_old
        assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
        calendar_before_reminder = await calendar_facts(h, work)
        new_result = None
        if replacement is not None:
            new_goal = await reminder(h, UUID(replacement.appointment_id))
            assert new_goal["id"] != old["id"]
            new_result = await complete_reminder(h, work, new_goal, wire, provider)
            assert new_result["id"] == new_goal["id"] and new_result["delivery"] == "SENT"
        async with fresh_worker(wire, provider) as restarted:
            assert await restarted.database.recover_expired() == 0
            await drain(restarted)
        assert await calendar_facts(h, work) == calendar_before_reminder
        assert await reminder(h, original_id) == old_result
        after = await facts(h, original_id)
        removed = case != "refused"
        assert after["status"] == ("CANCELLED" if removed else "CONFIRMED")
        assert (after["released_at"] is not None) == removed
        assert after | {"status": original["status"], "released_at": None} == original
        expected_times = ["10:00"] * expected_old + ["12:00"] * (replacement is not None)
        expected_messages = [
            f"{PREFIX}{current_day:%d.%m.%Y} {time} ({ZONE.key})." for time in expected_times
        ]
        assert [msg["text"] for msg in wire.reminders] == expected_messages
        assert all(msg["chat_id"] == chat for msg in wire.reminders)
        assert (
            await scalar(h, "SELECT status FROM app.outbox_events WHERE id=:id", id=confirmation)
            == "SENT"
        )
        assert provider.requests == []
        assert confirm_calls == len(wire.sent) - len(wire.reminders)
        proof(
            case,
            zone=ZONE.key,
            date=current_day,
            recipient=chat,
            old_appointment=original_id,
            new_appointment=replacement and replacement.appointment_id,
            previous_appointment=replacement and replacement.previous_appointment_id,
            old_allocation=original["allocation_id"],
            new_allocation=replacement and replacement.allocation_id,
            initial_hold=original["hold_id"],
            initial_hold_deadline=original["hold_expires_at"],
            busy_start_10=original["busy_start"].astimezone(ZONE),
            busy_start_12=proposed.busy_start.astimezone(ZONE) if replacement is not None else None,
            old_goal=old["id"],
            new_goal=new_result and new_result["id"],
            old_result=old_result["delivery"] or old_result["skip_reason"],
            confirmation_calls=confirm_calls,
            rights_calls=wire.probes - confirm_probes,
            send_10=expected_times.count("10:00"),
            send_12=expected_times.count("12:00"),
            messages=expected_messages,
            after_restart=len(wire.reminders),
            payment_calls=len(provider.requests),
        )


async def test_m9_crash_before_permit_can_recover_after_queue_retry_budget(scheduling_pg, auth):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    async with aclosing(telegram(wire.request)) as transport:
        work = await setup_agreement(h, auth, enabled=True)
        booked, _, _, _, _ = await book(h, work, transport)
    goal = await reminder(h, UUID(booked.appointment_id))
    instant = goal["due_at"] + timedelta(minutes=5)
    await set_open_window(h, work, instant)
    probes = wire.probes

    async def lost_worker():
        raise SimulatedCrash

    async with reach_due(h, goal, at=instant), fresh_worker(wire, provider) as worker:
        wire.before_probe = lost_worker
        with pytest.raises(SimulatedCrash):
            await service_job(h, worker, goal["id"])
        stranded = await reminder(h, goal["appointment_id"])
        assert stranded["job_status"] == "RUNNING" and stranded["outbox_id"] is None
        assert wire.reminders == []
        await execute(
            h,
            """UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '16 minutes',
              first_started_at=clock_timestamp()-interval '17 minutes' WHERE id=:id""",
            id=goal["id"],
        )
        async with (
            fresh_worker(wire, provider) as replacement,
            fresh_worker(wire, provider) as other,
        ):
            recovered = await asyncio.gather(
                replacement.database.recover_expired(), other.database.recover_expired()
            )
            assert sum(recovered) == 1
            await asyncio.gather(drain(replacement), drain(other))
    result = await reminder(h, goal["appointment_id"])
    assert result["id"] == goal["id"] and result["delivery"] == "SENT"
    assert len(wire.reminders) == 1 and wire.probes - probes == 2
    proof(
        "crash-before-permit",
        goal=goal["id"],
        outbox=result["outbox_id"],
        recovered=sum(recovered),
        rights_calls=2,
        send_calls=1,
    )


@pytest.mark.parametrize("restart_time", ["09:02", "09:17", "11:59"])
async def test_m9_ready_after_stale_observation_survives_worker_stop(
    scheduling_pg, auth, restart_time
):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    token, work = await new_agreement(h, auth)
    await configure_calendar(auth, token, work, start_minute=585, step=30)
    await enable_policy(h, interval=1, lead=180, late=179)
    day = datetime.now(ZONE).date() + timedelta(days=1)
    earlier = await book_time(h, work, day, "10:00", "m9-rights-earlier")
    second_work = await accepted_work_for_reminder(h, work, h.intake_scope["chat"])
    assert second_work.selection.conversation_id == work.selection.conversation_id
    later = await book_time(h, second_work, day, "12:00", "m9-rights-later")
    first = await reminder(h, UUID(earlier.appointment_id))
    second = await reminder(h, UUID(later.appointment_id))
    before = [await facts(h, goal["appointment_id"]) for goal in (first, second)]
    instant = second["due_at"]
    assert instant.astimezone(ZONE).strftime("%H:%M") == "09:00"
    assert second["expires_at"].astimezone(ZONE).strftime("%H:%M") == "11:59"
    await set_open_window(h, work, instant)

    queue_clock = await scalar(h, "SELECT clock_timestamp()")
    async with (
        reach_due(h, second, at=instant, extra=(first,)),
        fresh_worker(wire, provider) as waiting,
        fresh_worker(wire, provider) as sender,
    ):

        async def send_earlier_during_probe():
            await sender.execute(await claim_job(h, first["id"]))

        wire.before_probe = send_earlier_during_probe
        await waiting.execute(await claim_job(h, second["id"]))

    assert wire.probes == 2 and len(wire.reminders) == 1
    first_sent = await reminder(h, first["appointment_id"])
    ready = await reminder(h, second["appointment_id"])
    assert first_sent["delivery"] == "SENT"
    assert ready["job_status"] == "READY" and ready["id"] == second["id"]
    assert ready["outbox_id"] is None and ready["expires_at"] == second["expires_at"]
    assert (await reminder_policy_state(h, ready))["dispatch_started_at"] is None
    ready_by = await scalar(h, "SELECT clock_timestamp()+interval '1 second'")
    assert queue_clock < ready["available_at"] <= ready_by

    hour, minute = map(int, restart_time.split(":"))
    restart_at = instant.astimezone(ZONE).replace(hour=hour, minute=minute)
    # Age only the queue timestamps. Domain time and the Telegram window advance together.
    assert (
        await execute(
            h,
            """UPDATE platform.messaging_jobs SET first_started_at=first_started_at-:elapsed,
              available_at=available_at-:elapsed WHERE id=:id AND status='READY'""",
            elapsed=restart_at - instant,
            id=ready["id"],
        )
        == 1
    )
    async with reach_due(h, second, at=restart_at, ready=False):
        async with fresh_worker(wire, provider) as replacement:
            await drain(replacement)
        after = await reminder(h, second["appointment_id"])
        after_sends = len(wire.reminders)
        async with fresh_worker(wire, provider) as restarted:
            await drain(restarted)
        review = await owner_review(h, second["appointment_id"])

    eligible = restart_at < second["expires_at"]
    messages = [message["text"] for message in wire.reminders]
    expected_count = 2 if eligible else 1
    expected_messages = [
        f"{PREFIX}{booking['visit_start'].astimezone(ZONE):%d.%m.%Y %H:%M} ({ZONE.key})."
        for booking in before[:expected_count]
    ]
    proof(
        "stale-rights-ready-restart",
        date=day,
        zone=ZONE.key,
        restart_at=restart_at,
        expires_at=second["expires_at"].astimezone(ZONE),
        goal_before=ready["id"],
        goal_after=after["id"],
        attempts_when_ready=ready["attempt_count"],
        first_outbox=first_sent["outbox_id"],
        second_outbox=after["outbox_id"],
        second_job_status=after["job_status"],
        second_delivery=after["delivery"],
        second_skip=after["skip_reason"],
        second_error=await scalar(
            h, "SELECT error_code FROM platform.messaging_jobs WHERE id=:id", id=after["id"]
        ),
        messages=messages,
        rights_calls=wire.probes,
        sends_after_next_restart=len(wire.reminders) - after_sends,
        owner_task=review,
    )
    assert after["id"] == second["id"] and after["expires_at"] == second["expires_at"]
    assert messages == expected_messages and len(messages) == after_sends
    assert after["delivery"] == ("SENT" if eligible else None)
    assert after["skip_reason"] == (None if eligible else "EXPIRED")
    assert (
        await scalar(
            h, "SELECT count(*) FROM app.outbox_events WHERE kind='SEND_APPOINTMENT_REMINDER'"
        )
        == expected_count
    )
    assert await reminder(h, second["appointment_id"]) == after
    assert await reminder(h, first["appointment_id"]) == first_sent
    assert wire.probes == (3 if eligible else 2) and review is None
    assert before == [await facts(h, goal["appointment_id"]) for goal in (first, second)]
    assert provider.requests == []


@pytest.mark.parametrize(
    "case", ["defer", "route-closed", "quiet-expires", "at-expiry", "long-overdue"]
)
async def test_m9_quiet_hours_and_useful_deadline(scheduling_pg, auth, case):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    zone = ZoneInfo("Pacific/Honolulu")
    late = 10 if case == "quiet-expires" else 25
    async with aclosing(telegram(wire.request)) as transport:
        work = await setup_agreement(h, auth, enabled=False)
        await enable_policy(h, zone=zone, quiet=(22 * 60, 2 * 60 + 40), late=late)
        booked, _, _, _, _ = await book(h, work, transport)
        goal = await reminder(h, UUID(booked.appointment_id))
        before = await facts(h, goal["appointment_id"])
        assert goal["due_at"].astimezone(zone).strftime("%H:%M") == "02:30"
        at = {
            "at-expiry": goal["expires_at"],
            "long-overdue": goal["expires_at"] + timedelta(days=3),
        }.get(case, goal["due_at"])
        await set_open_window(h, work, at, age=timedelta(hours=23, minutes=55))
        start_probes = wire.probes
        async with reach_due(h, goal, at=at), fresh_worker(wire, provider) as worker:
            await worker.execute(await claim_job(h, goal["id"]))
        first = await reminder(h, goal["appointment_id"])
        assert len(wire.reminders) == 0 and wire.probes == start_probes
        policy = await reminder_policy_state(h, goal)
        console_calls = None
        review = None
        if case in {"defer", "route-closed"}:
            end = goal["due_at"] + timedelta(minutes=10)
            assert first["job_status"] == "READY" and first["available_at"] == end
            assert datetime.fromisoformat(policy["deferred_until"]) == end
            assert await h.kernel.claim_job("quiet-until-local-end") is None
            if case == "defer":
                await set_open_window(h, work, end)
            async with reach_due(h, first, at=end), fresh_worker(wire, provider) as restarted:
                await service_job(h, restarted, goal["id"])
                review = await owner_review(h, goal["appointment_id"])
                if case == "route-closed":
                    service = OwnerMessagingService(
                        auth.service, "TEST", TelegramRefresher(transport)
                    )
                    console_start = (wire.probes, len(wire.sent))
                    with pytest.raises(MessagingError) as error:
                        await service.send(
                            cookie(auth),
                            A,
                            UUID(work.selection.conversation_id),
                            "Проверка окна",
                            "m9-quiet-console",
                        )
                    assert error.value.code == Code.NOT_ALLOWED
                    console_calls = (
                        wire.probes - console_start[0],
                        len(wire.sent) - console_start[1],
                    )
                    assert console_calls == (1, 0)
                    assert (
                        review["id"] == str(goal["id"]) and review["reason"] == "ROUTE_UNAVAILABLE"
                    )
                    assert await owner_review(h, goal["appointment_id"]) == review
                else:
                    assert review is None
        final = await reminder(h, goal["appointment_id"])
        assert final["delivery"] == ("SENT" if case == "defer" else None)
        assert (
            final["skip_reason"]
            == {
                "defer": None,
                "route-closed": "ROUTE_UNAVAILABLE",
                "quiet-expires": "QUIET_HOURS",
                "at-expiry": "EXPIRED",
                "long-overdue": "EXPIRED",
            }[case]
        )
        assert final["id"] == goal["id"]
        assert await facts(h, goal["appointment_id"]) == before
        expected_sends = int(case == "defer")
        assert len(wire.reminders) == expected_sends
        assert wire.probes - start_probes - (console_calls or (0, 0))[0] == int(
            case in {"defer", "route-closed"}
        )
        async with fresh_worker(wire, provider) as restarted:
            await drain(restarted)
            assert len(wire.reminders) == expected_sends
        proof(
            case,
            goal=goal["id"],
            zone=zone.key,
            quiet=["22:00", "02:40"],
            due=goal["due_at"].astimezone(zone),
            expires=goal["expires_at"].astimezone(zone),
            after_quiet=first["available_at"].astimezone(zone)
            if policy["deferred_until"]
            else None,
            tested_at=at,
            quiet_rights_calls=0,
            quiet_sends=0,
            send_calls=expected_sends,
            rights_calls=wire.probes - start_probes - (console_calls or (0, 0))[0],
            console_calls=console_calls,
            owner_task=review,
            skip=final["skip_reason"],
        )


async def test_m9_repeated_dst_hour_sends_once(scheduling_pg, auth):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    zone = ZoneInfo("Europe/Berlin")
    today = datetime.now(ZONE).date()
    # Sunday with the next autumn transition, within the test calendar horizon.
    year = today.year
    day = datetime(year, 10, 31).date()
    day -= timedelta(days=(day.weekday() + 1) % 7)
    if day <= today:
        day = datetime(year + 1, 10, 31).date()
        day -= timedelta(days=(day.weekday() + 1) % 7)
    async with aclosing(telegram(wire.request)) as transport:
        work = await setup_agreement(h, auth, enabled=False, horizon=365)
        await enable_policy(h, zone=zone, quiet=(23 * 60, 2 * 60 + 30), lead=760, late=150)
        booked, _, _, _, _ = await book(h, work, transport, day=day)
    goal = await reminder(h, UUID(booked.appointment_id))
    early = goal["due_at"].astimezone(zone)
    assert (early.strftime("%H:%M"), early.fold) == ("02:20", 0)
    probes = wire.probes
    async with reach_due(h, goal), fresh_worker(wire, provider) as worker:
        await worker.execute(await claim_job(h, goal["id"]))
    deferred = await reminder(h, goal["appointment_id"])
    resume = deferred["available_at"]
    assert resume.astimezone(zone).strftime("%H:%M") == "02:30"
    assert resume.astimezone(zone).fold == 0 and wire.probes == probes
    sent = await complete_reminder(h, work, deferred, wire, provider, at=resume)
    second_occurrence = resume + timedelta(hours=1)
    assert second_occurrence.astimezone(zone).fold == 1
    async with (
        reach_due(h, sent, at=second_occurrence, ready=False),
        fresh_worker(wire, provider) as worker,
    ):
        await drain(worker)
        assert await worker.database.recover_expired() == 0
    assert sent["delivery"] == "SENT" and await reminder(h, goal["appointment_id"]) == sent
    assert len(wire.reminders) == 1 and wire.probes - probes == 1
    proof(
        "dst-fold",
        goal=goal["id"],
        first=resume.astimezone(zone),
        second=second_occurrence.astimezone(zone),
        rights_calls=1,
        send_calls=1,
    )


@pytest.mark.parametrize("case", ["ready", "sent", "unknown"])
async def test_m9_upgrade_0045_preserves_durable_goals(scheduling_pg, auth, case):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    await _migrate("downgrade", "0045")
    try:
        async with aclosing(telegram(wire.request)) as transport:
            work = await setup_agreement(h, auth, enabled=False)
            await enable_policy(h, legacy=True)
            booked, _, confirmation, _, _ = await book(h, work, transport)
        appt = UUID(booked.appointment_id)
        goal = await reminder(h, appt)
        before = await facts(h, appt)
        wire.lost_ack = case == "unknown"
        if case != "ready":
            goal = await complete_reminder(h, work, goal, wire, provider)
            assert goal["delivery"] == case.upper()
    finally:
        await _migrate("upgrade", "0046")
        await _migrate("upgrade", "0048")
    async with h.migrator.connect() as conn:
        await assert_current_schema(conn)
    assert await reminder(h, appt) == goal
    send_calls = len(wire.reminders)
    assert send_calls == int(case != "ready")
    if case == "ready":
        goal_after = await complete_reminder(h, work, goal, wire, provider)
        assert goal_after["id"] == goal["id"] and goal_after["skip_reason"] == "POLICY_CHANGED"
        assert goal_after["outbox_id"] is None
    else:
        assert (await reminder_policy_state(h, goal))["dispatch_started_at"] is not None
    async with fresh_worker(wire, provider) as worker:
        await drain(worker)
        assert await worker.database.recover_expired() == 0
    assert await facts(h, appt) == before and len(wire.reminders) == send_calls
    assert (
        await scalar(h, "SELECT status FROM app.outbox_events WHERE id=:id", id=confirmation)
        == "SENT"
    )
    proof(
        "0045-to-0046",
        previous=case,
        goal=goal["id"],
        outbox=goal["outbox_id"],
        delivery=goal["delivery"],
        disabled_without_extended_policy=case == "ready",
        after_restart=len(wire.reminders),
        additional_calls=0,
    )


async def test_m9_paid_appointment_reads_original_payment_hold_and_history(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    provider, wire = ReconciliationWire(), TelegramWire()
    webhook, _ = payment_webhook
    await enable_policy(h)
    async with aclosing(telegram(wire.request)) as transport:
        _, work, hold, day, worker, adapter = await start_checkout(
            h, auth, provider, telegram_client=transport
        )
        async with aclosing(adapter):
            payment = provider.paid()
            assert await notify(webhook, payment["id"]) == 200
            assert await (await worker_for(h, adapter)).reconciliation.run_once()
            apply_job = await scalar(
                h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'"
            )
            await worker.execute(await claim_job(h, apply_job))
            booked = await assert_booked(auth, work, hold, day)
            (pending,) = await job_and_outbox(h)
            await worker.execute(await claim_job(h, pending["job_id"]))
            original_history = await job_and_outbox(h)
            assert original_history[0]["status"] == "SENT"
            appt = UUID(booked["appointment_id"])
            before = await facts(h, appt, paid=True)
            before_movements, provider_calls = (
                await movements(h),
                provider.counters(worker.adapter) | {"verified_gets": len(provider.verified_gets)},
            )
            assert len(before_movements) == 1 and before_movements[0]["amount_minor"] == 50_000
            goal = await reminder(h, appt)
            sent = await complete_reminder(h, work, goal, wire, provider)
            assert sent["delivery"] == "SENT"
            assert [request["text"] for request in wire.reminders] == [
                f"{PREFIX}{day:%d.%m.%Y} 16:00 ({booked['timezone']})."
            ]
            async with fresh_worker(wire, provider) as restarted:
                await drain(restarted)
            assert await facts(h, appt, paid=True) == before
            assert (
                await movements(h) == before_movements
                and await job_and_outbox(h) == original_history
            )
            assert (
                provider.counters(worker.adapter) | {"verified_gets": len(provider.verified_gets)}
            ) == provider_calls
            assert len(wire.reminders) == 1
            proof(
                "paid",
                visit=booked["visit_start"],
                appointment=appt,
                allocation=before["allocation_id"],
                hold=before["hold_id"],
                hold_deadline=before["hold_expires_at"],
                confirmation=pending["outbox_id"],
                reminder=sent["outbox_id"],
                movement_minor=50_000,
                send_calls=1,
                new_provider_calls=0,
            )


@pytest.mark.parametrize("case", ["concurrent", "cancel-before-permit", "interval-boundary"])
async def test_m9_frequency_policy_counts_only_admitted_reminders(scheduling_pg, auth, case):
    h = scheduling_pg
    provider, wire = ProviderWire(), TelegramWire()
    wire.connections.add(OTHER_CONNECTION)
    token, work = await new_agreement(h, auth)
    await configure_calendar(auth, token, work, start_minute=585, step=30)
    chat = h.intake_scope["chat"]
    day = datetime.now(ZONE).date() + timedelta(days=1)
    await enable_policy(h, quiet=(22 * 60, 6 * 60), lead=180, late=179)
    a = await book_time(h, work, day, "10:00", "m9-a")
    same_client = await accepted_work_for_reminder(h, work, chat)
    b = await book_time(h, same_client, day, "12:00", "m9-b")
    first = await reminder(h, UUID(a.appointment_id))
    second = await reminder(h, UUID(b.appointment_id))
    probes = wire.probes
    instant = second["due_at"]
    right_to_send = None
    other = None

    if case == "interval-boundary":
        early = await complete_reminder(
            h, work, first, wire, provider, at=instant - timedelta(hours=1)
        )
        assert early["delivery"] == "SENT"
        later = await complete_reminder(h, same_client, second, wire, provider, at=instant)
        assert later["delivery"] == "SENT"
    elif case == "cancel-before-permit":
        assert (await submit(h, cancel(work, a))).outcome == "CANCELLED"
        rejected = await complete_reminder(h, work, first, wire, provider, at=instant)
        assert rejected["skip_reason"] == "CANCELLED"
        assert (await reminder_policy_state(h, first))["dispatch_started_at"] is None
        assert wire.probes == probes and not wire.reminders
        later = await complete_reminder(h, same_client, second, wire, provider, at=instant)
        assert later["delivery"] == "SENT"
    else:
        # Same client, a separate authorized legal route and real M7 booking.
        # B's evening quiet time begins before A's morning and ends 10 minutes later.
        b_zone = ZoneInfo("Pacific/Honolulu")
        other_work = await accepted_work_for_reminder(h, work, chat, business=BA2)
        assert other_work.selection.client_id == work.selection.client_id
        await configure_calendar(auth, token, other_work, start_minute=585, step=30)
        wall = instant.astimezone(b_zone)
        start = wall.hour * 60 + wall.minute
        await enable_policy(
            h,
            business=BA2,
            zone=b_zone,
            quiet=((start - 60) % 1440, (start + 10) % 1440),
            interval=90,
            lead=180,
            late=179,
        )
        booked = await book_time(h, other_work, day, "12:00", "m9-other")
        other = await reminder(h, UUID(booked.appointment_id))
        assert other["due_at"] == instant

        async def hold_first_probe():
            async with asyncio.timeout(5):
                while wire.probes < probes + 2:
                    await asyncio.sleep(0.01)

        wire.before_probe = hold_first_probe
        await set_open_window(h, work, instant)
        await set_open_window(h, other_work, instant)
        async with (
            reach_due(h, first, at=instant, extra=(second,)),
            fresh_worker(wire, provider) as worker,
            fresh_worker(wire, provider) as contender,
        ):
            claims = [await claim_job(h, goal["id"]) for goal in (first, second)]
            await asyncio.gather(worker.execute(claims[0]), contender.execute(claims[1]))
            await service_job(h, worker, first["id"])
            await service_job(h, contender, second["id"])
        before_quiet_probe = wire.probes
        async with reach_due(h, other, at=instant), fresh_worker(wire, provider) as worker:
            await worker.execute(await claim_job(h, other["id"]))
        assert wire.probes == before_quiet_probe
        results = [await reminder(h, goal["appointment_id"]) for goal in (first, second)]
        assert {result["delivery"] for result in results} == {"SENT", None}
        assert {result["skip_reason"] for result in results} == {"FREQUENCY_LIMIT", None}
        assert len(wire.reminders) == 1
        pending = await reminder(h, other["appointment_id"])
        assert (
            pending["available_at"] == instant + timedelta(minutes=10)
            and pending["job_status"] == "READY"
        )
        assert (await reminder_policy_state(h, pending))["dispatch_started_at"] is None
        other = await complete_reminder(
            h, other_work, pending, wire, provider, at=pending["available_at"]
        )
        assert other["delivery"] == "SENT" and len(wire.reminders) == 2
        assert [msg["business_connection_id"] for msg in wire.reminders] == [
            EXTERNAL,
            OTHER_CONNECTION,
        ]
        assert all(msg["chat_id"] == chat for msg in wire.reminders)
        right_to_send = {
            "business_a": 1,
            "business_b": 1,
            "business_b_during_quiet": 0,
            "zone_a": ZONE.key,
            "zone_b": b_zone.key,
            "quiet_b_ends": pending["available_at"].astimezone(b_zone),
        }

    before_restart = len(wire.reminders)
    async with fresh_worker(wire, provider) as restarted:
        await drain(restarted)
    assert len(wire.reminders) == before_restart == (1 if case == "cancel-before-permit" else 2)
    assert provider.requests == []
    states = [await reminder(h, goal["appointment_id"]) for goal in (first, second)]
    proof(
        case,
        goals=[first["id"], second["id"]],
        results=[r["delivery"] or r["skip_reason"] for r in states],
        send_calls=before_restart,
        rights_calls=wire.probes - probes,
        same_client=work.selection.client_id,
        independent_business=right_to_send,
        other_goal=other and other["id"],
    )
