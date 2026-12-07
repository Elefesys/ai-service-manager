"""Recover the original visit confirmation after the rights check was interrupted."""

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from asm.messaging.errors import Code, MessagingError
from m8_payment_checkout_fixtures import SimulatedCrash
from m9_3_reminder_route_fixtures import LIST_REQUEST, new_chat, shop
from test_m3_1_native_context_postgres import claim_job, control, scalar
from test_m7_scheduling_reschedule_postgres import cancel, move, reschedule_offer, submit
from test_m8_payment_reconciliation_postgres import movements, notify
from test_m9_3_reminder_route_r2_postgres import (
    Choice,
    clients,
    confirmations,
    list_choice,
    outbox,
    prepare_paid_confirmations,
    reminders,
)
from test_m9_3_reminder_route_r2_postgres import approval_pg as approval_pg
from test_m9_3_reminder_route_r2_postgres import assessment_pg as assessment_pg
from test_m9_3_reminder_route_r2_postgres import auth as auth
from test_m9_3_reminder_route_r2_postgres import db as db
from test_m9_3_reminder_route_r2_postgres import intake_pg as intake_pg
from test_m9_3_reminder_route_r2_postgres import payment_webhook as payment_webhook
from test_m9_3_reminder_route_r2_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m9_3_reminder_route_r2_postgres import pricing_pg as pricing_pg
from test_m9_3_reminder_route_r2_postgres import scheduling_pg as scheduling_pg
from test_m9_3_reminder_route_r2_postgres import search_pg as search_pg
from test_m9_3_reminder_route_r2_postgres import seeded as seeded
from test_m9_3_reminder_route_r2_postgres import service_request_pg as service_request_pg
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_appointment_reminder_postgres import (
    ZONE,
    drain,
    execute,
    facts,
    fresh_worker,
    reach_due,
    reminder,
    service_job,
)

pytestmark = pytest.mark.integration
DOWNTIME = timedelta(minutes=16)
IDENTITY = ("id", "message_id", "job_id", "provider_chat_id", "text")


@dataclass(frozen=True)
class Booking:
    client: Choice
    inbound: dict
    calendar: dict
    confirmation: dict


async def booked(h, client, chosen, paid=None):
    inbound, _, row = chosen
    result = row["result"]
    if paid is None:
        assert result["outcome"] == "CONFIRMED"
        appointment, box = UUID(result["appointment_id"]), row["outbox_id"]
    else:
        assert result["outcome"] == "HELD"
        appointment, box = paid["appointment_id"], paid["outbox_id"]
    calendar = await facts(h, appointment, paid=paid is not None)
    assert str(calendar["hold_id"]) == result["hold_id"]
    assert str(calendar["allocation_id"]) == result["allocation_id"]
    assert calendar["visit_start"] == datetime.fromisoformat(client.option["visit_start"])
    if paid is not None:
        assert calendar["hold_expires_at"] == datetime.fromisoformat(result["expires_at"])
    confirmation = await outbox(h, box)
    assert confirmation["provider_chat_id"] == client.recipient
    assert (confirmation["status"], confirmation["job_status"], confirmation["attempt_id"]) == (
        "PENDING",
        "READY",
        None,
    )
    return Booking(client, inbound, calendar, confirmation)


async def defer_after_other_confirmation(h, scenario, a, b, webhook=None):
    choices = [await client.chat.say(client.command, send=False) for client in (a, b)]
    if webhook is None:
        payments = [None, None]
        reconciler = None
    else:
        payments, reconciler = await prepare_paid_confirmations(h, scenario, choices, webhook)
    first, other = [
        await booked(h, client, chosen, paid)
        for client, chosen, paid in zip((a, b), choices, payments, strict=True)
    ]

    async def confirm_other():
        async with confirmation_worker(scenario) as worker:
            await worker.execute(await claim_job(h, other.confirmation["job_id"]))

    scenario.wire.before_probe = confirm_other
    worker = scenario.worker if webhook is not None else a.chat.worker
    await worker.execute(await claim_job(h, first.confirmation["job_id"]))
    assert confirmations(scenario.wire, b) == [other.confirmation["text"]]
    return first, other, await pending(h, first, 1), reconciler


