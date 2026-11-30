"""Outage recovery and review receipts through PostgreSQL, webhook, worker and owner API."""

import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.auth.crypto import PASSWORD_HASHER
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m7_scheduling_fixtures import ZONE, accept_pair
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    SimulatedCrash,
    checkout_worker,
    open_checkout,
    run_checkout,
)
from m8_payment_obligation_fixtures import hold_work
from test_auth_postgres import login
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_m7_scheduling_intents_postgres import configure_wide
from test_m7_scheduling_owner_day_postgres import shorten_hold_fixture
from test_m8_payment_checkout_postgres import attempts, modify
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    card,
    inbox,
    movements,
    notify,
    placed,
)
from test_m8_payment_reconciliation_postgres import (
    approval_pg as approval_pg,
)
from test_m8_payment_reconciliation_postgres import (
    assessment_pg as assessment_pg,
)
from test_m8_payment_reconciliation_postgres import (
    auth as auth,
)
from test_m8_payment_reconciliation_postgres import (
    db as db,
)
from test_m8_payment_reconciliation_postgres import (
    intake_pg as intake_pg,
)
from test_m8_payment_reconciliation_postgres import (
    payment_webhook as payment_webhook,
)
from test_m8_payment_reconciliation_postgres import (
    portfolio_runtime_pg as portfolio_runtime_pg,
)
from test_m8_payment_reconciliation_postgres import (
    pricing_pg as pricing_pg,
)
from test_m8_payment_reconciliation_postgres import (
    scheduling_pg as scheduling_pg,
)
from test_m8_payment_reconciliation_postgres import (
    search_pg as search_pg,
)
from test_m8_payment_reconciliation_postgres import (
    seeded as seeded,
)
from test_m8_payment_reconciliation_postgres import (
    service_request_pg as service_request_pg,
)
from test_tenancy_postgres import BA, BA2, BB, UB, A, B

pytestmark = pytest.mark.integration


def reviews(workspace=A, business=BA):
    return f"/api/v1/workspaces/{workspace}/businesses/{business}/payment-reconciliation-reviews"


def fresh_worker(h, adapter):
    kernel = MessagingDatabase(h.runtime.engine, environment="TEST")
    return Worker(
        kernel,
        PaymentWire(),
        reconciliation=PaymentReconciliation(kernel, adapter, {SHOP.scope: SHOP}),
    )


async def effects(h):
    return await scalar(
        h,
        """SELECT jsonb_build_object('appointments',(SELECT count(*) FROM app.appointments),
           'messages',(SELECT count(*) FROM app.messages),
           'outbox',(SELECT count(*) FROM app.outbox_events))""",
    )


async def drain_jobs(worker):
    async with asyncio.timeout(8):
        while await worker.run_once():
            pass


async def drain_dialogue(h):
    await drain_jobs(Worker(h.kernel, PaymentWire()))


async def age_notification(h, payment_id, *, stranded=False):
    await modify(
        h,
        """UPDATE platform.payment_reconciliation_inbox
           SET notified_at=clock_timestamp()-interval '25 hours',
               available_at=clock_timestamp()-interval '25 hours',
               deadline=clock_timestamp()-interval '1 hour',
               status=:status,reason=:reason
           WHERE object_id=:payment AND status='READY' AND attempts=0""",
        payment=payment_id,
        status="REVIEW" if stranded else "READY",
        reason="GET_UNAVAILABLE" if stranded else None,
    )


