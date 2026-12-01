"""Refund refusal and external pending states through the owner API and worker."""

import asyncio
import json
from contextlib import aclosing

import httpx
import pytest
from asm.client_payments.yookassa import YooKassa
from asm.messaging.database import worker_active
from m8_payment_checkout_fixtures import SHOP
from test_m2_1_postgres import query
from test_m8_manual_payment_api_postgres import proof
from test_m8_payment_checkout_postgres import modify
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import movements, notify
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m8_refund_postgres import (
    activity,
    balance,
    due,
    refund_status,
    refund_worker,
    request_refund,
    verify_visit,
)
from test_m8_refund_postgres import paid_checkout as paid_checkout

pytestmark = pytest.mark.integration


def invalid_request():
    return httpx.Response(
        400,
        json={
            "type": "error",
            "id": "request-invalid-test",
            "code": "invalid_request",
            "description": "Запрос на возврат отклонён",
            "parameter": "amount",
        },
    )


def scripted_refund_adapter(p, *outcomes, for_intent=None, refuse_list=False):
    responses = iter(outcomes)

    async def call(request):
        if request.url.path == "/v3/refunds" and request.method == "POST":
            body = json.loads(request.content)
            if for_intent is not None and body["metadata"]["asm_refund_id"] != for_intent:
                return await p.provider.call(request)
            outcome = next(responses, None)
            if outcome is not None:
                assert not worker_active() and request.url.host == "api.yookassa.ru"
                assert (
                    request.headers["Authorization"]
                    == httpx.BasicAuth(SHOP.shop_id, SHOP.secret)._auth_header
                )
                p.provider.refund_posts.append(
                    (
                        request.headers["Idempotence-Key"],
                        body,
                    )
                )
                if outcome == "invalid-request":
                    return invalid_request()
                if outcome == "http500":
                    return httpx.Response(500)
                assert outcome == "lost"
                raise httpx.ReadTimeout("Simulated lost refund response", request=request)
        if refuse_list and request.url.path == "/v3/refunds" and request.method == "GET":
            return invalid_request()
        return await p.provider.call(request)

    return YooKassa(environment="TEST", transport=httpx.MockTransport(call))


async def snapshot(p, intent):
    receipt, row = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    return row["status"], balance(receipt)


async def verified_refunds(p):
    rows = [row for row in await movements(p.h) if row["kind"] == "REFUND"]
    by_provider_id = {row["provider_id"]: row["amount_minor"] for row in rows}
    assert len(by_provider_id) == len(rows)
    return by_provider_id


async def two_worker_round(p, adapter):
    first = refund_worker(p.h, adapter)
    second = refund_worker(p.h, adapter)
    return await asyncio.gather(first.run_once(), second.run_once())


