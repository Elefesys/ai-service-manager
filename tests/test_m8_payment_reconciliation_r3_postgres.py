"""Exercise startup with a previously verified shop through the worker entrypoint."""

import asyncio
import json
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from asm.client_payments import yookassa
from asm.foundation import serve
from asm.messaging import worker
from m8_payment_checkout_fixtures import SHOP
from test_m2_1_postgres import query
from test_m7_scheduling_owner_day_postgres import shorten_hold_fixture
from test_m8_payment_checkout_postgres import attempts, first
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    card,
    inbox,
    movements,
    notify,
    placed,
    proof,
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
from test_m8_payment_reconciliation_r1_postgres import age_notification, drain_dialogue, effects
from test_tenancy_postgres import BA2, B

pytestmark = pytest.mark.integration


class StartupWire(ReconciliationWire):
    def __init__(self):
        super().__init__()
        self.shop_status = 200
        self.shop_statuses = []

    async def call(self, request):
        if request.method == "GET" and request.url.path == "/v3/payments":
            assert request.url.params == httpx.QueryParams({"limit": "1"})
            self.shop_statuses.append(self.shop_status)
            if self.shop_status != 200:
                return httpx.Response(self.shop_status)
        return await super().call(request)


@pytest.fixture
def serve_workers(monkeypatch, tmp_path):
    secret_file = tmp_path / "shop.key"
    config_file = tmp_path / "shops.json"
    secret_file.touch(mode=0o600)
    config_file.touch(mode=0o600)
    build_provider = yookassa.YooKassa
    run = worker.run
    run_once = worker.Worker.run_once

    @asynccontextmanager
    async def start(provider, *, count=1, shop=SHOP, issue_links=False):
        secret_file.write_text(shop.secret, encoding="utf-8")
        config_file.write_text(
            json.dumps(
                [
                    {
                        "workspace_id": str(shop.workspace_id),
                        "business_id": str(shop.business_id),
                        "confirmed_test_shop_id": shop.shop_id,
                        "secret_file": str(secret_file),
                        "return_url": shop.return_url,
                        "receipt_required": False,
                    }
                ]
            ),
            encoding="utf-8",
        )
        wires = []
        started = asyncio.Queue()
        completed = asyncio.Queue()
        resume = asyncio.Event()
        stops = []

        async def observe_start(role, database, wire, stop, **kwargs):
            stops.append(stop)
            wires.append(wire)
            started.put_nowait(None)
            await resume.wait()
            await run(role, database, wire, stop, **kwargs)

        async def observe_iteration(instance, *args, **kwargs):
            worked = await run_once(instance, *args, **kwargs)
            completed.put_nowait(instance.worker_id)
            return worked

        async def iterate(iterations, *, recover=None):
            async with asyncio.timeout(20):
                for _ in range(count):
                    await started.get()
                if recover is not None:
                    recover()
                resume.set()
                progress = Counter()
                while len(progress) < count or min(progress.values()) < iterations:
                    progress[await completed.get()] += 1

        with monkeypatch.context() as patch:
            patch.setenv("ASM_YOOKASSA_TEST_CONFIG", str(config_file))
            patch.setenv("ASM_YOOKASSA_ISSUE_LINKS", str(issue_links).lower())
            patch.setenv("ASM_TELEGRAM_ENABLED", "false")
            patch.delenv("ASM_POLZA_RUNTIME_CONFIG", raising=False)
            patch.delenv("ASM_POLZA_RUNTIME_KEY_FILE", raising=False)
            loop = asyncio.get_running_loop()
            patch.setattr(loop, "add_signal_handler", lambda *_: None)
            patch.setattr(loop, "remove_signal_handler", lambda *_: None)
            patch.setattr(
                yookassa,
                "YooKassa",
                lambda **kw: build_provider(**kw, transport=httpx.MockTransport(provider.call)),
            )
            patch.setattr(worker, "run", observe_start)
            patch.setattr(worker.Worker, "run_once", observe_iteration)
            async with asyncio.TaskGroup() as group:
                for _ in range(count):
                    group.create_task(serve("worker"))
                try:
                    yield iterate, wires
                finally:
                    for stop in stops:
                        stop.set()

    return start


