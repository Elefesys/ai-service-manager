"""Notifications and authoritative YooKassa lookups through the real API and worker."""

import asyncio
import json
from base64 import b64decode
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.client_payments.yookassa import TestShop
from asm.foundation import RuntimeDatabase, Settings, create_app
from asm.messaging.database import MessagingDatabase, worker_active
from asm.messaging.worker import Worker
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    ProviderWire,
    SimulatedCrash,
    run_checkout,
)
from m8_payment_obligation_fixtures import get_path
from sqlalchemy.exc import OperationalError
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_m8_payment_checkout_postgres import approval_pg as approval_pg
from test_m8_payment_checkout_postgres import assessment_pg as assessment_pg
from test_m8_payment_checkout_postgres import auth as auth
from test_m8_payment_checkout_postgres import db as db
from test_m8_payment_checkout_postgres import first, modify, no_appointment
from test_m8_payment_checkout_postgres import intake_pg as intake_pg
from test_m8_payment_checkout_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_checkout_postgres import pricing_pg as pricing_pg
from test_m8_payment_checkout_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_checkout_postgres import search_pg as search_pg
from test_m8_payment_checkout_postgres import seeded as seeded
from test_m8_payment_checkout_postgres import service_request_pg as service_request_pg

pytestmark = pytest.mark.integration
NOTIFY = f"/webhooks/yookassa/test/{SHOP.shop_id}"


class ReconciliationWire(ProviderWire):
    def __init__(self):
        super().__init__()
        self.refunds = {}
        self.verified_gets = []
        self.read_failure = None

    async def call(self, request):
        assert request.method in ("GET", "POST") and request.url.host == "api.yookassa.ru"
        assert b64decode(request.headers["Authorization"].split()[1]).startswith(
            (SHOP.shop_id + ":").encode()
        )
        if request.method == "GET" and request.url.path != "/v3/payments":
            assert not worker_active()
            category, object_id = request.url.path.split("/")[-2:]
            self.verified_gets.append((category, object_id))
            if self.read_failure == "crash":
                raise SimulatedCrash
            if self.read_failure:
                return httpx.Response(self.read_failure)
            if category == "refunds":
                raw = self.refunds.get(object_id)
            else:
                raw = next((p for p in self.objects.values() if p["id"] == object_id), None)
            return httpx.Response(200, json=raw) if raw is not None else httpx.Response(404)
        return await super().call(request)

    def paid(self):
        (row,) = self.objects.values()
        row.update(status="succeeded", paid=True)
        row.setdefault("captured_at", datetime.now(UTC).isoformat())
        return row


@pytest.fixture
async def payment_webhook(scheduling_pg):
    settings = Settings()
    app = create_app(settings, RuntimeDatabase(settings))
    trusted = httpx.ASGITransport(app=app, client=("185.71.76.8", 32123))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=trusted, base_url="https://asm.test") as client,
    ):
        yield client, app


async def notify(client, object_id, event="payment.succeeded", *, url=NOTIFY):
    # Deliberately wrong hints. Only the verified GET can establish these facts.
    response = await client.post(
        url,
        json={
            "type": "notification",
            "event": event,
            "object": {
                "id": object_id,
                "status": "succeeded",
                "paid": True,
                "test": False,
                "recipient": {"account_id": "999"},
                "amount": {"value": "10.00", "currency": "USD"},
                "captured_at": "2000-01-01T00:00:00Z",
            },
        },
    )
    return response.status_code


async def card(auth, work, hold_id):
    response = await auth.client.get(get_path(work, str(hold_id)))
    assert response.status_code == 200
    return response.json()


async def movements(h):
    return await query(
        h,
        "SELECT kind,provider_id,amount_minor,currency,credited,reason FROM app.payment_movements ORDER BY verified_at,id",
    )


async def inbox(h, object_id):
    (row,) = await query(
        h,
        """SELECT id,status,notified_at,attempts,reason FROM platform.payment_reconciliation_inbox
               WHERE object_id=:object_id""",
        object_id=object_id,
    )
    return row


async def worker_for(h, adapter, *, rotated=False):
    shop = (
        SHOP
        if not rotated
        else TestShop(*SHOP.scope, SHOP.shop_id, SHOP.return_url, "test_rotated_receipt")
    )
    assert await adapter.verify_shop(shop)
    reconciliation = PaymentReconciliation(h.kernel, adapter, {shop.scope: shop})
    return Worker(h.kernel, PaymentWire(), reconciliation=reconciliation)