async def test_first_provider_refusal_releases_reserve_and_preserves_original_decision(
    paid_checkout,
):
    p = paid_checkout
    response = await request_refund(p, "first-provider-refusal", 30_000)
    assert response.status_code == 200, response.text
    intent = response.json()["id"]
    assert await snapshot(p, intent) == ("PENDING", (0, 30_000, 20_000))

    async with aclosing(
        scripted_refund_adapter(p, "invalid-request", "invalid-request", for_intent=intent)
    ) as adapter:
        assert await refund_worker(p.h, adapter).run_once()
        first = await snapshot(p, intent)
        counts = [
            len(p.provider.refund_posts),
            len(p.provider.refunds),
            len(await verified_refunds(p)),
        ]
        replay = await request_refund(p, "first-provider-refusal", 30_000)
        assert replay.status_code == 200 and replay.json() == {"id": intent}
        await due(p.h, intent)
        await p.h.runtime.engine.dispose()
        await two_worker_round(p, adapter)
        await due(p.h, intent, aged=True)
        await p.h.runtime.engine.dispose()
        await two_worker_round(p, adapter)
        after = await snapshot(p, intent)
        after_counts = [
            len(p.provider.refund_posts),
            len(p.provider.refunds),
            len(await verified_refunds(p)),
        ]

        full = await request_refund(p, "new-explicit-full-refund", 50_000)
        new_id = full.json().get("id")
        if new_id is not None:
            assert await refund_worker(p.h, adapter).run_once()
        new_status = await snapshot(p, new_id) if new_id is not None else None

    await verify_visit(p)
    proof(
        "r1-first-provider-refusal",
        receipt=p.receipt,
        payment=p.payment,
        intent=intent,
        first=first,
        first_posts_objects_movements=counts,
        after_25h=after,
        after_25h_posts_objects_movements=after_counts,
        retry_decision=replay.json(),
        new_full_http=full.status_code,
        new_full_body=full.json(),
        new_full_status=new_status,
        refund_posts=len(p.provider.refund_posts),
        refunds=await verified_refunds(p),
        appointment=p.appointment["appointment_id"],
        allocation=p.appointment["allocation_id"],
        prior_confirmation=p.confirmation,
        new_appointments=0,
        new_confirmations=0,
    )
    assert first == after == ("REJECTED", (0, 0, 50_000))
    assert counts == after_counts == [1, 0, 0]
    assert full.status_code == 200 and new_id != intent
    assert new_status == ("SUCCEEDED", (50_000, 0, 0))
    assert len(p.provider.refund_posts) == 2 and len(p.provider.refunds) == 1
    assert await verified_refunds(p) == {next(iter(p.provider.refunds)): 50_000}


@pytest.mark.parametrize("first_outcome", ["http500", "lost"])
async def test_later_refusal_does_not_clear_a_previous_uncertain_send(paid_checkout, first_outcome):
    p = paid_checkout
    response = await request_refund(p, "uncertain-first-attempt", 30_000)
    assert response.status_code == 200, response.text
    intent = response.json()["id"]
    async with aclosing(scripted_refund_adapter(p, first_outcome, "invalid-request")) as adapter:
        assert await refund_worker(p.h, adapter).run_once()
        before = await snapshot(p, intent)
        assert before == ("UNKNOWN", (0, 30_000, 20_000))
        await due(p.h, intent)
        await p.h.runtime.engine.dispose()
        await two_worker_round(p, adapter)
        after = await snapshot(p, intent)
        assert after == before
        assert len(p.provider.refund_posts) == 2
        assert p.provider.refund_posts[0] == p.provider.refund_posts[1]
        await due(p.h, intent, aged=True)
        await p.h.runtime.engine.dispose()
        await two_worker_round(p, adapter)
        assert await snapshot(p, intent) == before
    assert (
        len(p.provider.refund_posts) == 2
        and not p.provider.refunds
        and not await verified_refunds(p)
    )
    assert (await request_refund(p, "uncertain-first-attempt", 30_000)).json() == {"id": intent}
    blocked = await request_refund(p, "must-still-reserve", 50_000)
    assert (blocked.status_code, blocked.json()) == (
        409,
        {"error": {"code": "REFUND_BALANCE_INSUFFICIENT"}},
    )
    await verify_visit(p)
    proof(
        "r1-uncertain-before-later-refusal",
        first_outcome=first_outcome,
        intent=intent,
        after_first=before,
        after_400=after,
        refund_posts=len(p.provider.refund_posts),
        refund_objects=0,
        refund_movements=0,
        appointment=p.appointment["appointment_id"],
    )


async def test_invalid_request_while_reading_does_not_reject_unsubmitted_decision(paid_checkout):
    p = paid_checkout
    response = await request_refund(p, "failed-lookup", 30_000)
    assert response.status_code == 200, response.text
    async with aclosing(scripted_refund_adapter(p, refuse_list=True)) as adapter:
        assert await refund_worker(p.h, adapter).run_once()
    assert await snapshot(p, response.json()["id"]) == ("PENDING", (0, 30_000, 20_000))
    assert not p.provider.refund_posts and not p.provider.refunds and not await verified_refunds(p)
    await verify_visit(p)