async def pending(h, booking, claims):
    row = await outbox(h, booking.confirmation["id"])
    assert (row["status"], row["job_status"], row["attempt_id"], row["attempt_count"]) == (
        "PENDING",
        "READY",
        None,
        claims,
    )
    assert all(row[field] == booking.confirmation[field] for field in IDENTITY)
    return row


async def age_queue(h, booking, *, running=False, elapsed=DOWNTIME):
    # Advance only the queue clock in the isolated database (as in M9.1B).
    if running:
        assert (
            await execute(
                h,
                """UPDATE platform.messaging_jobs SET first_started_at=first_started_at-:elapsed,
               lease_until=lease_until-:elapsed WHERE id=:job AND status='RUNNING'""",
                elapsed=elapsed,
                job=booking.confirmation["job_id"],
            )
            == 1
        )
    else:
        assert (
            await execute(
                h,
                """UPDATE platform.messaging_jobs SET first_started_at=first_started_at-:elapsed,
               available_at=available_at-:elapsed WHERE id=:job AND status='READY'""",
                elapsed=elapsed,
                job=booking.confirmation["job_id"],
            )
            == 1
        )


def confirmation_worker(scenario, *, wire=None, barrier=None):
    return fresh_worker(
        wire or scenario.wire,
        scenario.provider,
        barrier=barrier,
        via_factory=True,
    )


async def restart(scenario, *, after_takeover=False):
    # Use the same startup recovery and untargeted claim loop as the worker.
    async with confirmation_worker(scenario) as worker:
        recovered = await worker.database.recover_expired()
        try:
            await drain(worker)
        except MessagingError as error:
            if not after_takeover or error.code != Code.AI_STALE:
                raise
            # Keep draining when takeover supersedes another queued AI turn.
            await drain(worker)
        return recovered


def report(case, **evidence):
    print("M9.3-R3", json.dumps({"case": case, **evidence}, default=str, ensure_ascii=False))


@pytest.mark.parametrize("case", ["none", "paid", "five-rights-reads", "expired-lease"])
async def test_m9_3_r3_restores_original_confirmation(scheduling_pg, auth, payment_webhook, case):
    h = scheduling_pg
    webhook = payment_webhook[0] if case == "paid" else None
    reconciler = None
    async with clients(h, auth, paid=webhook is not None) as (scenario, a, b):
        if case == "five-rights-reads":
            first = await booked(h, a, await a.chat.say(a.command, send=False))

            async def read_b():
                nonlocal b
                b = await list_choice(b.work, b.chat, scenario.wire, "На послезавтра после обеда")

            for claims in range(1, 6):
                scenario.wire.before_probe = read_b
                await a.chat.worker.execute(await claim_job(h, first.confirmation["job_id"]))
                deferred = await pending(h, first, claims)
                assert confirmations(scenario.wire, a) == []
            other = await booked(h, b, await b.chat.say(b.command, send=False))
            await b.chat.worker.execute(await claim_job(h, other.confirmation["job_id"]))
            assert (
                await execute(
                    h,
                    "UPDATE platform.messaging_jobs SET available_at=clock_timestamp() WHERE id=:job AND status='READY'",
                    job=deferred["job_id"],
                )
                == 1
            )
        else:
            first, other, deferred, reconciler = await defer_after_other_confirmation(
                h, scenario, a, b, webhook
            )
            if case == "expired-lease":
                old_claim = await claim_job(h, deferred["job_id"])
                assert await a.chat.worker.database.telegram_probe(old_claim) is not None
            await age_queue(h, first, running=case == "expired-lease")
        assert confirmations(scenario.wire, a) == []
        assert confirmations(scenario.wire, b) == [other.confirmation["text"]]
        original_money = await movements(h)
        original_shop = shop(scenario.provider)
        assert sorted(row["amount_minor"] for row in original_money) == (
            [50_000, 50_000] if webhook else []
        )
        assert (original_shop["post"], original_shop["payment_get"]) == (
            (2, 2) if webhook else (0, 0)
        )

        probes = scenario.wire.probes
        async with (
            confirmation_worker(scenario) as worker,
            confirmation_worker(scenario) as peer,
        ):
            recovered = await worker.database.recover_expired()
            if case == "expired-lease":
                assert recovered >= 1
            await asyncio.gather(service_job(h, worker, deferred["job_id"]), drain(peer))
        final = await outbox(h, deferred["id"])
        assert (final["status"], final["job_status"], final["attempt_count"]) == (
            "SENT",
            "SUCCEEDED",
            1,
        )
        assert final["attempt_id"] is not None and scenario.wire.probes > probes
        assert all(final[field] == deferred[field] for field in IDENTITY)
        assert confirmations(scenario.wire, a) == [final["text"]]
        reads = scenario.wire.probes - probes

        appointment = first.calendar["id"]
        goal = dict(await reminder(h, appointment))
        await set_open_window(h, a.work, goal["due_at"])
        async with reach_due(h, goal, at=goal["due_at"] - timedelta(seconds=1), ready=False):
            await restart(scenario)
            before = len(reminders(scenario.wire, a))
        async with reach_due(h, goal):
            await restart(scenario)
            first_reminder = len(reminders(scenario.wire, a))
        for booking in (first, other):
            assert (await booking.client.chat.repeat_input(booking.inbound)).code == "DUPLICATE"
        if reconciler is not None:
            for payment in scenario.provider.objects.values():
                assert await notify(webhook, payment["id"]) == 200
            assert not await reconciler.reconciliation.run_once()
        async with reach_due(h, goal, ready=False):
            await restart(scenario)
        counts = [before, first_reminder, len(reminders(scenario.wire, a))]
        assert counts == [0, 1, 1]
        wall = first.calendar["visit_start"].astimezone(ZONE)
        assert reminders(scenario.wire, a) == [
            f"Напоминание о визите: {wall:%d.%m.%Y %H:%M} ({ZONE.key})."
        ]
        assert await outbox(h, deferred["id"]) == final
        for booking in (first, other):
            assert confirmations(scenario.wire, booking.client) == [booking.confirmation["text"]]
            assert (
                await facts(h, booking.calendar["id"], paid=webhook is not None) == booking.calendar
            )
        assert await movements(h) == original_money and shop(scenario.provider) == original_shop
        report(
            case,
            before=deferred,
            after=final,
            rights_reads=reads,
            calendar=[first.calendar, other.calendar],
            confirmation_calls=[1, 1],
            reminders=counts,
            money=original_money,
            shop=original_shop,
        )


