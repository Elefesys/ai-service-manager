"""Reproduce the two shared Telegram Business rights races at the real worker boundaries."""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from asm.messaging.errors import Code, MessagingError
from m7_scheduling_fixtures import Work
from m8_payment_checkout_fixtures import accept_telegram_agreement, run_checkout
from m9_3_reminder_route_fixtures import LIST_REQUEST, new_chat, shop
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import claim_job, control, scalar
from test_m7_scheduling_intents_postgres import SchedulingChat, offered, scope_for
from test_m7_scheduling_reschedule_postgres import cancel, submit
from test_m8_payment_checkout_postgres import attempts
from test_m8_payment_reconciliation_postgres import movements, notify, worker_for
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

pytestmark = pytest.mark.integration


@dataclass(frozen=True)
class Choice:
    work: Work
    chat: SchedulingChat
    offer: dict
    option: dict

    @property
    def command(self):
        return f"Выбираю {self.option['code']}"

    @property
    def recipient(self):
        return self.chat.scope["chat_id"]


async def list_choice(work, chat, wire, request):
    _, _, listing = await chat.say(request)
    offer = offered(listing, ZONE.key)
    option = offer["options"][0]
    assert wire.sent[-1]["text"] == listing["text"]
    assert wire.sent[-1]["chat_id"] == chat.scope["chat_id"]
    assert option["code"] in wire.sent[-1]["text"]
    return Choice(work, chat, offer, option)


@asynccontextmanager
async def clients(h, auth, *, paid=False):
    async with new_chat(h, auth, paid=paid) as scenario:
        work_b = await accept_telegram_agreement(h, auth, scenario.token)
        conversation_b = UUID(work_b.selection.conversation_id)
        chat_b = SchedulingChat(
            h, conversation_b, await scope_for(h, conversation_b), telegram=scenario.transport
        )
        a = await list_choice(scenario.work, scenario.chat, scenario.wire, LIST_REQUEST)
        b = await list_choice(work_b, chat_b, scenario.wire, "На послезавтра после обеда")
        assert a.recipient != b.recipient
        assert a.chat.scope["external_connection_id"] == b.chat.scope["external_connection_id"]
        assert a.option["visit_start"] != b.option["visit_start"]
        yield scenario, a, b


def overlap_with(wire, b, before_refresh=None):
    overlap = SimpleNamespace(selection=None, probes=0)

    async def choose_b():
        before = wire.probes
        overlap.selection = await b.chat.say(b.command)
        overlap.probes = wire.probes - before
        wire.before_probe = before_refresh

    wire.before_probe = choose_b
    return overlap


def confirmations(wire, client):
    return [
        item["text"]
        for item in wire.sent
        if item["chat_id"] == client.recipient
        and (
            "Визит подтверждён." in item["text"]
            or item["text"].startswith("Запись подтверждена на ")
        )
    ]


def reminders(wire, client):
    return [item["text"] for item in wire.reminders if item["chat_id"] == client.recipient]


async def outbox(h, identifier):
    (row,) = await query(
        h,
        """SELECT b.id,b.message_id,b.attempt_id,b.status,b.error_code,j.id AS job_id,j.attempt_count,
           j.status AS job_status,m.provider_chat_id,m.text
           FROM app.outbox_events b JOIN platform.messaging_jobs j
             ON (j.workspace_id,j.outbox_id)=(b.workspace_id,b.id)
           JOIN app.messages m ON (m.workspace_id,m.id)=(b.workspace_id,b.message_id)
           WHERE b.id=:box""",
        box=identifier,
    )
    return dict(row)


async def recovered_send(h, scenario, chosen, b, before_refresh=None):
    """Interleave while A is reading rights, then restart before the retry."""
    identifier = chosen["outbox_id"]
    original = await outbox(h, identifier)
    overlap = overlap_with(scenario.wire, b, before_refresh)
    start = scenario.wire.probes
    await scenario.chat.worker.execute(await claim_job(h, original["job_id"]))
    deferred = await outbox(h, identifier)
    assert scenario.wire.probes - start - overlap.probes == 1
    assert (deferred["status"], deferred["job_status"], deferred["attempt_id"]) == (
        "PENDING",
        "READY",
        None,
    )
    assert not any(
        (sent["chat_id"], sent["text"]) == (original["provider_chat_id"], original["text"])
        for sent in scenario.wire.sent
    )
    for field in ("id", "message_id", "job_id", "text", "provider_chat_id"):
        assert deferred[field] == original[field]
    start = scenario.wire.probes
    async with fresh_worker(scenario.wire, scenario.provider, via_factory=True) as restarted:
        await restarted.execute(await claim_job(h, original["job_id"]))
    assert scenario.wire.probes - start == 1
    final = await outbox(h, identifier)
    for field in ("id", "message_id", "job_id", "text", "provider_chat_id"):
        assert final[field] == original[field]
    # A reply-rights refresh charges no transport attempt. If admission was
    # denied, the job still records the two claims and has no transport attempt.
    assert final["attempt_count"] == (1 if final["attempt_id"] else 2)
    return overlap.selection, deferred, final


