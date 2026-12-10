"""P4–P5 through verified notifications, the shipped worker and owner reads."""

import asyncio
import json
import os
import sys
from contextlib import aclosing
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.messaging.database import MessagingDatabase, worker_active
from asm.messaging.worker import Worker
from generic_pg_schema import assert_schema
from m7_scheduling_fixtures import ZONE, retire_fixture_work_dispatches
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    accept_telegram_work,
    accept_work,
    checkout_worker,
    open_checkout,
)
from m8_payment_obligation_fixtures import accept_terms, fixed_price, hold_work
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m4_reply_rights_postgres import connection, telegram
from test_m6_owner_decisions_postgres import owner_post
from test_m7_scheduling_holds_postgres import command_http, offer, owner_get
from test_m7_scheduling_owner_day_postgres import conflicts_route, day_route, shorten_hold_fixture
from test_m7_scheduling_reschedule_postgres import initial_appointment, owner_booking, wall
from test_m8_payment_checkout_postgres import attempts, modify, run_checkout
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    card,
    movements,
    notify,
    worker_for,
)
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m8_payment_reconciliation_r1_postgres import fresh_worker
from test_tenancy_postgres import BA2, BB, UA, A, B

pytestmark = pytest.mark.integration


def proof(case, **fields):
    print("M8.2B", json.dumps({"case": case, **fields}, default=str), flush=True)