@pytest.mark.parametrize("paid", [False, True], ids=["none", "paid"])
@pytest.mark.parametrize("change", ["cancelled", "rescheduled", "human", "revoked", "closed"])
async def test_m9_3_r3_rechecks_current_visit_and_rights(
    scheduling_pg, auth, payment_webhook, paid, change
):
    h = scheduling_pg
    async with clients(h, auth, paid=paid) as (scenario, a, b):
        first, other, deferred, _ = await defer_after_other_confirmation(
            h, scenario, a, b, payment_webhook[0] if paid else None
        )
        await age_queue(h, first)
        appointment = SimpleNamespace(appointment_id=str(first.calendar["id"]))
        if change == "cancelled":
            assert (await submit(h, cancel(a.work, appointment))).outcome == "CANCELLED"
        elif change == "rescheduled":
            day = first.calendar["visit_start"].astimezone(ZONE).date() + timedelta(days=2)
            windows = await reschedule_offer(h, a.work, appointment, day)
            assert (
                await submit(h, move(a.work, appointment, windows.options[0]))
            ).outcome == "RESCHEDULED"
        elif change == "human":
            await control(h, a.chat.conversation, "TAKEOVER")
        elif change == "revoked":
            scenario.wire.can_reply = False
        else:
            moment = await scalar(h, "SELECT clock_timestamp()")
            await set_open_window(h, a.work, moment, age=timedelta(hours=24))
        current = await facts(h, first.calendar["id"], paid=paid)
        original_money = await movements(h)
        await restart(scenario, after_takeover=change == "human")
        final = await outbox(h, deferred["id"])
        assert (final["status"], final["job_status"], final["error_code"], final["attempt_id"]) == (
            "FAILED",
            "DEAD",
            "NOT_ALLOWED",
            None,
        )
        assert all(final[field] == deferred[field] for field in IDENTITY)
        assert (await a.chat.repeat_input(first.inbound)).code == "DUPLICATE"
        await restart(scenario, after_takeover=change == "human")
        assert await outbox(h, deferred["id"]) == final
        assert await facts(h, current["id"], paid=paid) == current
        assert await facts(h, other.calendar["id"], paid=paid) == other.calendar
        assert await movements(h) == original_money
        assert confirmations(scenario.wire, a) == []
        assert confirmations(scenario.wire, b) == [other.confirmation["text"]]
        report(change, paid=paid, before=deferred, after=final, confirmation_calls=[0, 1])


