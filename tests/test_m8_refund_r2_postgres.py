"""Two refund workers apply provider lists in the opposite order to their reads."""

import asyncio
from contextlib import aclosing
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from asm.client_payments.yookassa import YooKassa
from m8_payment_checkout_fixtures import SHOP
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_auth_postgres import browser
from test_m2_1_postgres import query
from test_m8_manual_payment_api_postgres import proof
from test_m8_payment_checkout_postgres import modify
from test_m8_payment_reconciliation_postgres import notify
from test_m8_refund_postgres import activity, balance, refund_worker, request_refund, verify_visit
from test_m8_refund_r1_postgres import approval_pg as approval_pg
from test_m8_refund_r1_postgres import assessment_pg as assessment_pg
from test_m8_refund_r1_postgres import auth as auth
from test_m8_refund_r1_postgres import db as db
from test_m8_refund_r1_postgres import intake_pg as intake_pg
from test_m8_refund_r1_postgres import paid_checkout as paid_checkout
from test_m8_refund_r1_postgres import payment_webhook as payment_webhook
from test_m8_refund_r1_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_refund_r1_postgres import pricing_pg as pricing_pg
from test_m8_refund_r1_postgres import scheduling_pg as scheduling_pg
from test_m8_refund_r1_postgres import scripted_refund_adapter, verified_refunds
from test_m8_refund_r1_postgres import search_pg as search_pg
from test_m8_refund_r1_postgres import seeded as seeded
from test_m8_refund_r1_postgres import service_request_pg as service_request_pg

pytestmark = pytest.mark.integration


async def external_observations(paid, external_id):
    return await query(
        paid.h,
        """SELECT status, shop_id, refund_payment_movement_id, observed_amount_minor
           FROM platform.payment_reconciliation_inbox
           WHERE kind='REFUND' AND shop_id=:shop AND object_id=:refund""",
        shop=SHOP.shop_id,
        refund=external_id,
    )


async def view(paid, owner=None):
    activity_view = await activity(owner or paid.auth, paid.work, paid.hold)
    return {row["id"]: row for row in activity_view["entries"]}