@pytest.mark.parametrize("outcome", ["succeeded", "canceled"])
async def test_external_pending_refund_reserves_balance_until_known_terminal_result(
    paid_checkout, outcome
):
    p = paid_checkout
    external = p.provider.record_refund(p.payment, 30_000, status="pending")
    external_id = external["id"]
    proposed = await request_refund(p, "discover-pending", 30_000)
    assert proposed.status_code == 200, proposed.text
    intent = proposed.json()["id"]
    assert await refund_worker(p.h, p.adapter).run_once()
    assert not p.provider.refund_posts

    await p.h.runtime.engine.dispose()
    after_discovery = await snapshot(p, intent)
    entries = (await activity(p.auth, p.work, p.hold))["entries"]
    external_rows = [row for row in entries if row["kind"] == "REFUND" and row["actor_id"] is None]
    second = await request_refund(p, "must-refuse-at-input", 30_000)
    if second.status_code == 200:
        # On the original revision this first rejects at the worker. Record that
        # distinction and advance the baseline scenario to its valid 200 ₽ send.
        assert await refund_worker(p.h, p.adapter).run_once()
    remainder = await request_refund(p, "separate-200", 20_000)
    assert remainder.status_code == 200, remainder.text
    local = remainder.json()["id"]
    assert await refund_worker(p.h, p.adapter).run_once()
    after_local = await snapshot(p, local)
    (local_provider_id,) = set(p.provider.refunds) - {external_id}
    assert len(p.provider.refund_posts) == 1
    await verify_visit(p)

    proof(
        "r1-external-pending",
        phase="before-terminal",
        payment=p.payment,
        receipt=p.receipt,
        discovery_intent=intent,
        external_refund=external_id,
        status_after_preflight=after_discovery,
        external_pending_rows=len(external_rows),
        second_300_http=second.status_code,
        second_300_body=second.json(),
        separate_local_intent=local,
        local_refund=local_provider_id,
        after_local_200=after_local,
        refund_posts=len(p.provider.refund_posts),
        refund_objects=len(p.provider.refunds),
        refund_movements=await verified_refunds(p),
        appointment=p.appointment["appointment_id"],
        allocation=p.appointment["allocation_id"],
        prior_confirmation=p.confirmation,
        new_appointments=0,
        new_confirmations=0,
    )

    assert after_discovery == ("REJECTED", (0, 30_000, 20_000))
    assert (second.status_code, second.json()) == (
        409,
        {"error": {"code": "REFUND_BALANCE_INSUFFICIENT"}},
    )
    assert after_local == ("SUCCEEDED", (20_000, 30_000, 0))

    await modify(
        p.h,
        """UPDATE platform.payment_reconciliation_inbox SET available_at=clock_timestamp()
        WHERE kind='REFUND' AND object_id=:provider_id""",
        provider_id=external_id,
    )
    (observation,) = await query(
        p.h,
        """SELECT id,notified_at,refund_payment_movement_id,observed_amount_minor,shop_id
        FROM platform.payment_reconciliation_inbox
        WHERE kind='REFUND' AND object_id=:provider_id""",
        provider_id=external_id,
    )
    assert (
        observation["notified_at"],
        str(observation["refund_payment_movement_id"]),
        observation["observed_amount_minor"],
        observation["shop_id"],
    ) == (None, p.receipt, 30_000, SHOP.shop_id)
    external_gets = p.provider.verified_gets.count(("refunds", external_id))
    await two_worker_round(p, p.adapter)
    pending_gets = p.provider.verified_gets.count(("refunds", external_id)) - external_gets
    assert pending_gets == 1 and await snapshot(p, local) == after_local
    await modify(
        p.h,
        """UPDATE platform.payment_reconciliation_inbox
        SET available_at=clock_timestamp(), deadline=clock_timestamp()-interval '1 hour', attempts=6
        WHERE id=:id""",
        id=observation["id"],
    )
    external["status"] = outcome
    external_gets = p.provider.verified_gets.count(("refunds", external_id))
    await p.h.runtime.engine.dispose()
    await two_worker_round(p, p.adapter)
    recovery_gets = p.provider.verified_gets.count(("refunds", external_id)) - external_gets
    assert recovery_gets == 1
    final = await snapshot(p, local)
    expected = {local_provider_id: 20_000}
    if outcome == "succeeded":
        expected[external_id] = 30_000
        assert final == ("SUCCEEDED", (50_000, 0, 0))
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
    else:
        assert final == ("SUCCEEDED", (20_000, 0, 30_000))
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
        assert await snapshot(p, local) == final
    # The local completed provider ID is separately observed via the same webhook.
    assert await notify(p.webhook, local_provider_id, "refund.succeeded") == 200
    await p.h.runtime.engine.dispose()
    await two_worker_round(p, p.adapter)
    assert await verified_refunds(p) == expected
    assert await snapshot(p, local) == final
    assert len(p.provider.refund_posts) == 1 and len(p.provider.refunds) == 2
    await verify_visit(p)
    proof(
        "r1-external-pending",
        phase=outcome,
        payment=p.payment,
        external_refund=external_id,
        external_observation=observation["id"],
        local_refund=local_provider_id,
        balance=final[1],
        refund_posts=len(p.provider.refund_posts),
        refund_objects=len(p.provider.refunds),
        refund_movements=await verified_refunds(p),
        pending_gets=pending_gets,
        recovery_gets=recovery_gets,
        recovery_posts=0,
        appointment=p.appointment["appointment_id"],
        allocation=p.appointment["allocation_id"],
        prior_confirmation=p.confirmation,
        new_appointments=0,
        new_confirmations=0,
    )