@pytest.mark.parametrize("case", ["unknown-none", "unknown-paid", "transport-retry"])
async def test_m9_3_r3_keeps_transport_limits(scheduling_pg, auth, payment_webhook, case):
    h = scheduling_pg
    paid = case == "unknown-paid"
    async with clients(h, auth, paid=paid) as (scenario, a, b):
        first, _, deferred, _ = await defer_after_other_confirmation(
            h, scenario, a, b, payment_webhook[0] if paid else None
        )
        await age_queue(h, first)
        rejected = []
        if case == "transport-retry":

            async def request(request):
                if request.url.path.endswith("/sendMessage"):
                    rejected.append(json.loads(request.content))
                    return httpx.Response(
                        429,
                        json={
                            "ok": False,
                            "error_code": 429,
                            "description": "Test rate limit",
                            "parameters": {"retry_after": 1},
                        },
                    )
                return await scenario.wire.request(request)

            async with confirmation_worker(
                scenario, wire=SimpleNamespace(request=request)
            ) as worker:
                async with asyncio.timeout(12):
                    while not rejected:
                        assert await worker.run_once()
            after_call = await outbox(h, deferred["id"])
            assert after_call["status"] == "PENDING" and after_call["attempt_id"] is not None
            await age_queue(h, first)
            expected = ("FAILED", "RETRY_EXHAUSTED")
        else:
            scenario.wire.lost_ack_texts.add(deferred["text"])

            async def stop_after_call(name):
                if name == "before_finalize":
                    raise SimulatedCrash

            async with confirmation_worker(scenario, barrier=stop_after_call) as worker:
                with pytest.raises(SimulatedCrash):
                    await drain(worker)
            after_call = await outbox(h, deferred["id"])
            assert after_call["status"] == "DISPATCHING" and after_call["attempt_id"] is not None
            await age_queue(h, first, running=True)
            expected = ("UNKNOWN", "UNKNOWN_EXTERNAL_RESULT")
        await restart(scenario)
        final = await outbox(h, deferred["id"])
        assert (final["status"], final["error_code"]) == expected
        assert final["attempt_id"] == after_call["attempt_id"] and final["attempt_count"] == 1
        assert (await a.chat.repeat_input(first.inbound)).code == "DUPLICATE"
        await restart(scenario)
        assert await outbox(h, deferred["id"]) == final
        assert await facts(h, first.calendar["id"], paid=paid) == first.calendar
        a_calls = confirmations(scenario.wire, a)
        if case == "transport-retry":
            assert a_calls == [] and [(c["chat_id"], c["text"]) for c in rejected] == [
                (a.recipient, final["text"])
            ]
        else:
            assert a_calls == [final["text"]]
        assert len(confirmations(scenario.wire, b)) == 1
        report(
            case,
            before=deferred,
            started=after_call,
            after=final,
            confirmation_calls=[len(a_calls) + len(rejected), 1],
        )


async def test_m9_3_r3_unstarted_slot_list_keeps_generic_expiry(scheduling_pg, auth):
    h = scheduling_pg
    async with new_chat(h, auth) as scenario:
        _, _, listing = await scenario.chat.say(LIST_REQUEST, send=False)
        original = await outbox(h, listing["outbox_id"])
        assert original["status"] == "PENDING" and original["attempt_id"] is None
        await claim_job(h, original["job_id"])
        assert (
            await execute(
                h,
                """UPDATE platform.messaging_jobs SET first_started_at=first_started_at-:elapsed,
               lease_until=lease_until-:elapsed WHERE id=:job AND status='RUNNING'""",
                elapsed=DOWNTIME,
                job=original["job_id"],
            )
            == 1
        )
        assert await restart(scenario) >= 1
        final = await outbox(h, original["id"])
        assert (final["status"], final["error_code"], final["attempt_id"]) == (
            "FAILED",
            "RETRY_EXHAUSTED",
            None,
        )
        assert scenario.wire.sent == []