@pytest.mark.parametrize(
    ("terminal", "refund_amount", "initial_posts"),
    [("succeeded", 20_000, 0), ("canceled", 50_000, 1)],
)
async def test_late_pending_list_preserves_first_terminal_result(
    paid_checkout, terminal, refund_amount, initial_posts
):
    p = paid_checkout
    external = p.provider.record_refund(p.payment, 30_000, status="pending")
    external_id = external["id"]
    queued = []
    for key in ("stale-list", "terminal-list"):
        response = await request_refund(p, key, 25_000)
        assert response.status_code == 200, response.text
        queued.append(response.json()["id"])
    stale_id, terminal_id = queued
    assert await external_observations(p, external_id) == []

    paths = {f"/v3/payments/{p.payment}", "/v3/refunds"}
    snapshots = {}
    captured, release = asyncio.Event(), asyncio.Event()

    async def stale_wire(request):
        response = await p.provider.call(request)
        if request.method == "GET" and request.url.path in paths:
            snapshots[request.url.path] = response.json()
            if snapshots.keys() == paths:
                captured.set()
            await release.wait()
        return response

    stale_engine = create_async_engine(
        p.h.runtime.engine.url, poolclass=NullPool, hide_parameters=True
    )
    stale_host = SimpleNamespace(runtime=SimpleNamespace(engine=stale_engine))
    try:
        async with (
            aclosing(
                YooKassa(environment="TEST", transport=httpx.MockTransport(stale_wire))
            ) as old,
            aclosing(scripted_refund_adapter(p, "invalid-request", for_intent=terminal_id)) as new,
            asyncio.TaskGroup() as workers,
        ):
            stale = workers.create_task(refund_worker(stale_host, old).run_once())
            await asyncio.wait_for(captured.wait(), 5)
            assert snapshots["/v3/refunds"]["items"] == [external]
            assert snapshots[f"/v3/payments/{p.payment}"].get("refunded_amount") is None
            (leased,) = await query(
                p.h, "SELECT id FROM platform.payment_refund_intents WHERE lease_token IS NOT NULL"
            )
            assert str(leased["id"]) == stale_id
            external["status"] = terminal
            assert await refund_worker(p.h, new).run_once()
            first_terminal = await external_observations(p, external_id)
            release.set()
        assert stale.result()
    finally:
        await stale_engine.dispose()

    posts = len(p.provider.refund_posts)
    assert posts == initial_posts
    if posts:
        assert p.provider.refund_posts[0][1]["metadata"]["asm_refund_id"] == terminal_id
    assert len(p.provider.refunds) == 1
    watch = ("refunds", external_id)
    assert p.provider.verified_gets.count(watch) == 0
    immediate = await view(p)
    assert all(immediate[decision]["status"] == "REJECTED" for decision in queued)
    immediate_observation = await external_observations(p, external_id)
    async with browser(p.auth.settings) as (app, client):
        client.cookies.update(p.auth.client.cookies)
        reloaded = await view(p, replace(p.auth, app=app, client=client))
    assert reloaded == immediate and p.provider.verified_gets.count(watch) == 0

    # Make a wrongly queued lookup due. A 503 must not repair the stored balance.
    await modify(
        p.h,
        """UPDATE platform.payment_reconciliation_inbox SET available_at=clock_timestamp()
           WHERE shop_id=:shop AND kind='REFUND' AND object_id=:refund AND status='READY'""",
        shop=SHOP.shop_id,
        refund=external_id,
    )
    p.provider.read_failure = 503
    await p.h.runtime.engine.dispose()
    async with aclosing(
        YooKassa(environment="TEST", transport=httpx.MockTransport(p.provider.call))
    ) as restarted:
        await refund_worker(p.h, restarted).run_once()
        after_restart = await view(p)
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
        await refund_worker(p.h, restarted).run_once()
        after_replay = await view(p)
    restart_gets = p.provider.verified_gets.count(watch)
    expected_movements = {external_id: 30_000} if terminal == "succeeded" else {}
    assert await verified_refunds(p) == expected_movements
    assert len(p.provider.refund_posts) == posts
    await verify_visit(p)

    # Admission can run while the shop is still unavailable for reads.
    accepted = await request_refund(p, "available-remainder", refund_amount)
    proof(
        "r2-delayed-pending",
        terminal=terminal,
        receipt=p.receipt,
        provider_refund=external_id,
        decisions=queued,
        first_terminal_inbox=[row["status"] for row in first_terminal],
        after_stale_inbox=[row["status"] for row in immediate_observation],
        immediate=balance(immediate[p.receipt]),
        reloaded=balance(reloaded[p.receipt]),
        restarted=balance(after_restart[p.receipt]),
        replayed=balance(after_replay[p.receipt]),
        proposed_minor=refund_amount,
        proposed_http=accepted.status_code,
        proposed_result=accepted.json(),
        refund_posts_before_new_decision=posts,
        retry_posts=0,
        refund_objects=1,
        external_movements=len(expected_movements),
        external_gets_after_recovery=restart_gets,
        appointment=p.appointment["appointment_id"],
        allocation=p.appointment["allocation_id"],
        confirmation=p.confirmation,
        new_appointments=0,
        new_confirmations=0,
    )

    expected = (50_000 - refund_amount, 0, refund_amount)
    for snapshot in (immediate, reloaded, after_restart, after_replay):
        assert balance(snapshot[p.receipt]) == expected
    assert first_terminal == immediate_observation
    (stored,) = immediate_observation
    assert stored["status"] == ("DONE" if terminal == "succeeded" else "IGNORED")
    assert str(stored["refund_payment_movement_id"]) == p.receipt
    assert stored["observed_amount_minor"] == 30_000
    assert restart_gets == 0
    assert accepted.status_code == 200, accepted.text
    replay = await request_refund(p, "available-remainder", refund_amount)
    assert replay.status_code == 200 and replay.json() == accepted.json()
    assert len(p.provider.refund_posts) == posts