async def run_outage(h, auth, webhook, scenario):
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        hold_id = attempt["hold_id"]
        if scenario == "replayed-expired-hold":
            deadline = await shorten_hold_fixture(
                h, SimpleNamespace(hold_id=str(hold_id)), seconds=1
            )
            await scalar(
                h,
                "SELECT pg_sleep(greatest(extract(epoch FROM :deadline - clock_timestamp()),0)+0.02)",
                deadline=deadline,
            )
        await drain_dialogue(h)
        original = await card(auth, work, hold_id)
        baseline = await effects(h)
        payment = provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        await age_notification(h, payment["id"], stranded=scenario == "already-stranded")
        if scenario == "replayed-expired-hold":
            assert await notify(webhook, payment["id"]) == 200
        assert not provider.verified_gets and not await movements(h)
        await h.runtime.engine.dispose()
        workers = [fresh_worker(h, adapter), fresh_worker(h, adapter)]
        await asyncio.gather(*(worker.run_once() for worker in workers))
        # The inbox is aged independently of the hold. Let the calendar
        # consume the verified payment before comparing the replay snapshot.
        await drain_jobs(workers[0])
        first_gets = len(provider.verified_gets)
        first_row = await inbox(h, payment["id"])
        first_view = await card(auth, work, hold_id)

        replay_http = await notify(webhook, payment["id"])
        await h.runtime.engine.dispose()
        restarted = fresh_worker(h, adapter)
        assert not await restarted.run_once()
        final = await card(auth, work, hold_id)
        final_row = await inbox(h, payment["id"])
        assert final_row["id"] == first_row["id"]
        assert final == first_view
        for name in ("hold_id", "expires_at"):
            assert final[name] == original[name]
        assert final["obligation"]["id"] == original["obligation"]["id"]
        now = await effects(h)
        counts = provider.counters(checkout.adapter)
        assert counts["post"] == 1
        review = await auth.client.get(reviews())
        assert review.status_code == 200
        paid_hold_reviews = review.json()["items"]
        if scenario == "replayed-expired-hold":
            (task,) = paid_hold_reviews
            assert (
                task["reason"],
                task["booking_issue"],
                task["hold_id"],
                task["amount_minor"],
            ) == (
                "PAID_HOLD_NOT_CONFIRMED",
                "HOLD_EXPIRED",
                str(hold_id),
                50_000,
            )
        else:
            assert paid_hold_reviews == []
        result = {
            "scenario": scenario,
            "payment": payment["id"],
            "inbox": first_row["id"],
            "hold": hold_id,
            "hold_status": final["hold_status"],
            "deadline": final["expires_at"],
            "obligation": final["obligation"]["id"],
            "received_minor": final["obligation"]["received_minor"],
            "status": final_row["status"],
            "reason": final_row["reason"],
            "attempts": final_row["attempts"],
            "replay_http": replay_http,
            "first_get": first_gets,
            "total_get": len(provider.verified_gets),
            "new_post": counts["post"] - 1,
            "review_rows": int(final_row["status"] == "REVIEW"),
            "paid_hold_reviews": len(paid_hold_reviews),
            "movements": len(await movements(h)),
            "new_appointments": now["appointments"] - baseline["appointments"],
            "new_outbox": now["outbox"] - baseline["outbox"],
            "new_sends": sum(worker.adapter.effects for worker in [*workers, restarted]),
        }
        print("M8.2A-R1", json.dumps(result, default=str), flush=True)
        return result
    finally:
        await adapter.aclose()


@pytest.mark.parametrize(
    "scenario", ["no-new-callback", "replayed-expired-hold", "already-stranded"]
)
async def test_r1_known_payment_first_get_after_25_hours(
    scheduling_pg, auth, payment_webhook, scenario
):
    webhook, _ = payment_webhook
    result = await run_outage(scheduling_pg, auth, webhook, scenario)
    expired = scenario == "replayed-expired-hold"
    expected = {
        "received_minor": 50_000,
        "status": "DONE",
        "reason": None,
        "attempts": 1,
        "replay_http": 200,
        "first_get": 1,
        "total_get": 1,
        "new_post": 0,
        "review_rows": 0,
        "paid_hold_reviews": int(expired),
        "movements": 1,
        "hold_status": "EXPIRED" if expired else "CONFIRMED",
        "new_appointments": int(not expired),
        "new_outbox": int(not expired),
        "new_sends": int(not expired),
    }
    assert {field: result[field] for field in expected} == expected


