"""Owner refund decisions, PostgreSQL reservations and the ordinary payment worker."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from generic_pg_schema import assert_schema
from m7_scheduling_fixtures import retire_fixture_work_dispatches
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    SimulatedCrash,
    open_checkout,
    run_checkout,
)
from m8_payment_obligation_fixtures import accept_terms, fixed_price, hold_work
from m8_refund_fixtures import RefundWire
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import scalar
from test_m3_1_turns_postgres import wait_due
from test_m7_scheduling_holds_postgres import owner_get
from test_m7_scheduling_owner_day_postgres import shorten_hold_fixture
from test_m7_scheduling_reschedule_postgres import owner_booking
from test_m8_manual_payment_api_postgres import activity_url, command_id, payment_command, proof
from test_m8_paid_hold_postgres import (
    assert_booked,
    job_and_outbox,
    pair_drain,
    reviews,
    start_checkout,
)
from test_m8_payment_checkout_postgres import attempts, modify
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import card, movements, notify
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m8_payment_reconciliation_r1_postgres import drain_dialogue, effects
from test_m8_payment_reconciliation_r1_postgres import reviews as review_url
from test_tenancy_postgres import BA2, BB, UA, A, B

pytestmark = pytest.mark.integration


def refund_worker(h, provider):
    kernel = MessagingDatabase(h.runtime.engine, environment="TEST")
    return Worker(
        kernel,
        PaymentWire(),
        reconciliation=PaymentReconciliation(kernel, provider, {SHOP.scope: SHOP}),
    )


async def activity(auth, work, hold):
    return await owner_get(auth, activity_url(work, hold.hold_id))


async def refund_status(auth, work, hold, receipt, intent):
    view = await activity(auth, work, hold)
    entries = {row["id"]: row for row in view["entries"]}
    return entries[receipt], entries[intent]


def balance(entry):
    return tuple(entry[name] for name in ("refunded_minor", "reserved_minor", "available_minor"))


async def due(h, intent, *, aged=False):
    if aged:
        await modify(
            h,
            """UPDATE platform.payment_refund_intents SET
          recorded_at=recorded_at-interval '25 hours', first_request_at=first_request_at-interval '25 hours',
          available_at=clock_timestamp(), lease_until=lease_until-interval '25 hours'
          WHERE id=:id""",
            id=intent,
        )
    else:
        await modify(
            h,
            "UPDATE platform.payment_refund_intents SET available_at=clock_timestamp() WHERE id=:id",
            id=intent,
        )


async def finish_acceptance_turn(h, work):
    # Finish the client's quote-acceptance turn before measuring any payment effects.
    acceptance_turn = await scalar(
        h,
        """SELECT turn_id FROM app.conversation_turn_messages
           WHERE workspace_id=:workspace AND message_id=:message""",
        workspace=work.selection.workspace_id,
        message=work.agreement["source"]["message_id"],
    )
    await wait_due(h, acceptance_turn)
    await drain_dialogue(h)
    assert await scalar(
        h,
        """SELECT bool_and(status='SUCCEEDED') FROM platform.messaging_jobs
           WHERE workspace_id=:workspace AND turn_id=:turn AND kind='PROCESS_TURN'""",
        workspace=work.selection.workspace_id,
        turn=acceptance_turn,
    )


@pytest.fixture
async def paid_checkout(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = RefundWire()
    token, work, hold, day, _, adapter = await start_checkout(h, auth, provider)
    try:
        await finish_acceptance_turn(h, work)
        payment = provider.paid()["id"]
        assert await notify(webhook, payment) == 200
        worker = refund_worker(h, adapter)
        assert await worker.reconciliation.run_once()
        (confirmation,) = await pair_drain(h, worker)
        appointment = await assert_booked(auth, work, hold, day)
        (entry,) = (await activity(auth, work, hold))["entries"]
        assert entry["source"] == "YOOKASSA" and entry["kind"] == "PAYMENT"
        assert balance(entry) == (0, 0, 50_000)
        yield SimpleNamespace(
            h=h,
            webhook=webhook,
            provider=provider,
            adapter=adapter,
            auth=auth,
            token=token,
            work=work,
            hold=hold,
            payment=payment,
            receipt=entry["id"],
            appointment=appointment,
            confirmation=confirmation.attempt_id,
            db_effects=await effects(h),
        )
    finally:
        await adapter.aclose()


async def request_refund(paid, key, amount):
    return await payment_command(
        paid.auth,
        paid.token,
        paid.work,
        paid.hold.hold_id,
        "payment-refunds",
        key,
        payment_id=paid.receipt,
        amount_minor=amount,
        reason="Решение владельца",
        confirm_offline=False,
    )


async def verify_visit(paid):
    assert (await owner_booking(paid.auth, paid.work))["booking"] == paid.appointment
    assert await effects(paid.h) == paid.db_effects
    assert len(await job_and_outbox(paid.h)) == 1


@pytest.mark.parametrize("scenario", ["overpayment", "unknown_refund"])
async def test_payment_review_upgrade_preserves_existing_operations(paid_checkout, scenario):
    p = paid_checkout
    before_outbox = await job_and_outbox(p.h)
    await retire_fixture_work_dispatches(p.h, p.work)
    await _migrate("downgrade", "0043")
    try:
        async with p.h.migrator.connect() as conn:
            await assert_schema(conn, "0043", "fiscal_receipt_schema_profile")
        if scenario == "overpayment":
            provider_id = str(uuid4())
            p.provider.objects["second"] = p.provider.paid() | {"id": provider_id}
            assert await notify(p.webhook, provider_id) == 200
            assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
            review_id = str(await scalar(p.h, "SELECT id FROM platform.paid_hold_results"))
            expected = {"reason": "OVERPAYMENT", "amount_minor": 100_000, "overpaid_minor": 50_000}
        else:
            response = await request_refund(p, "navigation-upgrade", 30_000)
            assert response.status_code == 200, response.text
            review_id = response.json()["id"]
            p.provider.loss = "timeout"
            assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
            (provider_id,) = p.provider.refunds
            expected = {"reason": "REFUND_UNKNOWN", "amount_minor": 30_000}
        before_activity = await activity(p.auth, p.work, p.hold)
        before_movements = await movements(p.h)
        assert await reviews(p.auth, p.work) == {"items": [], "next_cursor": None}
    finally:
        await _migrate("upgrade", "0062")

    await p.h.runtime.check()
    async with p.h.migrator.connect() as conn:
        await assert_schema(conn, "0062", "cancelled_appointment_reminder_schema_profile")
    assert await activity(p.auth, p.work, p.hold) == before_activity
    assert await movements(p.h) == before_movements
    item = {
        "id": review_id,
        "currency": "RUB",
        "scope": p.work.selection.model_dump(mode="json")
        | {"hold_id": p.hold.hold_id, "allocation_id": p.hold.allocation_id},
    } | expected
    queue = await reviews(p.auth, p.work)
    assert queue == {"items": [item], "next_cursor": None}
    assert await owner_get(p.auth, review_url() + "?cursor=" + review_id) == {
        "items": [],
        "next_cursor": None,
    }
    assert await reviews(p.auth, p.work, BA2) == {"items": [], "next_cursor": None}
    foreign = await p.auth.client.get(review_url(B, BB))
    assert foreign.status_code in (403, 404) and "items" not in foreign.json()
    activity_path = activity_url(p.work, p.hold.hold_id)
    wrong_client = activity_path.replace(p.work.selection.client_id, str(uuid4()))
    assert wrong_client != activity_path
    denied = await p.auth.client.get(wrong_client)
    assert denied.status_code == 404 and "entries" not in denied.json()

    membership = """UPDATE platform.workspace_memberships SET role=:role
        WHERE (workspace_id,user_account_id)=(:ws,:owner)"""
    await modify(p.h, membership, role="ADMIN", ws=A, owner=UA)
    try:
        for path in (review_url(), activity_path):
            denied = await p.auth.client.get(path)
            assert (denied.status_code, denied.json()) == (
                403,
                {"error": {"code": "ACCESS_DENIED"}},
            )
    finally:
        await modify(p.h, membership, role="OWNER", ws=A, owner=UA)
    assert await reviews(p.auth, p.work) == queue

    if scenario == "unknown_refund":
        initial, unknown = await refund_status(p.auth, p.work, p.hold, p.receipt, review_id)
        assert balance(initial) == (0, 30_000, 20_000) and unknown["status"] == "UNKNOWN"
        p.provider.loss = None
        await due(p.h, review_id)
        await p.h.runtime.engine.dispose()
        assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
        after, confirmed = await refund_status(p.auth, p.work, p.hold, p.receipt, review_id)
        assert balance(after) == (30_000, 0, 20_000) and confirmed["status"] == "SUCCEEDED"
        assert await reviews(p.auth, p.work) == {"items": [], "next_cursor": None}
        assert await notify(p.webhook, provider_id, "refund.succeeded") == 200
        assert not await refund_worker(p.h, p.adapter).reconciliation.run_once()
        assert await refund_status(p.auth, p.work, p.hold, p.receipt, review_id) == (
            after,
            confirmed,
        )
        assert len(p.provider.refund_posts) == 1
    else:
        assert await notify(p.webhook, provider_id) == 200
        assert not await refund_worker(p.h, p.adapter).reconciliation.run_once()
        assert await reviews(p.auth, p.work) == queue
        assert not p.provider.refund_posts
    assert len(await movements(p.h)) == 2
    assert await job_and_outbox(p.h) == before_outbox
    await verify_visit(p)
    proof(
        "review-navigation-upgrade",
        scenario=scenario,
        scope=item["scope"],
        task=review_id,
        appointment=p.appointment["appointment_id"],
        refund_posts=len(p.provider.refund_posts),
        outbox=before_outbox[0]["outbox_id"],
    )


async def test_two_300_refunds_after_crash_and_25h_two_worker_recovery(paid_checkout):
    p = paid_checkout
    async with asyncio.TaskGroup() as group:
        async with p.h.migrator.begin() as lock:
            await lock.execute(
                text("SELECT id FROM app.payment_movements WHERE id=:id FOR UPDATE"),
                {"id": p.receipt},
            )
            commands = [
                group.create_task(request_refund(p, key, 30_000))
                for key in ("concurrent-a", "concurrent-b")
            ]
            async with asyncio.timeout(1.5):
                while (
                    len(
                        waiters := await query(
                            p.h,
                            """
                    SELECT pid FROM pg_stat_activity
                    WHERE usename='asm_runtime' AND cardinality(pg_blocking_pids(pid))>0
                    """,
                        )
                    )
                    != 2
                ):
                    await asyncio.sleep(0.01)
    responses = [command.result() for command in commands]
    assert sorted(r.status_code for r in responses) == [200, 409]
    succeeded = next(r for r in responses if r.status_code == 200)
    rejected = next(r for r in responses if r.status_code == 409)
    assert rejected.json()["error"]["code"] == "REFUND_BALANCE_INSUFFICIENT"
    winner = ("concurrent-a", "concurrent-b")[responses.index(succeeded)]
    intent = succeeded.json()["id"]
    prior, pending = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert balance(prior) == (0, 30_000, 20_000) and pending["status"] == "PENDING"

    async def check_committed_reserve(intent_id):
        (row,) = await query(
            p.h,
            """SELECT status,first_request_at,amount_minor
            FROM platform.payment_refund_intents WHERE id=:id""",
            id=intent_id,
        )
        assert row["status"] == "UNKNOWN" and row["first_request_at"] is not None
        assert row["amount_minor"] in (20_000, 30_000)

    p.provider.before_refund = check_committed_reserve
    p.provider.loss = "crash"
    with pytest.raises(SimulatedCrash):
        await refund_worker(p.h, p.adapter).reconciliation.run_once()
    assert len(p.provider.refund_posts) == len(p.provider.refunds) == 1
    unknown_payment, unknown = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert balance(unknown_payment) == (0, 30_000, 20_000) and unknown["status"] == "UNKNOWN"
    assert (await request_refund(p, winner, 30_000)).json() == {"id": intent}
    assert (await request_refund(p, winner, 29_000)).status_code == 409
    (provider_id,) = p.provider.refunds
    await due(p.h, intent, aged=True)
    await p.h.runtime.engine.dispose()
    p.provider.loss = None
    workers = [refund_worker(p.h, p.adapter), refund_worker(p.h, p.adapter)]
    assert sum(await asyncio.gather(*(w.reconciliation.run_once() for w in workers))) == 1
    after, confirmed = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert balance(after) == (30_000, 0, 20_000) and confirmed["status"] == "SUCCEEDED"
    assert len(p.provider.refund_posts) == 1
    assert ("refunds", provider_id) in p.provider.verified_gets
    assert await notify(p.webhook, provider_id, "refund.succeeded") == 200
    await refund_worker(p.h, p.adapter).reconciliation.run_once()
    assert len(await movements(p.h)) == 2

    remainder = await request_refund(p, "remaining-200", 20_000)
    assert remainder.status_code == 200, remainder.text
    await refund_worker(p.h, p.adapter).reconciliation.run_once()
    after, final = await refund_status(p.auth, p.work, p.hold, p.receipt, remainder.json()["id"])
    assert balance(after) == (50_000, 0, 0) and final["status"] == "SUCCEEDED"
    assert (await request_refund(p, "too-much", 100)).status_code == 409
    assert len(p.provider.refund_posts) == len(p.provider.refunds) == 2
    assert sorted(m["amount_minor"] for m in await movements(p.h)) == [20_000, 30_000, 50_000]
    await verify_visit(p)
    proof(
        "refund-race",
        client_db_connections=len(waiters),
        local_payment=p.receipt,
        provider_payment=p.payment,
        intent=intent,
        provider_refund=provider_id,
        refund_posts=2,
        recovery_posts=0,
        unknown_available=20_000,
        final_available=0,
        final_refunds=list(p.provider.refunds),
        appointment=p.appointment["appointment_id"],
    )


@pytest.mark.parametrize("scenario", ["full", "external-partial", "canceled", "revoked"])
async def test_refund_verified_balance_and_rights(paid_checkout, scenario):
    p = paid_checkout
    p.provider.outcome = "pending" if scenario == "canceled" else "succeeded"
    external_id = None
    if scenario == "external-partial":
        external_id = p.provider.record_refund(p.payment, 20_000)["id"]
    if scenario == "revoked":

        async def revoke():
            await modify(
                p.h,
                "UPDATE platform.workspace_memberships SET role='PROVIDER' WHERE workspace_id=:ws AND user_account_id=:owner",
                ws=A,
                owner=UA,
            )

        p.provider.before_list = revoke
    amount = 30_000 if scenario == "external-partial" else 50_000
    response = await request_refund(p, scenario, amount)
    assert response.status_code == 200, response.text
    intent = response.json()["id"]
    try:
        assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
    finally:
        if scenario == "revoked":
            await modify(
                p.h,
                "UPDATE platform.workspace_memberships SET role='OWNER' WHERE workspace_id=:ws AND user_account_id=:owner",
                ws=A,
                owner=UA,
            )

    provider_id = next((key for key in p.provider.refunds if key != external_id), None)
    if scenario == "canceled":
        receipt, pending = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
        assert balance(receipt) == (0, 50_000, 0) and pending["status"] in ("PENDING", "UNKNOWN")
        p.provider.refunds[provider_id]["status"] = "canceled"
        await due(p.h, intent)
        await p.h.runtime.engine.dispose()
        assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
        assert ("refunds", provider_id) in p.provider.verified_gets
    restored = scenario in ("canceled", "revoked")
    receipt, result = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert result["status"] == ("REJECTED" if restored else "SUCCEEDED")
    assert balance(receipt) == ((0, 0, 50_000) if restored else (50_000, 0, 0))
    assert len(p.provider.refund_posts) == int(scenario != "revoked")
    if external_id:
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
        await refund_worker(p.h, p.adapter).reconciliation.run_once()
        assert len(await movements(p.h)) == 3
        assert balance((await refund_status(p.auth, p.work, p.hold, p.receipt, intent))[0]) == (
            50_000,
            0,
            0,
        )
    await verify_visit(p)
    proof(
        scenario,
        payment=p.payment,
        intent=intent,
        provider_refund=provider_id,
        dashboard_refund=external_id,
        posts=len(p.provider.refund_posts),
        verified_balance=balance(receipt),
        appointment=p.appointment["appointment_id"],
    )


async def test_refund_500_ambiguous_dashboard_amount_keeps_unknown_and_does_not_retry_late(
    paid_checkout,
):
    p = paid_checkout
    response = await request_refund(p, "uncertain-200", 20_000)
    assert response.status_code == 200, response.text
    intent = response.json()["id"]
    p.provider.loss = "http500"
    assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
    assert balance((await refund_status(p.auth, p.work, p.hold, p.receipt, intent))[0]) == (
        0,
        20_000,
        30_000,
    )
    external = p.provider.record_refund(p.payment, 20_000)
    assert await notify(p.webhook, external["id"], "refund.succeeded") == 200
    await due(p.h, intent, aged=True)
    assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
    receipt, unknown = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert unknown["status"] == "UNKNOWN" and balance(receipt) == (20_000, 20_000, 10_000)
    assert len(p.provider.refund_posts) == len(p.provider.refunds) == 1
    await verify_visit(p)


async def test_manual_receipt_and_independent_online_confirmation_share_one_appointment(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = RefundWire()
    token, work, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
    try:
        before = await activity(auth, work, hold)
        assert before == {"online_payment_uncertain": True, "entries": []}
        rejected = await payment_command(
            auth,
            token,
            work,
            hold.hold_id,
            "payment-receipts",
            "manual-while-pending",
            method="CASH",
            amount_minor=50_000,
            reason="Наличные",
            acknowledge_online_risk=False,
        )
        assert (
            rejected.status_code == 409
            and rejected.json()["error"]["code"] == "ONLINE_PAYMENT_UNCERTAIN"
        )
        manual = await command_id(
            auth,
            token,
            work,
            hold.hold_id,
            "payment-receipts",
            "confirmed-manual",
            method="CASH",
            amount_minor=50_000,
            reason="Наличные",
            acknowledge_online_risk=True,
        )
        worker = refund_worker(h, adapter)
        assert len(await pair_drain(h, worker)) == 1
        booking = await assert_booked(auth, work, hold, day)
        initial = await effects(h)
        payment = provider.paid()["id"]
        assert await notify(webhook, payment) == 200
        worker = refund_worker(h, adapter)
        assert await worker.reconciliation.run_once()
        assert await pair_drain(h, worker) == []
        result = await activity(auth, work, hold)
        entries = {row["source"]: row for row in result["entries"]}
        assert not result["online_payment_uncertain"]
        assert sorted(entries) == ["MANUAL", "YOOKASSA"] and len(result["entries"]) == 2
        assert entries["MANUAL"]["id"] == manual
        assert [entry["amount_minor"] for entry in entries.values()] == [50_000, 50_000]
        obligation = (await card(auth, work, hold.hold_id))["obligation"]
        assert (obligation["received_minor"], obligation["overpaid_minor"]) == (100_000, 50_000)
        assert await notify(webhook, payment) == 200
        assert not await refund_worker(h, adapter).reconciliation.run_once()
        assert await effects(h) == initial
        assert (await owner_booking(auth, work))["booking"] == booking
        assert len(await job_and_outbox(h)) == len(provider.objects) == 1
        assert provider.counters(checkout.adapter)["post"] == 1 and not provider.refund_posts
        proof(
            "manual-then-online",
            manual=manual,
            provider_payment=payment,
            online=entries["YOOKASSA"]["id"],
            amount=100_000,
            overpaid=50_000,
            appointment=booking["appointment_id"],
            additional_posts=0,
            additional_confirmations=0,
        )
    finally:
        await adapter.aclose()


async def test_upgrade_0041_preserves_receipts_refund_appointment_and_late_review(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = RefundWire()
    adapter = None

    async def reconcile_0041(object_id, event="payment.succeeded"):
        assert await notify(webhook, object_id, event) == 200
        claim = await h.kernel.claim_payment_reconciliation({SHOP.scope: SHOP.shop_id})
        assert claim is not None and claim.object_id == object_id
        observation = await adapter.observe(SHOP, claim.kind, object_id)
        await h.kernel.finish_payment_reconciliation(claim, observation)

    await _migrate("downgrade", "0041")
    try:
        token, timely, hold, day, checkout, adapter = await start_checkout(h, auth, provider)
        timely_payment = provider.paid()["id"]
        await reconcile_0041(timely_payment)
        assert len(await pair_drain(h, Worker(h.kernel, PaymentWire()))) == 1
        booking = await assert_booked(auth, timely, hold, day)
        booking_before = await owner_booking(auth, timely)
        refund = provider.record_refund(timely_payment, 20_000)
        await reconcile_0041(refund["id"], "refund.succeeded")
        late = await accept_terms(
            h, auth, token, "FIXED_DEPOSIT", fixed_price(400_000), amount=50_000
        )
        late_hold = await hold_work(h, late, day + timedelta(days=1), "old-late", at="16:00")
        opened = await open_checkout(auth, token, late, late_hold.hold_id, "old-late-link")
        assert opened.status_code == 200
        late_attempt = next(a for a in await attempts(h) if str(a["hold_id"]) == late_hold.hold_id)
        await run_checkout(h, checkout, late_attempt)
        await shorten_hold_fixture(h, late_hold, seconds=-0.001)
        late_payment = next(row for row in provider.objects.values() if row["id"] != timely_payment)
        late_payment.update(status="succeeded", paid=True)
        await reconcile_0041(late_payment["id"])
        assert await pair_drain(h, Worker(h.kernel, PaymentWire())) == []
        (task,) = (await reviews(auth, late))["items"]
        assert task["hold_id"] == late_hold.hold_id and task["booking_issue"] == "HOLD_EXPIRED"
        movements_sql = "SELECT id,provider_id,payment_movement_id,amount_minor FROM app.payment_movements ORDER BY id"
        before = await query(h, movements_sql)
        assert [row["amount_minor"] for row in before] == [50_000, 20_000, 50_000]
        cards = [await card(auth, timely, hold.hold_id), await card(auth, late, late_hold.hold_id)]
        existing_effects = await effects(h)
        posts = len(provider.requests)
    finally:
        await _migrate("upgrade", "0042")
        if adapter is not None:
            await adapter.aclose()

    async with h.migrator.connect() as connection:
        await assert_schema(connection, "0042", "manual_payments_refunds_schema_profile")
    assert await query(h, movements_sql) == before
    assert [
        await card(auth, timely, hold.hold_id),
        await card(auth, late, late_hold.hold_id),
    ] == cards
    assert await owner_booking(auth, timely) == booking_before
    assert (await reviews(auth, late))["items"] == [task]
    assert await effects(h) == existing_effects and len(provider.requests) == posts
    entries = (await activity(auth, timely, hold))["entries"]
    assert next(balance(row) for row in entries if row["kind"] == "PAYMENT") == (20_000, 0, 30_000)
    proof(
        "upgrade-0041-0042",
        movements=before,
        appointment=booking["appointment_id"],
        late_task=task["id"],
        late_hold=late_hold.hold_id,
        additional_post=0,
    )