async def start_checkout(h, auth, provider, *, telegram_client=None):
    accept = accept_telegram_work if telegram_client is not None else accept_work
    token, work = await accept(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    preview = await owner_get(auth, work.preview_url())
    await owner_post(
        auth,
        work.preview_url(),
        token,
        {
            "action": "schedule",
            "timezone": ZONE,
            "expected_version": preview["schedule_version"],
            "week": [{"weekday": i, "start_minute": 945, "end_minute": 1200} for i in range(7)],
        },
    )
    hold = await hold_work(h, work, day, "paid-at-1600", at="16:00")
    worker, adapter = await checkout_worker(h, provider, telegram_client=telegram_client)
    opened = await open_checkout(auth, token, work, hold.hold_id, "checkout-at-1600")
    assert opened.status_code == 200
    (attempt,) = await attempts(h)
    await run_checkout(h, worker, attempt)
    assert len(provider.objects) == 1
    return token, work, hold, day, worker, adapter


async def reviews(auth, work, business=None):
    selection = work.selection
    return await owner_get(
        auth,
        f"/api/v1/workspaces/{selection.workspace_id}/businesses/{business or selection.business_id}"
        "/payment-reconciliation-reviews",
    )


async def job_and_outbox(h):
    return await query(
        h,
        """SELECT j.id AS job_id,b.id AS outbox_id,b.message_id,j.status AS job_status,b.status
           FROM platform.messaging_jobs j JOIN app.outbox_events b
             ON (j.workspace_id,j.outbox_id)=(b.workspace_id,b.id)
           WHERE j.kind='SEND_PAID_HOLD_CONFIRMATION'""",
    )


async def pair_drain(h, worker):
    other_engine = create_async_engine(os.environ["ASM_DATABASE_URL"], hide_parameters=True)
    other = Worker(MessagingDatabase(other_engine, environment="TEST"), PaymentWire())
    try:
        async with asyncio.timeout(12):
            while True:
                if any(await asyncio.gather(worker.run_once(), other.run_once())):
                    continue
                if not await scalar(
                    h,
                    """SELECT EXISTS(SELECT 1 FROM platform.messaging_jobs
                  WHERE kind IN ('APPLY_PAID_HOLD','SEND_PAID_HOLD_CONFIRMATION') AND status IN ('READY','RUNNING'))""",
                ):
                    return [
                        permit
                        for permit in worker.adapter.delivered + other.adapter.delivered
                        if permit.text.startswith("Запись подтверждена на ")
                    ]
                await asyncio.sleep(0.1)
    finally:
        await other_engine.dispose()


async def assert_booked(auth, work, hold, day):
    view = await owner_booking(auth, work)
    assert view["requires_prepayment"] is True
    booking = view["booking"]
    assert booking["outcome"] == "CONFIRMED"
    assert (booking["hold_id"], booking["allocation_id"]) == (hold.hold_id, hold.allocation_id)
    assert wall(booking["visit_start"]) == "16:00"
    entries = (await owner_get(auth, day_route(day)))["entries"]
    matches = [entry["booking"] for entry in entries if entry["kind"] == "APPOINTMENT"]
    assert len(matches) == 1
    assert matches[0]["appointment_id"] == booking["appointment_id"]
    return booking


@pytest.mark.parametrize("scenario", ["two_payments", "underpayment", "refunded_before_apply"])
async def test_p4_p5_apply_only_verified_net_coverage(
    scheduling_pg, auth, payment_webhook, scenario
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    _, work, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
    try:
        payment = provider.paid()
        if scenario == "underpayment":
            payment["amount"]["value"] = "300.00"
        assert await asyncio.gather(
            notify(webhook, payment["id"]), notify(webhook, payment["id"])
        ) == [200, 200]
        worker = await worker_for(h, adapter)
        assert await worker.reconciliation.run_once()
        assert len(await movements(h)) == 1
        assert (await owner_booking(auth, work))["booking"]["outcome"] == "HELD"
        assert await job_and_outbox(h) == []
        if scenario == "refunded_before_apply":
            refund = str(uuid4())
            provider.refunds[refund] = {
                "id": refund,
                "payment_id": payment["id"],
                "status": "succeeded",
                "amount": {"value": "200.00", "currency": "RUB"},
            }
            assert await notify(webhook, refund, "refund.succeeded") == 200
            assert await worker.reconciliation.run_once()
        if scenario == "two_payments":
            other_id = str(uuid4())
            provider.objects["second"] = payment | {"id": other_id}
            assert await notify(webhook, other_id) == 200
            assert await worker.reconciliation.run_once()
        permits = await pair_drain(h, worker)
        assert await notify(webhook, payment["id"]) == 200
        assert await pair_drain(h, await worker_for(h, adapter)) == []
        money = (await card(auth, work, hold.hold_id))["obligation"]
        result = (await owner_booking(auth, work))["booking"]
        if scenario == "two_payments":
            result = await assert_booked(auth, work, hold, day)
            assert (money["received_minor"], money["overpaid_minor"]) == (100_000, 50_000)
            assert {row["provider_id"] for row in await movements(h)} == {payment["id"], other_id}
            (outbox,) = await job_and_outbox(h)
            assert outbox["status"] == "SENT"
            (permit,) = permits
            assert "16:00" in permit.text
            assert permit.chat_id == checkout.adapter.delivered[0].chat_id
            assert await scalar(h, "SELECT count(*) FROM app.appointments") == 1
            (review,) = (await reviews(auth, work))["items"]
            assert review == {
                "id": str(await scalar(h, "SELECT id FROM platform.paid_hold_results")),
                "reason": "OVERPAYMENT",
                "amount_minor": 100_000,
                "overpaid_minor": 50_000,
                "currency": "RUB",
                "scope": work.selection.model_dump(mode="json")
                | {"hold_id": hold.hold_id, "allocation_id": hold.allocation_id},
            }
        else:
            assert result["outcome"] == "HELD"
            assert money["received_minor"] == (30_000 if scenario == "underpayment" else 50_000)
            assert money["credited_minor"] == (0 if scenario == "underpayment" else 30_000)
            assert permits == [] and await job_and_outbox(h) == []
            assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0
            assert (await reviews(auth, work))["items"] == []
        assert provider.counters(checkout.adapter)["post"] == 1
        proof(
            scenario,
            hold=hold.hold_id,
            allocation=hold.allocation_id,
            appointment=result.get("appointment_id"),
            received_minor=money["received_minor"],
            credited_minor=money["credited_minor"],
            overpaid_minor=money["overpaid_minor"],
            movements=len(await movements(h)),
            confirmations=len(permits),
            new_provider_posts=0,
        )
    finally:
        await adapter.aclose()


async def test_p4_late_payment_keeps_b_and_one_owner_review(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    token, a, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
    try:
        b = await accept_terms(h, auth, token, "NONE", fixed_price(400_000))
        assert a.selection.client_id != b.selection.client_id
        deadline = await shorten_hold_fixture(h, hold, seconds=-0.001)
        issued = await offer(h, b, day, "other-client-offer")
        appointment, _ = await initial_appointment(h, b, issued, "16:00", "other-client-choice")
        b_before = await owner_booking(auth, b)
        assert "requires_prepayment" not in b_before
        moves = await movements(h)
        assert not moves and (await card(auth, b, appointment.hold_id))["obligation"] is None
        payment = provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        assert await pair_drain(h, await worker_for(h, adapter)) == []
        payment_view = await card(auth, a, hold.hold_id)
        assert (payment_view["hold_status"], payment_view["obligation"]["received_minor"]) == (
            "EXPIRED",
            50_000,
        )
        assert datetime.fromisoformat(payment_view["expires_at"]) == deadline
        assert payment_view["obligation"]["overpaid_minor"] == 0
        (task,) = (await reviews(auth, a))["items"]
        assert (task["reason"], task["booking_issue"], task["hold_id"], task["amount_minor"]) == (
            "PAID_HOLD_NOT_CONFIRMED",
            "HOLD_EXPIRED",
            hold.hold_id,
            50_000,
        )
        lookup = conflicts_route(hold_id=task["hold_id"])
        (work,) = (await owner_get(auth, lookup))["entries"]
        assert work["kind"] == "HOLD"
        assert work["selection"] == a.selection.model_dump(exclude={"workspace_id", "business_id"})
        assert work["booking"] == (await owner_booking(auth, a))["booking"]
        assert (work["booking"]["hold_id"], work["booking"]["allocation_id"]) == (
            hold.hold_id,
            hold.allocation_id,
        )
        assert await owner_get(auth, conflicts_route(business=BA2, hold_id=task["hold_id"])) == {
            "entries": []
        }
        for path, status, code in (
            (
                conflicts_route(workspace=B, business=BB, hold_id=task["hold_id"]),
                403,
                "ACCESS_DENIED",
            ),
            (a.booking_url(client_id=b.selection.client_id), 404, "NOT_FOUND"),
        ):
            denied = await auth.client.get(path)
            assert (denied.status_code, denied.json()) == (status, {"error": {"code": code}})
        first_movements = [dict(row) for row in await movements(h)]
        assert len(first_movements) == 1

        second_id = str(uuid4())
        provider.objects["late-second"] = payment | {"id": second_id}
        assert await notify(webhook, second_id) == 200
        assert await pair_drain(h, await worker_for(h, adapter)) == []
        refreshed_card = await card(auth, a, hold.hold_id)
        assert refreshed_card == payment_view | {
            "obligation": payment_view["obligation"]
            | {
                "received_minor": 100_000,
                "credited_minor": 100_000,
                "overpaid_minor": 50_000,
                "payment_review": "OVERPAYMENT",
            }
        }
        (refreshed_task,) = (await reviews(auth, a))["items"]
        proof(
            "late-review-refresh",
            before=task,
            after=refreshed_task,
            card_before_minor=payment_view["obligation"]["received_minor"],
            card_received_minor=refreshed_card["obligation"]["received_minor"],
            card_overpaid_minor=refreshed_card["obligation"]["overpaid_minor"],
        )
        assert refreshed_task == task | {"amount_minor": 100_000, "overpaid_minor": 50_000}
        assert task["overpaid_minor"] == 0

        assert await notify(webhook, second_id) == 200
        await h.runtime.engine.dispose()
        assert await pair_drain(h, fresh_worker(h, adapter)) == []
        assert (await reviews(auth, a))["items"] == [refreshed_task]
        assert await card(auth, a, hold.hold_id) == refreshed_card
        assert await owner_get(auth, lookup) == {"entries": [work]}
        assert await owner_booking(auth, b) == b_before
        assert await job_and_outbox(h) == []
        assert await scalar(h, "SELECT count(*) FROM app.appointments") == 1
        assert (
            await scalar(
                h, "SELECT count(*) FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'"
            )
            == 1
        )
        assert await scalar(h, "SELECT credited_minor FROM platform.paid_hold_results") == 50_000
        assert (await card(auth, b, appointment.hold_id))["obligation"] is None
        saved_movements = [dict(row) for row in await movements(h)]
        assert saved_movements == first_movements + [
            first_movements[0] | {"provider_id": second_id}
        ]
        assert provider.verified_gets == [("payments", payment["id"]), ("payments", second_id)]
        assert (await reviews(auth, a, BA2))["items"] == []
        membership = text(
            "UPDATE platform.workspace_memberships SET role=:role WHERE (workspace_id,user_account_id)=(:ws,:owner)"
        )
        async with h.migrator.begin() as conn:
            await conn.execute(membership, {"role": "ADMIN", "ws": A, "owner": UA})
        try:
            for path in (lookup, a.booking_url()):
                denied = await auth.client.get(path)
                assert (denied.status_code, denied.json()) == (
                    403,
                    {"error": {"code": "ACCESS_DENIED"}},
                )
        finally:
            async with h.migrator.begin() as conn:
                await conn.execute(membership, {"role": "OWNER", "ws": A, "owner": UA})
        assert provider.counters(checkout.adapter)["post"] == 1
        proof(
            "late-b-owns-time",
            a_hold=hold.hold_id,
            a_allocation=hold.allocation_id,
            expires_at=deadline,
            a_appointments=0,
            a_received_minor=refreshed_task["amount_minor"],
            a_overpaid_minor=refreshed_task["overpaid_minor"],
            a_confirmations=0,
            a_review=task["id"],
            a_order=work["selection"]["order_id"],
            a_session=work["selection"]["session_id"],
            a_obligation=refreshed_card["obligation"]["id"],
            movements=len(saved_movements),
            b_appointment=appointment.appointment_id,
            b_allocation=appointment.allocation_id,
            b_visit_start=b_before["booking"]["visit_start"],
            b_money_rows=0,
            new_provider_posts=0,
        )
    finally:
        await adapter.aclose()


@pytest.mark.parametrize("boundary", ["paid_hold_before_apply", "paid_hold_after_commit"])
async def test_p4_worker_process_stop_and_restart(scheduling_pg, auth, payment_webhook, boundary):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    _, work, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
    try:
        payment = provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        assert await (await worker_for(h, adapter)).reconciliation.run_once()
        env = os.environ | {"PYTHONPATH": "backend/src:tests"}
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            str(Path(__file__).with_name("m8_paid_hold_fixtures.py")),
            boundary,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            assert (
                await asyncio.wait_for(process.stdout.readline(), 10)
            ).decode().strip() == boundary
            before = await job_and_outbox(h)
            assert len(await movements(h)) == 1
            if boundary == "paid_hold_before_apply":
                assert before == []
                assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0
            else:
                assert len(before) == 1 and before[0]["status"] == "PENDING"
                await assert_booked(auth, work, hold, day)
        finally:
            if process.returncode is None:
                process.kill()
            await process.communicate()
        if not before:
            await modify(
                h,
                """UPDATE platform.messaging_jobs SET lease_until=clock_timestamp() - interval '1 second'
                   WHERE kind='APPLY_PAID_HOLD' AND status='RUNNING'""",
            )
            assert await h.kernel.recover_expired() == 1
        permits = await pair_drain(h, await worker_for(h, adapter))
        assert len(permits) == 1 and "16:00" in permits[0].text
        booking = await assert_booked(auth, work, hold, day)
        (sent,) = await job_and_outbox(h)
        assert sent["status"] == "SENT"
        if before:
            assert all(sent[k] == before[0][k] for k in ("job_id", "outbox_id", "message_id"))
        assert len(await movements(h)) == provider.counters(checkout.adapter)["post"] == 1
        proof(
            boundary,
            hold=hold.hold_id,
            allocation=hold.allocation_id,
            appointment=booking["appointment_id"],
            outbox=sent["outbox_id"],
            movements=1,
            confirmations=1,
            new_provider_posts=0,
        )
    finally:
        await adapter.aclose()


async def test_p4_rechecks_database_time_after_waiting_for_resource(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    _, work, hold, _, _, adapter = await start_checkout(h, auth, provider)
    waiter_engine = create_async_engine(
        os.environ["ASM_DATABASE_URL"],
        hide_parameters=True,
        connect_args={"application_name": "m8-paid-hold-resource-wait"},
    )
    try:
        payment = provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        assert await (await worker_for(h, adapter)).reconciliation.run_once()
        job = await scalar(h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'")
        claim = await claim_job(h, job)
        deadline = await shorten_hold_fixture(h, hold, seconds=1.25)
        waiter = Worker(MessagingDatabase(waiter_engine, environment="TEST"), PaymentWire())
        async with h.migrator.begin() as lock:
            resource = (
                await lock.execute(
                    text(
                        "SELECT id FROM app.scheduling_resources WHERE workspace_id=:ws AND business_id=:business FOR UPDATE"
                    ),
                    {"ws": work.identity.workspace_id, "business": work.identity.business_id},
                )
            ).scalar_one()
            # The same production predicate sees exact equality as expired.
            equality = (
                await lock.execute(
                    text("""
                SELECT platform.scheduling_paid_hold_problem(a,h,s,:resource,h.expires_at)
                FROM app.payment_checkout_attempts a
                JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(a.workspace_id,a.business_id,a.hold_id)
                JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
                WHERE h.id=:hold
            """),
                    {"resource": resource, "hold": hold.hold_id},
                )
            ).scalar_one()
            assert equality == "HOLD_EXPIRED"
            queued = asyncio.create_task(waiter.execute(claim))
            async with asyncio.timeout(0.9):
                while not (
                    await scalar(
                        h,
                        """
                    SELECT EXISTS(SELECT 1 FROM pg_stat_activity
                      WHERE application_name='m8-paid-hold-resource-wait'
                        AND cardinality(pg_blocking_pids(pid))>0)
                """,
                    )
                ):
                    await asyncio.sleep(0.015)
            assert not queued.done()
            before_expiry = (await lock.execute(text("SELECT clock_timestamp()"))).scalar_one()
            assert before_expiry < deadline
            await lock.execute(
                text("""
                SELECT pg_sleep(greatest(0, extract(epoch FROM (CAST(:deadline AS timestamptz) - clock_timestamp())))+0.02)
            """),
                {"deadline": deadline},
            )
        await queued
        (task,) = (await reviews(auth, work))["items"]
        assert task["booking_issue"] == equality
        assert await job_and_outbox(h) == []
        assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0
        assert len(await movements(h)) == 1
        assert (await card(auth, work, hold.hold_id))["hold_status"] == "EXPIRED"
        proof(
            "database-clock",
            waiting_since=before_expiry,
            expires_at=deadline,
            equality=equality,
            hold=hold.hold_id,
            appointment_count=0,
            review=task["id"],
        )
    finally:
        await adapter.aclose()
        await waiter_engine.dispose()


async def test_p4_upgrade_0040_queues_existing_verified_payment(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    _, work, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
    try:
        await retire_fixture_work_dispatches(h, work)
        await _migrate("downgrade", "0040")
        try:
            payment = provider.paid()
            assert await notify(webhook, payment["id"]) == 200
            claim = await h.kernel.claim_payment_reconciliation({SHOP.scope: SHOP.shop_id})
            assert claim is not None and claim.object_id == payment["id"]
            observation = await adapter.observe(SHOP, claim.kind, claim.object_id)
            await h.kernel.finish_payment_reconciliation(claim, observation)
            before = await movements(h)
            assert len(before) == 1
            assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0
        finally:
            await _migrate("upgrade", "0042")
        async with h.migrator.connect() as connection:
            await assert_schema(connection, "0042", "manual_payments_refunds_schema_profile")
        permits = await pair_drain(h, await worker_for(h, adapter))
        assert len(permits) == 1
        booked = await assert_booked(auth, work, hold, day)
        assert await movements(h) == before
        assert len(provider.verified_gets) == provider.counters(checkout.adapter)["post"] == 1
        proof(
            "upgrade-0040-0042",
            hold=hold.hold_id,
            allocation=hold.allocation_id,
            appointment=booked["appointment_id"],
            movements=1,
            confirmations=1,
            new_provider_posts=0,
        )
    finally:
        await adapter.aclose()


@pytest.mark.parametrize("scenario", ["allowed", "rights_revoked", "unknown", "cancelled", "moved"])
async def test_p4_admits_only_current_confirmation_to_telegram(
    scheduling_pg, auth, payment_webhook, scenario
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    confirmation_phase = False
    confirmation_text = None
    calls = []

    async def transport(request):
        nonlocal confirmation_text
        assert not worker_active()
        data = json.loads(request.content)
        assert data["business_connection_id"] == EXTERNAL
        method = request.url.path.rsplit("/", 1)[-1]
        if confirmation_phase:
            calls.append(method)
        if method == "getBusinessConnection":
            return connection(reply=not (confirmation_phase and scenario == "rights_revoked"))
        assert method == "sendMessage" and data["chat_id"] == h.intake_scope["chat"]
        if confirmation_phase:
            confirmation_text = data["text"]
            assert confirmation_text == f"Запись подтверждена на {day:%d.%m.%Y} 16:00 ({ZONE})."
            assert (
                await scalar(h, "SELECT count(*) FROM app.appointments WHERE status='CONFIRMED'")
                == 1
            )
            if scenario == "unknown":
                raise httpx.ReadTimeout("Synthetic response loss")
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "message_id": 91240 if confirmation_phase else 91239,
                    "chat": {"id": int(data["chat_id"]), "type": "private"},
                    "business_connection_id": EXTERNAL,
                },
            },
        )

    async with aclosing(telegram(transport)) as client:
        token, work, hold, day, worker, adapter = await start_checkout(
            h, auth, provider, telegram_client=client
        )
        try:
            payment = provider.paid()
            assert await notify(webhook, payment["id"]) == 200
            assert await (await worker_for(h, adapter)).reconciliation.run_once()
            job = await scalar(
                h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'"
            )
            await worker.execute(await claim_job(h, job))
            booked = await assert_booked(auth, work, hold, day)
            original = booked["appointment_id"]
            (pending,) = await job_and_outbox(h)
            assert pending["status"] == "PENDING"
            path = work.booking_url().split("?")[0] + f"/{original}"
            selection = work.selection
            refs = selection.model_dump(include={"client_id", "quote_id", "order_id"})
            if scenario == "cancelled":
                result = await command_http(
                    auth,
                    token,
                    path + "/cancel",
                    "cancel-paid",
                    refs | {"reason": "Клиент отменил визит"},
                )
                assert result.status_code == 200
            if scenario == "moved":
                offered = await command_http(
                    auth,
                    token,
                    path + "/reschedule-offers",
                    "paid-reschedule-offer",
                    refs | {"date": str(day)},
                )
                assert offered.status_code == 200
                option = next(
                    row for row in offered.json()["options"] if wall(row["visit_start"]) == "16:30"
                )
                result = await command_http(
                    auth,
                    token,
                    path + "/reschedule",
                    "move-paid",
                    refs | {"option_id": option["option_id"], "reason": "Клиент попросил позже"},
                )
                assert result.status_code == 200

            confirmation_phase = True
            await worker.execute(await claim_job(h, pending["job_id"]))
            if scenario in {"allowed", "unknown"}:
                assert calls == ["getBusinessConnection", "sendMessage"]
            elif scenario == "rights_revoked":
                assert calls == ["getBusinessConnection"]
            else:
                assert calls == []
            expected = (
                "SENT"
                if scenario == "allowed"
                else "UNKNOWN"
                if scenario == "unknown"
                else "FAILED"
            )
            (final,) = await job_and_outbox(h)
            assert final["status"] == expected and final["outbox_id"] == pending["outbox_id"]
            after = await owner_booking(auth, work)
            assert (await card(auth, work, hold.hold_id))["obligation"]["received_minor"] == 50_000
            assert await notify(webhook, payment["id"]) == 200
            assert not await (await worker_for(h, adapter)).reconciliation.run_once()
            assert await pair_drain(h, Worker(h.kernel, PaymentWire(), telegram=client)) == []
            assert await job_and_outbox(h) == [final]
            assert await owner_booking(auth, work) == after
            assert len(await movements(h)) == 1
            assert provider.counters(worker.adapter)["post"] == 1
            proof(
                scenario,
                outbox=final["outbox_id"],
                message=final["message_id"],
                delivery=final["status"],
                original_appointment=original,
                current_appointment=after["booking"]["appointment_id"],
                telegram_observations=calls.count("getBusinessConnection"),
                telegram_send_calls=calls.count("sendMessage"),
                delivered_text=confirmation_text if expected == "SENT" else None,
                new_provider_posts=0,
            )
        finally:
            await adapter.aclose()
