"""Verify cancellation evidence, upgrade of a pending goal and the dispatch fence."""

from contextlib import aclosing
from uuid import UUID, uuid4

import pytest
from generic_pg_schema import assert_current_schema, assert_schema
from m8_payment_checkout_fixtures import ProviderWire
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import incoming
from test_m4_reply_rights_postgres import telegram
from test_m6_quote_acceptance_postgres import telegram_inbox
from test_m7_scheduling_reschedule_postgres import cancel, submit
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_appointment_reminder_postgres import (
    TelegramWire,
    book,
    drain,
    execute,
    facts,
    fresh_worker,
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

pytestmark = pytest.mark.integration


async def job(h, goal):
    [row] = await query(
        h,
        """SELECT status,error_code,claim_token,lease_until,worker_id,available_at,completed_at,
                  telegram_probe_claim,telegram_probe_generation,telegram_probe_version,
                  attempt_count,last_attempt_id,outbox_id
           FROM platform.messaging_jobs WHERE id=:id""",
        id=goal["id"],
    )
    return dict(row)


@pytest.mark.parametrize("when", ["before_probe_on_upgrade", "between_probe_and_begin"])
async def test_proven_cancelled_reminder_completes_without_dispatch(scheduling_pg, auth, when):
    h = scheduling_pg
    wire, provider = TelegramWire(), ProviderWire()
    work = await setup_agreement(h, auth, enabled=True)
    if when == "before_probe_on_upgrade":
        await h.runtime.engine.dispose()
        await _migrate("downgrade", "0061")
    try:
        async with aclosing(telegram(wire.request)) as transport:
            booked, inbound, *_ = await book(h, work, transport)
        appointment = UUID(booked.appointment_id)
        planned = await reminder(h, appointment)
        command = cancel(work, booked, key="m11-cancel-reminder")
        cancelled = None

        async def change_booking():
            nonlocal cancelled
            cancelled = await submit(h, command)
            assert cancelled.outcome == "CANCELLED"
            assert await submit(h, command) == cancelled

        if when == "before_probe_on_upgrade":
            await change_booking()
            old_visit, old_job = await facts(h, appointment), await job(h, planned)
            assert old_visit["status"] == "CANCELLED" and old_visit["released_at"] is not None
            assert old_job["status"] == "READY" and old_job["available_at"] == planned["due_at"]
            async with h.migrator.connect() as connection:
                await assert_schema(connection, "0061", "paid_confirmation_context_schema_profile")
        else:
            wire.before_probe = change_booking
    finally:
        if when == "before_probe_on_upgrade":
            await _migrate("upgrade", "0062")
    if when == "before_probe_on_upgrade":
        await h.runtime.check()
        async with h.migrator.connect() as connection:
            await assert_current_schema(connection)
        assert await reminder(h, appointment) == planned
        assert await facts(h, appointment) == old_visit and await job(h, planned) == old_job

    probes = wire.probes
    await set_open_window(h, work, planned["due_at"])
    async with reach_due(h, planned), fresh_worker(wire, provider) as worker:
        scheduled = await job(h, planned)
        await service_job(h, worker, planned["id"])
        closed = await job(h, planned)
        assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
        async with fresh_worker(wire, provider) as restarted:
            assert await restarted.database.recover_expired() == 0
            await drain(restarted)
        assert await job(h, planned) == closed

    assert cancelled is not None
    assert await reminder(h, appointment) == dict(planned) | {
        "available_at": scheduled["available_at"],
        "attempt_count": 1,
        "job_status": "SUCCEEDED",
        "skip_reason": "CANCELLED",
    }
    assert closed == scheduled | {
        "status": "SUCCEEDED",
        "attempt_count": 1,
        "completed_at": closed["completed_at"],
    }
    assert closed["completed_at"] is not None
    assert wire.probes - probes == int(when == "between_probe_and_begin")
    assert len(wire.sent) == 1 and not wire.reminders and not provider.requests


@pytest.mark.parametrize("mismatch", ["allocation", "recipient"])
async def test_cancelled_reminder_with_inconsistent_identity_stays_dead(
    scheduling_pg, auth, mismatch
):
    h = scheduling_pg
    wire, provider = TelegramWire(), ProviderWire()
    work = await setup_agreement(h, auth, enabled=True)
    async with aclosing(telegram(wire.request)) as transport:
        booked, *_ = await book(h, work, transport)
    appointment = UUID(booked.appointment_id)
    planned = await reminder(h, appointment)
    assert (await submit(h, cancel(work, booked))).outcome == "CANCELLED"
    if mismatch == "allocation":
        assert (
            await execute(
                h,
                "UPDATE platform.appointment_reminders SET allocation_id=:wrong WHERE id=:id",
                id=planned["id"],
                wrong=uuid4(),
            )
            == 1
        )
    else:
        _, _, other = await incoming(h, 3373, provider="TELEGRAM", chat="2001001", sender="2001001")
        assert (
            await execute(
                h,
                """UPDATE platform.appointment_reminders r
              SET client_id=c.client_id,identity_id=c.identity_id,conversation_id=c.id,chat_id=c.provider_chat_id
              FROM app.conversations c WHERE r.id=:id AND c.id=:other""",
                id=planned["id"],
                other=other,
            )
            == 1
        )
    probes = wire.probes
    async with reach_due(h, planned), fresh_worker(wire, provider) as worker:
        await service_job(h, worker, planned["id"])
    skipped = await reminder(h, appointment)
    rejected = await job(h, planned)
    assert (skipped["skip_reason"], rejected["status"], rejected["error_code"]) == (
        "CANCELLED",
        "DEAD",
        "NOT_ALLOWED",
    )
    assert skipped["message_id"] is rejected["outbox_id"] is None
    assert wire.probes == probes and not wire.reminders


async def test_cancellation_after_dispatch_keeps_unknown_and_original_attempt(scheduling_pg, auth):
    h = scheduling_pg
    wire, provider = TelegramWire(), ProviderWire()
    work = await setup_agreement(h, auth, enabled=True)
    async with aclosing(telegram(wire.request)) as transport:
        booked, inbound, *_ = await book(h, work, transport)
    appointment = UUID(booked.appointment_id)
    planned = await reminder(h, appointment)
    wire.lost_ack = True
    dispatch = None

    async def cancel_after_call(name):
        nonlocal dispatch
        if name == "before_finalize":
            assert len(wire.reminders) == 1
            [dispatch] = await query(
                h,
                "SELECT id,message_id,attempt_id FROM app.outbox_events WHERE id=:id",
                id=(await job(h, planned))["outbox_id"],
            )
            assert (await submit(h, cancel(work, booked))).outcome == "CANCELLED"

    await set_open_window(h, work, planned["due_at"])
    async with (
        reach_due(h, planned),
        fresh_worker(wire, provider, barrier=cancel_after_call) as worker,
    ):
        await service_job(h, worker, planned["id"])
        assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
        async with fresh_worker(wire, provider) as restarted:
            assert await restarted.database.recover_expired() == 0
            await drain(restarted)

    result = await reminder(h, appointment)
    closed = await job(h, planned)
    assert dispatch is not None and dispatch["attempt_id"] is not None
    assert (result["message_id"], result["outbox_id"], closed["last_attempt_id"]) == (
        dispatch["message_id"],
        dispatch["id"],
        dispatch["attempt_id"],
    )
    assert (result["delivery"], result["skip_reason"], closed["status"], closed["error_code"]) == (
        "UNKNOWN",
        None,
        "DEAD",
        "UNKNOWN_EXTERNAL_RESULT",
    )
    assert closed["attempt_count"] == 1 and len(wire.reminders) == 1