async def placed(h, auth, provider):
    _, work, _, _, _, _, attempt, checkout, adapter = await first(h, auth, provider)
    try:
        await run_checkout(h, checkout, attempt)
    except BaseException:
        await adapter.aclose()
        raise
    assert (await card(auth, work, attempt["hold_id"]))["obligation"]["status"] == "UNPAID"
    return work, attempt, checkout, adapter


def counts(provider, checkout):
    return provider.counters(checkout.adapter) | {"verification_get": len(provider.verified_gets)}


def proof(case, **fields):
    print("M8.2A", json.dumps({"case": case, **fields}, default=str), flush=True)


async def test_p3_p5_commit_deduplicate_restart_and_count_two_real_payments(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        hold = attempt["hold_id"]
        original = await card(auth, work, hold)
        payment = provider.paid()
        assert await asyncio.gather(
            notify(webhook, payment["id"]), notify(webhook, payment["id"])
        ) == [200, 200]
        received = await inbox(h, payment["id"])
        assert received["notified_at"] is not None and received["status"] == "READY"
        assert await movements(h) == []
        assert (await card(auth, work, hold))["obligation"]["status"] == "CHECKING"
        a, b = await worker_for(h, adapter), await worker_for(h, adapter)
        await asyncio.gather(a.reconciliation.run_once(), b.reconciliation.run_once())
        paid = await card(auth, work, hold)
        expected = original["obligation"] | {
            "status": "PAID",
            "received_minor": 50_000,
            "credited_minor": 50_000,
        }
        assert paid == original | {"obligation": expected}
        assert len(await movements(h)) == 1 and len(provider.verified_gets) == 1

        fresh = await worker_for(h, adapter, rotated=True)
        assert await notify(webhook, payment["id"]) == 200
        assert await notify(webhook, payment["id"], "payment.waiting_for_capture") == 200
        await fresh.reconciliation.run_once()
        assert await card(auth, work, hold) == paid
        assert len(await movements(h)) == 1 and len(provider.verified_gets) == 1
        assert (await inbox(h, payment["id"]))["id"] == received["id"]
        proof(
            "p3-duplicate-restart",
            payment=payment["id"],
            inbox=received["id"],
            movements=1,
            amount_minor=paid["obligation"]["received_minor"],
            **counts(provider, checkout),
        )

        other = payment | {"id": str(uuid4())}
        provider.objects[str(uuid4())] = other
        assert await notify(webhook, other["id"]) == 200
        await fresh.reconciliation.run_once()
        total = (await card(auth, work, hold))["obligation"]
        assert total == expected | {
            "received_minor": 100_000,
            "credited_minor": 100_000,
            "overpaid_minor": 50_000,
            "payment_review": "OVERPAYMENT",
        }
        rows = await movements(h)
        assert {(row["provider_id"], row["amount_minor"]) for row in rows} == {
            (payment["id"], 50_000),
            (other["id"], 50_000),
        }
        assert all(worker.adapter.effects == 0 for worker in (a, b, fresh))
        await no_appointment(h)
        proof(
            "p5-two-ids",
            obligation=attempt["obligation_id"],
            payments=[dict(row) for row in rows],
            received_minor=total["received_minor"],
            overpaid_minor=total["overpaid_minor"],
            movements=2,
            appointments=0,
            visit_messages=0,
            **counts(provider, checkout),
        )
    finally:
        await adapter.aclose()


async def test_p3_callback_precedes_checkout_response(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    client, _ = payment_webhook
    provider = ReconciliationWire()
    provider.status = "succeeded"
    _, work, _, _, _, _, attempt, checkout, adapter = await first(h, auth, provider)
    try:
        worker = await worker_for(h, adapter)

        async def early():
            (payment,) = provider.objects.values()
            assert (
                await scalar(
                    h,
                    "SELECT provider_id FROM app.payment_checkout_attempts WHERE id=:id",
                    id=attempt["id"],
                )
                is None
            )
            assert await notify(client, payment["id"]) == 200
            assert await movements(h) == []
            await worker.run_once()
            assert (await card(auth, work, attempt["hold_id"]))["obligation"][
                "received_minor"
            ] == 50_000

        provider.after_create = early
        await run_checkout(h, checkout, attempt)
        (row,) = await movements(h)
        assert row["credited"] and row["amount_minor"] == 50_000
        assert worker.adapter.effects == checkout.adapter.effects == 0
        await no_appointment(h)
        proof(
            "p3-early",
            payment=row["provider_id"],
            movements=1,
            checkout_provider_id_at_callback=None,
            **counts(provider, checkout),
        )
    finally:
        await adapter.aclose()


@pytest.mark.parametrize(
    ("changes", "reason", "actual", "stored"),
    [
        ({"recipient": {"account_id": "999"}}, "MERCHANT_MISMATCH", 0, None),
        ({"test": False}, "MODE_MISMATCH", 0, None),
        (
            {"amount": {"value": "499.00", "currency": "RUB"}},
            "AMOUNT_MISMATCH",
            49_900,
            (49_900, "RUB"),
        ),
        (
            {"amount": {"value": "550.00", "currency": "RUB"}},
            "AMOUNT_MISMATCH",
            55_000,
            (55_000, "RUB"),
        ),
        (
            {"amount": {"value": "500.00", "currency": "USD"}},
            "CURRENCY_MISMATCH",
            0,
            (50_000, "USD"),
        ),
        ({"status": "waiting_for_capture", "paid": True}, "UNCONFIRMED_PAYMENT", 0, None),
    ],
)
async def test_p3_reconciliation_checks_the_get(
    scheduling_pg,
    auth,
    payment_webhook,
    changes,
    reason,
    actual,
    stored,
):
    h = scheduling_pg
    client, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        payment = provider.paid()
        payment.update(changes)
        assert await notify(client, payment["id"]) == 200
        worker = await worker_for(h, adapter)
        await worker.run_once()
        row = await inbox(h, payment["id"])
        assert row["reason"] == reason
        current = (await card(auth, work, attempt["hold_id"]))["obligation"]
        assert current["credited_minor"] == 0 and current["received_minor"] == actual
        assert current["overpaid_minor"] == max(actual - 50_000, 0)
        if reason == "UNCONFIRMED_PAYMENT":
            assert current["status"] == "CHECKING"
        else:
            assert current["status"] == "REVIEW" and current["payment_review"] == reason
        rows = await movements(h)
        assert [(row["amount_minor"], row["currency"]) for row in rows] == (
            [stored] if stored else []
        )
        assert not any(row["credited"] for row in rows) and len(provider.verified_gets) == 1
        assert worker.adapter.effects == 0
        await no_appointment(h)
        proof(
            "p3-review",
            result=reason,
            received_minor=actual,
            movements=len(rows),
            **counts(provider, checkout),
        )
    finally:
        await adapter.aclose()


async def test_p3_get_refused_crash_lease_and_recovery(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    client, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        payment = provider.paid()
        assert await notify(client, payment["id"]) == 200
        worker = await worker_for(h, adapter)
        provider.read_failure = 503
        await worker.run_once()
        rejected = await inbox(h, payment["id"])
        assert (rejected["status"], rejected["attempts"], rejected["reason"]) == (
            "READY",
            1,
            "GET_UNAVAILABLE",
        )
        assert await movements(h) == []
        await modify(
            h,
            "UPDATE platform.payment_reconciliation_inbox SET available_at=clock_timestamp() WHERE id=:id",
            id=rejected["id"],
        )
        provider.read_failure = "crash"
        with pytest.raises(SimulatedCrash):
            await worker.run_once()
        assert (await inbox(h, payment["id"]))["status"] == "LEASED" and await movements(h) == []
        await modify(
            h,
            "UPDATE platform.payment_reconciliation_inbox SET lease_until=clock_timestamp() WHERE id=:id",
            id=rejected["id"],
        )
        provider.read_failure = None
        fresh = await worker_for(h, adapter, rotated=True)
        await fresh.run_once()
        finished = await inbox(h, payment["id"])
        assert (finished["id"], finished["attempts"], finished["status"]) == (
            rejected["id"],
            3,
            "DONE",
        )
        assert len(await movements(h)) == 1
        assert (await card(auth, work, attempt["hold_id"]))["obligation"][
            "received_minor"
        ] == 50_000
        assert worker.adapter.effects == fresh.adapter.effects == 0
        await no_appointment(h)
        assert len(provider.verified_gets) == 3
        proof("p3-get-restart", payment=payment["id"], movements=1, **counts(provider, checkout))
    finally:
        await adapter.aclose()


async def test_p3_unknown_id_stays_for_review_after_post_window(scheduling_pg, auth):
    h = scheduling_pg
    provider = ReconciliationWire()
    provider.first = "http500"
    _, work, _, _, _, _, attempt, checkout, adapter = await first(h, auth, provider)
    try:
        await run_checkout(h, checkout, attempt)
        await modify(
            h,
            """UPDATE app.payment_checkout_attempts SET
                 created_at=statement_timestamp()-interval '25 hours',
                 first_request_at=statement_timestamp()-interval '25 hours' WHERE id=:id""",
            id=attempt["id"],
        )
        restarted_checkout = Worker(h.kernel, PaymentWire(), checkout=checkout.checkout)
        await run_checkout(h, restarted_checkout, attempt)
        restarted_receipts = await worker_for(h, adapter, rotated=True)
        await restarted_receipts.run_once()
        view = (await card(auth, work, attempt["hold_id"]))["obligation"]
        assert (view["status"], view["payment_review"], view["received_minor"]) == (
            "REVIEW",
            "UNKNOWN_PAYMENT",
            0,
        )
        assert not await movements(h)
        assert (checkout.adapter.effects, restarted_checkout.adapter.effects) == (0, 0)
        assert sum(request[0] == "POST" for request in provider.requests) == 1
        assert provider.verified_gets == []
        await no_appointment(h)
        proof(
            "p3-unknown-id-after-window",
            result=view["payment_review"],
            movements=0,
            **counts(provider, checkout),
        )
    finally:
        await adapter.aclose()


async def test_p3_verified_refund_keeps_original_payment(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    client, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        payment = provider.paid()
        assert await notify(client, payment["id"]) == 200
        worker = await worker_for(h, adapter)
        await worker.reconciliation.run_once()
        refund = str(uuid4())
        provider.refunds[refund] = {
            "id": refund,
            "payment_id": payment["id"],
            "status": "succeeded",
            "amount": {"value": "100.00", "currency": "RUB"},
        }
        assert await notify(client, refund, "refund.succeeded") == 200
        await worker.reconciliation.run_once()
        assert await notify(client, refund, "refund.succeeded") == 200
        await worker.reconciliation.run_once()
        paid, returned = await movements(h)
        assert (paid["kind"], paid["provider_id"], paid["amount_minor"]) == (
            "PAYMENT",
            payment["id"],
            50_000,
        )
        assert (returned["kind"], returned["provider_id"], returned["amount_minor"]) == (
            "REFUND",
            refund,
            10_000,
        )
        view = (await card(auth, work, attempt["hold_id"]))["obligation"]
        assert (view["received_minor"], view["credited_minor"], view["refunded_minor"]) == (
            50_000,
            40_000,
            10_000,
        )
        assert provider.verified_gets == [("payments", payment["id"]), ("refunds", refund)]
        await no_appointment(h)
        proof(
            "p3-refund-notification",
            payment=payment["id"],
            refund=refund,
            movements=2,
            **counts(provider, checkout),
        )
    finally:
        await adapter.aclose()


async def test_p3_webhook_rejects_forged_source_and_fails_before_ack(
    scheduling_pg, payment_webhook, monkeypatch
):
    h = scheduling_pg
    trusted, app = payment_webhook
    object_id = str(uuid4())
    transport = httpx.ASGITransport(app=app, client=("192.0.2.18", 32123))
    async with httpx.AsyncClient(transport=transport, base_url="https://asm.test") as fake:
        result = await fake.post(
            NOTIFY,
            headers={"X-Forwarded-For": "185.71.76.8"},
            json={
                "type": "notification",
                "event": "payment.succeeded",
                "object": {"id": object_id},
            },
        )
        assert result.status_code == 403
    assert await notify(trusted, object_id, url="/webhooks/yookassa/test/999") == 403
    assert await h.kernel.register_checkout_shop(*SHOP.scope, SHOP.shop_id, SHOP.return_url)

    async def outage(*args):
        raise OperationalError(None, None, RuntimeError("controlled failure"))

    with monkeypatch.context() as patch:
        patch.setattr(MessagingDatabase, "receive_payment_notification", outage)
        assert await notify(trusted, object_id) == 503
    assert await scalar(h, "SELECT count(*) FROM platform.payment_reconciliation_inbox") == 0
    assert (
        await notify(trusted, object_id) == 200 and (await inbox(h, object_id))["status"] == "READY"
    )
    assert await movements(h) == []