async def prepare_paid_confirmations(h, scenario, choices, webhook):
    by_hold = {str(row["hold_id"]): row for row in await attempts(h)}
    assert set(by_hold) == {row["result"]["hold_id"] for _, _, row in choices}
    for _, _, chosen in choices:
        original = chosen["result"]
        attempt = by_hold[original["hold_id"]]
        assert original["outcome"] == "HELD" and chosen["outbox_id"] is None
        assert str(attempt["allocation_id"]) == original["allocation_id"]
        assert attempt["expires_at"] == datetime.fromisoformat(original["expires_at"])
        assert attempt["amount_minor"] == 50_000
        await run_checkout(h, scenario.worker, attempt)
    assert [row["delivery"] for row in await attempts(h)] == ["SENT", "SENT"]
    reconciler = await worker_for(h, scenario.adapter)
    assert len(scenario.provider.objects) == 2
    for payment in scenario.provider.objects.values():
        payment.update(status="succeeded", paid=True, captured_at=datetime.now(UTC).isoformat())
        assert await notify(webhook, payment["id"]) == 200
        assert await reconciler.reconciliation.run_once()
    apply = await query(h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'")
    assert len(apply) == 2
    for job in apply:
        await scenario.worker.execute(await claim_job(h, job["id"]))
    paid = await query(
        h,
        """SELECT r.hold_id,r.appointment_id,r.outbox_id,r.credited_minor,
           j.id AS send_job_id,m.provider_id,m.amount_minor,m.currency,m.credited
           FROM platform.paid_hold_results r
           JOIN app.payment_movements m
             ON (m.workspace_id,m.business_id,m.attempt_id)=(r.workspace_id,r.business_id,r.attempt_id)
           JOIN platform.messaging_jobs j ON (j.workspace_id,j.outbox_id)=(r.workspace_id,r.outbox_id)""",
    )
    assert len(paid) == 2
    for row in paid:
        assert (row["credited_minor"], row["amount_minor"], row["currency"], row["credited"]) == (
            50_000,
            50_000,
            "RUB",
            True,
        )
    by_hold = {str(p["hold_id"]): p for p in paid}
    return [by_hold[row["result"]["hold_id"]] for _, _, row in choices], reconciler


async def pay_both(h, scenario, choices, webhook):
    bookings, reconciler = await prepare_paid_confirmations(h, scenario, choices, webhook)
    for row in bookings:
        await scenario.worker.execute(await claim_job(h, row["send_job_id"]))
        assert await notify(webhook, row["provider_id"]) == 200
    assert not await reconciler.reconciliation.run_once()
    return bookings


def report(case, **evidence):
    print(
        "M9.3-R2",
        json.dumps({"case": case, **evidence}, ensure_ascii=False, default=str),
        flush=True,
    )


@pytest.mark.parametrize("phase", ["choice", "send", "paid-choice", "unknown"])
async def test_m9_3_r2_concurrent_selection_and_delivery(
    scheduling_pg, auth, payment_webhook, phase
):
    h = scheduling_pg
    paid = phase == "paid-choice"
    async with clients(h, auth, paid=paid) as (scenario, a, b):
        deferred = None
        if phase in ("send", "unknown"):
            chosen_a = await a.chat.say(a.command, send=False)
            assert chosen_a[2]["delivery_status"] == "PENDING"
            appointment = UUID(chosen_a[2]["result"]["appointment_id"])
            original_appointment = await facts(h, appointment)
            if phase == "unknown":
                scenario.wire.lost_ack_texts.add(chosen_a[2]["text"])
            chosen_b, deferred, final = await recovered_send(h, scenario, chosen_a[2], b)
            assert final["status"] == ("UNKNOWN" if phase == "unknown" else "SENT")
            assert await facts(h, appointment) == original_appointment
        else:
            overlap = overlap_with(scenario.wire, b)
            start = scenario.wire.probes
            chosen_a = await a.chat.say(a.command, send=False)
            chosen_b = overlap.selection
            assert scenario.wire.probes - start - overlap.probes == 2
            if not paid:
                await a.chat.worker.execute(await claim_job(h, chosen_a[2]["send_job_id"]))
        choices = [chosen_a, chosen_b]
        if paid:
            bookings = await pay_both(h, scenario, choices, payment_webhook[0])
        else:
            assert all(row["result"]["outcome"] == "CONFIRMED" for _, _, row in choices)
            bookings = [
                {
                    "appointment_id": UUID(row["result"]["appointment_id"]),
                    "outbox_id": row["outbox_id"],
                }
                for _, _, row in choices
            ]
        assert len({booking["appointment_id"] for booking in bookings}) == 2
        original_money = await movements(h)
        original_shop = shop(scenario.provider)
        assert len(original_money) == (2 if paid else 0)
        assert (original_shop["post"], original_shop["payment_get"]) == ((2, 2) if paid else (0, 0))
        proof = []
        for client, (event, claim, chosen), booking in zip((a, b), choices, bookings, strict=True):
            appointment = booking["appointment_id"]
            original = await facts(h, appointment, paid=paid)
            result = chosen["result"]
            assert original["visit_start"] == datetime.fromisoformat(client.option["visit_start"])
            assert str(original["hold_id"]) == result["hold_id"]
            assert str(original["allocation_id"]) == result["allocation_id"]
            if paid:
                assert original["hold_expires_at"] == datetime.fromisoformat(result["expires_at"])
            confirmation = await outbox(h, booking["outbox_id"])
            assert confirmation["provider_chat_id"] == client.recipient
            assert confirmation["status"] == (
                "UNKNOWN" if phase == "unknown" and client is a else "SENT"
            )
            assert confirmations(scenario.wire, client) == [confirmation["text"]]
            goal = dict(await reminder(h, appointment))
            await set_open_window(h, client.work, goal["due_at"])
            async with fresh_worker(scenario.wire, scenario.provider) as worker:
                async with reach_due(
                    h, goal, at=goal["due_at"] - timedelta(seconds=1), ready=False
                ):
                    await drain(worker)
                    before = len(reminders(scenario.wire, client))
                async with reach_due(h, goal):
                    await service_job(h, worker, goal["id"])
                    first = len(reminders(scenario.wire, client))
                    delivered = dict(await reminder(h, appointment))
            assert (await client.chat.repeat_input(event)).code == "DUPLICATE"
            async with reach_due(h, goal, ready=False):
                async with fresh_worker(
                    scenario.wire, scenario.provider, via_factory=True
                ) as restarted:
                    await restarted.database.recover_expired()
                    await drain(restarted)
                    async with asyncio.timeout(12):
                        while await restarted.run_once(ai_only=True):
                            pass
            counts = [before, first, len(reminders(scenario.wire, client))]
            assert delivered["delivery"] == "SENT" and counts == [0, 1, 1]
            assert await facts(h, appointment, paid=paid) == original
            assert (
                dict(await reminder(h, appointment)) == delivered and delivered["id"] == goal["id"]
            )
            assert await outbox(h, booking["outbox_id"]) == confirmation
            assert confirmation["job_status"] == (
                "DEAD" if confirmation["status"] == "UNKNOWN" else "SUCCEEDED"
            )
            assert confirmations(scenario.wire, client) == [confirmation["text"]]
            wall = original["visit_start"].astimezone(ZONE)
            assert reminders(scenario.wire, client) == [
                f"Напоминание о визите: {wall:%d.%m.%Y %H:%M} ({ZONE.key})."
            ]
            sends = sum(item["chat_id"] == client.recipient for item in scenario.wire.sent)
            assert sends == (4 if paid else 3)
            proof.append(
                {
                    "chat": client.recipient,
                    "choice": client.command,
                    "choice_job": claim.job_id,
                    "model_calls": len(client.chat.model.requests),
                    "calendar": original,
                    "confirmation": confirmation,
                    "confirmation_sends": 1,
                    "reminder": delivered,
                    "reminder_sends": counts,
                    "send_message": sends,
                }
            )
        assert all(client["model_calls"] == 2 for client in proof)
        assert await movements(h) == original_money
        assert shop(scenario.provider) == original_shop
        report(
            phase,
            clients=proof,
            deferred=deferred,
            money=[dict(row) for row in original_money],
            shop=original_shop,
            probes=scenario.wire.probes,
        )


@pytest.mark.parametrize(
    ("phase", "change"),
    [
        ("choice", "revoked"),
        ("choice", "closed"),
        ("choice", "expired"),
        ("send", "revoked"),
        ("send", "closed"),
        ("send", "cancelled"),
        ("send", "human"),
    ],
)
async def test_m9_3_r2_checks_current_authority_on_retry(scheduling_pg, auth, phase, change):
    h = scheduling_pg
    async with clients(h, auth) as (scenario, a, b):

        async def change_authority():
            if change == "revoked":
                scenario.wire.can_reply = False
            elif change == "closed":
                moment = await scalar(h, "SELECT clock_timestamp()")
                await set_open_window(h, a.work, moment, age=timedelta(hours=25))
            elif change == "expired":
                async with h.migrator.begin() as db:
                    await db.execute(
                        text(
                            "ALTER TABLE app.availability_offers DISABLE TRIGGER scheduling_fact_immutable"
                        )
                    )
                    await db.execute(
                        text(
                            "UPDATE app.availability_offers SET expires_at=issued_at+interval '1 millisecond' WHERE id=:id"
                        ),
                        {"id": UUID(a.offer["offer_id"])},
                    )
                    await db.execute(
                        text(
                            "ALTER TABLE app.availability_offers ENABLE TRIGGER scheduling_fact_immutable"
                        )
                    )
            elif change == "cancelled":
                target = SimpleNamespace(appointment_id=chosen["result"]["appointment_id"])
                assert (await submit(h, cancel(a.work, target))).outcome == "CANCELLED"
            else:
                await control(h, a.chat.conversation, "TAKEOVER")

        if phase == "choice":
            overlap = overlap_with(scenario.wire, b, change_authority)
            start = scenario.wire.probes
            event, _, chosen = await a.chat.say(a.command, send=False)
            assert scenario.wire.probes - start - overlap.probes == 2
            if change == "expired":
                assert chosen["result"]["offer"]["offer_id"] != a.offer["offer_id"]
                await a.chat.worker.execute(await claim_job(h, chosen["send_job_id"]))
            else:
                assert chosen is None
            assert (
                await scalar(
                    h,
                    "SELECT count(*) FROM app.reservation_holds WHERE session_id=:id",
                    id=UUID(a.work.selection.session_id),
                )
                == 0
            )
            assert (
                await scalar(
                    h,
                    "SELECT count(*) FROM app.appointments WHERE session_id=:id",
                    id=UUID(a.work.selection.session_id),
                )
                == 0
            )
            final = None
        else:
            event, _, chosen = await a.chat.say(a.command, send=False)
            appointment = UUID(chosen["result"]["appointment_id"])
            before = await facts(h, appointment)
            _, _, final = await recovered_send(h, scenario, chosen, b, change_authority)
            assert (final["status"], final["attempt_id"], final["error_code"]) == (
                "FAILED",
                None,
                "NOT_ALLOWED",
            )
            after = await facts(h, appointment)
            if change == "cancelled":
                assert after["status"] == "CANCELLED"
                for key in ("id", "hold_id", "hold_expires_at", "allocation_id", "visit_start"):
                    assert after[key] == before[key]
            else:
                assert after == before
        assert (await a.chat.repeat_input(event)).code == "DUPLICATE"
        async with fresh_worker(scenario.wire, scenario.provider, via_factory=True) as restarted:
            await restarted.database.recover_expired()
            try:
                await drain(restarted)
            except MessagingError as error:
                if change != "human" or error.code != Code.AI_STALE:
                    raise
                # The worker loop continues after rejecting a superseded turn.
                await drain(restarted)
            async with asyncio.timeout(12):
                while await restarted.run_once(ai_only=True):
                    pass
        if final is not None:
            assert await outbox(h, final["id"]) == final
        assert confirmations(scenario.wire, a) == []
        assert len(confirmations(scenario.wire, b)) == 1
        sends = [
            sum(item["chat_id"] == client.recipient for item in scenario.wire.sent)
            for client in (a, b)
        ]
        assert sends == [2 if change == "expired" else 1, 2]
        report(
            f"{phase}-{change}",
            blocked_chat=a.recipient,
            other_chat=b.recipient,
            confirmation_sends=[0, 1],
            send_message=sends,
            outbox=final,
            probes=scenario.wire.probes,
        )