@pytest.mark.parametrize("stop_point,prior_gets", [("before-get", 0), ("after-get", 1)])
async def test_r2_reclaims_interrupted_verification_after_25_hours(
    scheduling_pg, auth, payment_webhook, monkeypatch, stop_point, prior_gets
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        hold_id = attempt["hold_id"]
        expires_at = await shorten_hold_fixture(h, SimpleNamespace(hold_id=str(hold_id)), seconds=0)
        await drain_dialogue(h)
        baseline = await effects(h)
        initial_posts = provider.counters(checkout.adapter)["post"]
        assert initial_posts == 1
        payment_id = provider.paid()["id"]
        assert await notify(webhook, payment_id) == 200

        interrupted = fresh_worker(h, adapter)
        claim_payment = interrupted.database.claim_payment_reconciliation

        async def stop_after_claim(shops):
            claim = await claim_payment(shops)
            assert claim is not None and claim.object_id == payment_id
            raise SimulatedCrash

        async def stop_before_finish(claim, observation):
            assert claim.object_id == payment_id
            assert observation is not None and observation["status"] == "succeeded"
            raise SimulatedCrash

        # Stop the ordinary worker at the two boundaries around the real adapter GET.
        if stop_point == "before-get":
            monkeypatch.setattr(
                interrupted.database, "claim_payment_reconciliation", stop_after_claim
            )
        else:
            monkeypatch.setattr(
                interrupted.database, "finish_payment_reconciliation", stop_before_finish
            )
        with pytest.raises(SimulatedCrash):
            await interrupted.run_once()
        (lease,) = await query(
            h,
            """SELECT id,attempt_id,status,attempts,lease_token FROM platform.payment_reconciliation_inbox
               WHERE object_id=:payment""",
            payment=payment_id,
        )
        assert (lease["attempt_id"], lease["status"], lease["attempts"]) == (
            attempt["id"],
            "LEASED",
            1,
        )
        assert lease["lease_token"] is not None and await movements(h) == []
        expected_get = ("payments", payment_id)
        assert provider.verified_gets == [expected_get] * prior_gets

        await modify(
            h,
            """UPDATE platform.payment_reconciliation_inbox
               SET notified_at=notified_at-interval '25 hours',
                   available_at=available_at-interval '25 hours',
                   deadline=deadline-interval '25 hours',
                   lease_until=lease_until-interval '25 hours'
               WHERE id=:id""",
            id=lease["id"],
        )
        original = await card(auth, work, hold_id)
        assert original["obligation"]["received_minor"] == 0
        observe = adapter.observe
        stale_finishes = []

        async def check_stale_finish(shop, kind, object_id):
            observation = await observe(shop, kind, object_id)
            assert observation is not None and observation["status"] == "succeeded"
            # Try the old token while the replacement lease still owns the row.
            result = await scalar(
                h,
                "SELECT platform.payment_reconciliation_finish(:id,:lease,CAST(:observation AS jsonb))",
                id=lease["id"],
                lease=lease["lease_token"],
                observation=json.dumps(observation),
            )
            assert result == "STALE" and await movements(h) == []
            stale_finishes.append(result)
            return observation

        monkeypatch.setattr(adapter, "observe", check_stale_finish)
        await h.runtime.engine.dispose()
        workers = [fresh_worker(h, adapter), fresh_worker(h, adapter)]
        await asyncio.gather(*(worker.run_once() for worker in workers))
        await drain_jobs(workers[0])
        recovered_gets = len(provider.verified_gets) - prior_gets
        recovered = await card(auth, work, hold_id)
        first_row = await inbox(h, payment_id)
        receipt_sql = """SELECT id,attempt_id,provider_id,amount_minor,currency,credited
                         FROM app.payment_movements"""
        receipts = await query(h, receipt_sql)

        replay_http = await notify(webhook, payment_id)
        await h.runtime.engine.dispose()
        restarted = fresh_worker(h, adapter)
        assert not await restarted.run_once()
        final = await card(auth, work, hold_id)
        final_row = await inbox(h, payment_id)
        now = await effects(h)
        totals = {
            "prior_get": prior_gets,
            "recovery_get": recovered_gets,
            "total_get": len(provider.verified_gets),
            "replay_restart_get": len(provider.verified_gets) - prior_gets - recovered_gets,
            "movements": len(receipts),
            "received_minor": recovered["obligation"]["received_minor"],
            "post": provider.counters(checkout.adapter)["post"] - initial_posts,
            "appointments": now["appointments"] - baseline["appointments"],
            "messages": now["messages"] - baseline["messages"],
            "outbox": now["outbox"] - baseline["outbox"],
            "sends": sum(worker.adapter.calls for worker in [interrupted, *workers, restarted]),
        }
        print(
            "M8.2A-R2",
            json.dumps(
                dict(
                    totals,
                    stop_point=stop_point,
                    payment=payment_id,
                    movement=receipts[0]["id"] if receipts else None,
                    checkout_attempt=attempt["id"],
                    inbox=first_row["id"],
                    status=first_row["status"],
                    reason=first_row["reason"],
                    attempts=first_row["attempts"],
                    replay_http=replay_http,
                    old_lease_finishes=stale_finishes,
                    hold=final["hold_id"],
                    hold_status=final["hold_status"],
                    expires_at=final["expires_at"],
                    obligation=final["obligation"]["id"],
                ),
                default=str,
            ),
            flush=True,
        )
        assert recovered_gets == 1
        assert stale_finishes == ["STALE"]
        assert provider.verified_gets == [expected_get] * (prior_gets + 1)
        assert all(
            totals[key] == 0 for key in ("post", "appointments", "messages", "outbox", "sends")
        )
        assert (
            first_row["id"],
            first_row["status"],
            first_row["attempts"],
            first_row["reason"],
        ) == (lease["id"], "DONE", 2, None)
        assert replay_http == 200 and final_row == first_row and final == recovered
        assert await query(h, receipt_sql) == receipts
        (movement,) = receipts
        assert (movement["attempt_id"], movement["provider_id"], movement["amount_minor"]) == (
            attempt["id"],
            payment_id,
            50_000,
        )
        assert movement["currency"] == "RUB" and movement["credited"]
        obligation = final["obligation"]
        assert (
            obligation["status"],
            obligation["received_minor"],
            obligation["credited_minor"],
        ) == ("PAID", 50_000, 50_000)
        assert obligation["id"] == original["obligation"]["id"] == str(attempt["obligation_id"])
        assert final["hold_id"] == original["hold_id"] == str(hold_id)
        assert final["hold_status"] == original["hold_status"] == "EXPIRED"
        assert final["expires_at"] == original["expires_at"]
        assert datetime.fromisoformat(final["expires_at"]) == expires_at
        review = await auth.client.get(reviews())
        assert review.status_code == 200
        (task,) = review.json()["items"]
        assert (task["reason"], task["booking_issue"], task["hold_id"], task["amount_minor"]) == (
            "PAID_HOLD_NOT_CONFIRMED",
            "HOLD_EXPIRED",
            str(hold_id),
            50_000,
        )
    finally:
        await adapter.aclose()


async def test_r1_unavailable_shop_still_has_bounded_backoff(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    work, attempt, checkout, adapter = await placed(h, auth, provider)
    try:
        await drain_dialogue(h)
        baseline = await effects(h)
        payment = provider.paid()
        provider.read_failure = 503
        assert await notify(webhook, payment["id"]) == 200
        await age_notification(h, payment["id"])
        worker = fresh_worker(h, adapter)
        for attempt_number, delay in enumerate((10, 20, 40, 80, 160, None), start=1):
            assert await worker.run_once()
            row = await inbox(h, payment["id"])
            assert row["attempts"] == attempt_number
            assert len(provider.verified_gets) == attempt_number
            assert row["reason"] == "GET_UNAVAILABLE"
            if delay is None:
                assert row["status"] == "REVIEW"
            else:
                assert row["status"] == "READY"
                remaining = await scalar(
                    h,
                    """SELECT extract(epoch FROM available_at-clock_timestamp())
                       FROM platform.payment_reconciliation_inbox WHERE id=:id""",
                    id=row["id"],
                )
                assert delay - 3 < remaining <= delay
                assert not await worker.run_once()
                await modify(
                    h,
                    "UPDATE platform.payment_reconciliation_inbox SET available_at=clock_timestamp() WHERE id=:id",
                    id=row["id"],
                )
        assert await notify(webhook, payment["id"]) == 200
        assert not await fresh_worker(h, adapter).run_once()
        view = (await card(auth, work, attempt["hold_id"]))["obligation"]
        assert (view["status"], view["payment_review"], view["received_minor"]) == (
            "REVIEW",
            "GET_UNAVAILABLE",
            0,
        )
        assert not await movements(h)
        assert await effects(h) == baseline
        assert worker.adapter.effects == 0 and provider.counters(checkout.adapter)["post"] == 1
        print(
            "M8.2A-R1",
            json.dumps(
                {
                    "scenario": "bounded-503",
                    "get": len(provider.verified_gets),
                    "new_post": 0,
                    "movements": 0,
                    "review_rows": 1,
                    "new_appointments": 0,
                    "new_sends": 0,
                    "reason": row["reason"],
                }
            ),
            flush=True,
        )
    finally:
        await adapter.aclose()


async def unbound_receipt(h, auth, webhook):
    provider = ReconciliationWire()
    token, left, right = await accept_pair(h, auth)
    assert left.selection.order_id != right.selection.order_id
    await configure_wide(h, auth, token, left)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    checkout, adapter = await checkout_worker(h, provider)
    try:
        holds = []
        for work, at in ((left, "10:00"), (right, "12:00")):
            hold = await hold_work(h, work, day, at, at=at)
            response = await open_checkout(auth, token, work, hold.hold_id, at)
            assert response.status_code == 200, response.text
            queued = next(row for row in await attempts(h) if str(row["hold_id"]) == hold.hold_id)
            assert queued["amount_minor"] == 50_000
            await run_checkout(h, checkout, queued)
            holds.append((work, hold.hold_id))
        # The two known pending checkout objects have their own scheduled lookups.
        await modify(
            h,
            """UPDATE platform.payment_reconciliation_inbox
                          SET available_at=clock_timestamp()+interval '10 minutes'
                          WHERE kind='PAYMENT' AND notified_at IS NULL AND status='READY'""",
        )
        await drain_dialogue(h)
        baseline = await effects(h)
        unbound = str(uuid4())
        provider.objects[unbound] = {
            "id": unbound,
            "status": "succeeded",
            "paid": True,
            "test": True,
            "recipient": {"account_id": SHOP.shop_id},
            "amount": {"value": "500.00", "currency": "RUB"},
        }
        assert await notify(webhook, unbound) == 200
        worker = fresh_worker(h, adapter)
        assert await worker.run_once()
        assert await notify(webhook, unbound) == 200
        await h.runtime.engine.dispose()
        restarted = fresh_worker(h, adapter)
        assert not await restarted.run_once()
        (case,) = await query(
            h,
            """SELECT id,reason,status,attempt_id,observed_amount_minor,observed_currency
               FROM platform.payment_reconciliation_inbox WHERE status='REVIEW'""",
        )
        assert (
            case["reason"],
            case["attempt_id"],
            case["observed_amount_minor"],
            case["observed_currency"],
        ) == (
            "UNBOUND_PAYMENT",
            None,
            50_000,
            "RUB",
        )
        for work, hold_id in holds:
            view = (await card(auth, work, hold_id))["obligation"]
            assert (
                view["amount_minor"],
                view["received_minor"],
                view["credited_minor"],
                view["status"],
            ) == (
                50_000,
                0,
                0,
                "UNPAID",
            )
        owner_api = await auth.client.get(reviews())
        assert len(provider.verified_gets) == 1
        assert not await movements(h) and await effects(h) == baseline
        assert provider.counters(checkout.adapter)["post"] == 2
        assert worker.adapter.effects == restarted.adapter.effects == 0
        print(
            "M8.2A-R1",
            json.dumps(
                {
                    "scenario": "unbound",
                    "payment": unbound,
                    "inbox": case["id"],
                    "review_rows": 1,
                    "amount_minor": case["observed_amount_minor"],
                    "orders": [left.selection.order_id, right.selection.order_id],
                    "credited": [0, 0],
                    "owner_api": owner_api.status_code,
                    "get": len(provider.verified_gets),
                    "initial_post": 2,
                    "new_post": 0,
                    "movements": 0,
                    "new_appointments": 0,
                    "new_sends": 0,
                },
                default=str,
            ),
            flush=True,
        )
        return owner_api, str(case["id"])
    finally:
        await adapter.aclose()


async def test_r1_verified_unbound_payment_visible_in_owned_business_only(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    owner_api, case_id = await unbound_receipt(h, auth, webhook)
    assert owner_api.status_code == 200 and owner_api.headers["cache-control"] == "no-store"
    assert owner_api.json() == {
        "items": [
            {"id": case_id, "amount_minor": 50_000, "currency": "RUB", "reason": "UNBOUND_PAYMENT"}
        ],
        "next_cursor": None,
    }
    empty_page = {"items": [], "next_cursor": None}
    assert (await auth.client.get(reviews(), params={"cursor": case_id})).json() == empty_page
    same_workspace = await auth.client.get(reviews(business=BA2))
    assert same_workspace.status_code == 200 and same_workspace.json() == empty_page
    assert (await auth.client.get(reviews(business=BB))).status_code == 404
    foreign = await auth.client.get(reviews(B, BB))
    assert foreign.status_code == 403

    await modify(
        h,
        "UPDATE platform.workspace_memberships SET role='OWNER' WHERE workspace_id=:ws AND user_account_id=:actor",
        ws=B,
        actor=UB,
    )
    owner_login = "synthetic.reconciliation-peer"
    await modify(
        h,
        """INSERT INTO platform.auth_credentials(user_account_id,login,password_hash)
              VALUES(:actor,:login,:password_hash)""",
        actor=UB,
        login=owner_login,
        password_hash=PASSWORD_HASHER.hash(auth.password.get_secret_value()),
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=auth.app), base_url=auth.client.base_url
        ) as peer:
            assert (await login(auth, client=peer, login_value=owner_login)).status_code == 200
            other_workspace = await peer.get(reviews(B, BB), params={"cursor": case_id})
            assert other_workspace.status_code == 200 and other_workspace.json() == empty_page
            assert (await peer.get(reviews())).status_code == 403
    finally:
        await modify(
            h, "DELETE FROM platform.auth_credentials WHERE user_account_id=:actor", actor=UB
        )
    print("M8.2A-R1 access own=1 peer-business=0 peer-workspace=0 foreign=403", flush=True)