async def test_r3_workers_reconcile_when_startup_verification_returns_503(
    scheduling_pg, auth, payment_webhook, serve_workers
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = StartupWire()
    work, attempt, checkout, provider_adapter = await placed(h, auth, provider)
    await provider_adapter.aclose()
    hold_id = attempt["hold_id"]
    await shorten_hold_fixture(h, SimpleNamespace(hold_id=str(hold_id)), seconds=0)
    await drain_dialogue(h)
    original = await card(auth, work, hold_id)
    baseline = await effects(h)
    payment_id = provider.paid()["id"]
    assert await notify(webhook, payment_id) == 200
    await age_notification(h, payment_id)
    before = await inbox(h, payment_id)
    assert (before["status"], before["attempts"], original["obligation"]["received_minor"]) == (
        "READY",
        0,
        0,
    )
    provider.shop_statuses.clear()
    provider.shop_status = provider.read_failure = 503
    receipt_sql = "SELECT id,provider_id,amount_minor FROM app.payment_movements"

    def recover():
        assert provider.shop_statuses == [503, 503]
        provider.shop_status = 200
        provider.read_failure = None

    async with serve_workers(provider, count=2) as (iterate, wires):
        await iterate(8, recover=recover)
        recorded = await inbox(h, payment_id)
        view = await card(auth, work, hold_id)
        difference = {key: count - baseline[key] for key, count in (await effects(h)).items()}
        totals = provider.counters(checkout.adapter)
        receipts = await query(h, receipt_sql)
        proof(
            "r3-startup-503",
            payment=payment_id,
            inbox=recorded["id"],
            shop_statuses=provider.shop_statuses,
            verification_gets=len(provider.verified_gets),
            status=recorded["status"],
            attempts=recorded["attempts"],
            movements=len(receipts),
            movement_id=receipts[0]["id"] if receipts else None,
            received_minor=view["obligation"]["received_minor"],
            hold=hold_id,
            hold_status=view["hold_status"],
            deadline=view["expires_at"],
            new_posts=totals["post"] - 1,
            send_calls=sum(wire.calls for wire in wires),
            **difference,
        )
        assert provider.shop_statuses == [503, 503]
        assert provider.verified_gets == [("payments", payment_id)]
        assert (recorded["id"], recorded["status"], recorded["attempts"]) == (
            before["id"],
            "DONE",
            1,
        )
        assert len(receipts) == 1 and (receipts[0]["provider_id"], receipts[0]["amount_minor"]) == (
            payment_id,
            50_000,
        )
        obligation = view["obligation"]
        assert (
            obligation["status"],
            obligation["received_minor"],
            obligation["credited_minor"],
        ) == ("PAID", 50_000, 50_000)
        assert obligation["id"] == original["obligation"]["id"] == str(attempt["obligation_id"])
        assert view["hold_id"] == original["hold_id"] == str(hold_id)
        assert view["hold_status"] == original["hold_status"] == "EXPIRED"
        assert view["expires_at"] == original["expires_at"]
        assert totals["post"] == 1 and not any(difference.values())
        assert sum(wire.calls for wire in wires) == 0

    assert await notify(webhook, payment_id) == 200
    async with serve_workers(provider) as (iterate, wires):
        await iterate(2)
        assert await inbox(h, payment_id) == recorded
        assert await card(auth, work, hold_id) == view
        assert await query(h, receipt_sql) == receipts
        assert await effects(h) == baseline
        assert provider.shop_statuses == [503, 503, 200]
        assert provider.verified_gets == [("payments", payment_id)]
        assert provider.counters(checkout.adapter)["post"] == 1
        assert sum(wire.calls for wire in wires) == 0
        proof(
            "r3-replay-and-restart",
            shop_status=200,
            webhook_http=200,
            extra_gets=0,
            extra_movements=0,
        )


@pytest.mark.parametrize(
    "configured",
    [
        replace(SHOP, workspace_id=B),
        replace(SHOP, business_id=BA2),
        replace(SHOP, shop_id="100501"),
        replace(SHOP, business_id=BA2, shop_id="100501"),
    ],
    ids=["workspace", "business", "shop-id", "unregistered"],
)
async def test_r3_failed_startup_admits_only_the_saved_test_binding(
    scheduling_pg, auth, payment_webhook, serve_workers, configured
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = StartupWire()
    work, attempt, checkout, provider_adapter = await placed(h, auth, provider)
    await provider_adapter.aclose()
    await drain_dialogue(h)
    baseline = await effects(h)
    bindings = """SELECT workspace_id,business_id,shop_id FROM platform.payment_checkout_test_shops
                  ORDER BY workspace_id,business_id"""
    saved = await query(h, bindings)
    assert saved == [
        {
            "workspace_id": SHOP.workspace_id,
            "business_id": SHOP.business_id,
            "shop_id": SHOP.shop_id,
        }
    ]
    payment_id = provider.paid()["id"]
    assert await notify(webhook, payment_id) == 200
    await age_notification(h, payment_id)
    before = await inbox(h, payment_id)
    provider.shop_statuses.clear()
    provider.shop_status = 503

    async with serve_workers(provider, shop=configured) as (iterate, wires):
        await iterate(2)
        assert provider.shop_statuses == [503]
        assert provider.verified_gets == []
        assert await inbox(h, payment_id) == before
        assert await query(h, bindings) == saved
        assert await movements(h) == []
        view = await card(auth, work, attempt["hold_id"])
        assert view["obligation"]["received_minor"] == 0
        assert provider.counters(checkout.adapter)["post"] == 1
        assert sum(wire.calls for wire in wires) == 0
        assert await effects(h) == baseline


async def test_r3_saved_binding_cannot_authorize_new_checkout_after_503(
    scheduling_pg, auth, serve_workers
):
    h = scheduling_pg
    provider = StartupWire()
    _, _, _, _, _, _, attempt, checkout, provider_adapter = await first(h, auth, provider)
    await provider_adapter.aclose()
    assert attempt["status"] == "QUEUED" and attempt["first_request_at"] is None
    provider.shop_statuses.clear()
    provider.shop_status = 503

    async with serve_workers(provider, issue_links=True) as (iterate, _):
        await iterate(12)
        (blocked,) = await attempts(h)
        assert blocked["id"] == attempt["id"]
        assert (blocked["status"], blocked["reason"], blocked["first_request_at"]) == (
            "BLOCKED",
            "STORE_UNAVAILABLE",
            None,
        ), await query(
            h, "SELECT kind,status,error_code FROM platform.messaging_jobs ORDER BY available_at,id"
        )
        assert provider.shop_statuses == [503]
        assert provider.counters(checkout.adapter)["post"] == 0
        assert provider.verified_gets == [] and not provider.objects
        proof("r3-checkout-after-503", new_posts=0, reason=blocked["reason"])