async def test_local_pending_provider_id_reserves_money_once_when_also_listed(paid_checkout):
    p = paid_checkout
    p.provider.outcome = "pending"
    first = await request_refund(p, "local-pending-300", 30_000)
    assert first.status_code == 200, first.text
    first_id = first.json()["id"]
    assert await refund_worker(p.h, p.adapter).run_once()
    (provider_id,) = p.provider.refunds
    assert await snapshot(p, first_id) == ("PENDING", (0, 30_000, 20_000))
    await modify(
        p.h,
        "UPDATE platform.payment_refund_intents SET available_at=clock_timestamp()+interval '1 hour' WHERE id=:id",
        id=first_id,
    )

    # This independently reads the known 300 ₽ refund from the provider list.
    p.provider.outcome = "succeeded"
    second = await request_refund(p, "separate-local-200", 20_000)
    assert second.status_code == 200, second.text
    second_id = second.json()["id"]
    assert await refund_worker(p.h, p.adapter).run_once()
    assert await snapshot(p, first_id) == ("PENDING", (20_000, 30_000, 0))
    assert await snapshot(p, second_id) == ("SUCCEEDED", (20_000, 30_000, 0))
    assert len(p.provider.refund_posts) == len(p.provider.refunds) == 2
    (second_provider_id,) = set(p.provider.refunds) - {provider_id}

    p.provider.refunds[provider_id]["status"] = "succeeded"
    await due(p.h, first_id)
    await p.h.runtime.engine.dispose()
    await two_worker_round(p, p.adapter)
    assert await snapshot(p, first_id) == ("SUCCEEDED", (50_000, 0, 0))
    assert await notify(p.webhook, provider_id, "refund.succeeded") == 200
    await two_worker_round(p, p.adapter)
    assert await verified_refunds(p) == {provider_id: 30_000, second_provider_id: 20_000}
    assert len(p.provider.refund_posts) == 2
    await verify_visit(p)
    proof(
        "r1-known-local-refund-listed-once",
        intent=first_id,
        provider_refund=provider_id,
        separate_refund=second_provider_id,
        pending_balance=(20_000, 30_000, 0),
        terminal_balance=(50_000, 0, 0),
        refund_posts=len(p.provider.refund_posts),
        refund_objects=len(p.provider.refunds),
        refund_movements=await verified_refunds(p),
        appointment=p.appointment["appointment_id"],
        new_appointments=0,
        new_confirmations=0,
    )
