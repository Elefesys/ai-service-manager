"""M8.3 P7 through PostgreSQL, the owner API and normal workers."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pytest
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m7_scheduling_fixtures import ZONE, retire_fixture_work_dispatches
from m8_fiscal_fixtures import issue_fiscal_evidence, seed_fiscal_profile
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    accept_work,
    checkout_worker,
    open_checkout,
    run_checkout,
)
from m8_payment_obligation_fixtures import accept_terms, endpoint, fixed_price, hold_work
from m8_refund_fixtures import RefundWire
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_auth_postgres import browser
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m7_scheduling_holds_postgres import offer, owner_get
from test_m7_scheduling_reschedule_postgres import initial_appointment, owner_booking
from test_m8_manual_payment_api_postgres import command_id, hold_at_four
from test_m8_manual_payment_api_postgres import provider_calls as provider_calls
from test_m8_paid_hold_postgres import assert_booked, pair_drain, start_checkout
from test_m8_payment_checkout_postgres import attempts, modify
from test_m8_payment_reconciliation_postgres import notify
from test_m8_payment_reconciliation_r1_postgres import effects
from test_m8_refund_postgres import (
    activity,
    balance,
    finish_acceptance_turn,
    refund_status,
    refund_worker,
    request_refund,
    verify_visit,
)
from test_m8_refund_postgres import approval_pg as approval_pg
from test_m8_refund_postgres import assessment_pg as assessment_pg
from test_m8_refund_postgres import auth as auth
from test_m8_refund_postgres import db as db
from test_m8_refund_postgres import intake_pg as intake_pg
from test_m8_refund_postgres import paid_checkout as paid_checkout
from test_m8_refund_postgres import payment_webhook as payment_webhook
from test_m8_refund_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_refund_postgres import pricing_pg as pricing_pg
from test_m8_refund_postgres import scheduling_pg as scheduling_pg
from test_m8_refund_postgres import search_pg as search_pg
from test_m8_refund_postgres import seeded as seeded
from test_m8_refund_postgres import service_request_pg as service_request_pg
from test_tenancy_postgres import UA

pytestmark = pytest.mark.integration


async def receipt_view(auth, work, hold):
    path, refs = endpoint(work, hold.hold_id)
    return await owner_get(
        auth, path.removesuffix("payment-obligation") + "fiscal-receipts?" + urlencode(refs)
    )


async def tasks(auth, work):
    selection = work.selection
    return (
        await owner_get(
            auth,
            f"/api/v1/workspaces/{selection.workspace_id}/businesses/{selection.business_id}/fiscal-receipt-tasks",
        )
    )["items"]


async def fiscal_command(auth, token, work, hold, receipt, key, action, **data):
    path, refs = endpoint(work, hold.hold_id)
    response = await auth.client.post(
        path.removesuffix("payment-obligation") + f"fiscal-receipts/{receipt}",
        json=refs | {"action": action} | data,
        headers=token | {"Idempotency-Key": key},
    )
    assert response.status_code == 200, response.json().get("error")
    return response.json()["id"]


async def cash(auth, token, work, hold, key):
    return await command_id(
        auth,
        token,
        work,
        hold.hold_id,
        "payment-receipts",
        key,
        method="CASH",
        amount_minor=50_000,
        reason="Синтетическое поступление",
        acknowledge_online_risk=False,
    )


async def offline_refund(auth, token, work, hold, payment, key):
    return await command_id(
        auth,
        token,
        work,
        hold.hold_id,
        "payment-refunds",
        key,
        payment_id=payment,
        amount_minor=30_000,
        reason="Синтетический возврат",
        confirm_offline=True,
    )


async def restart_workers(h, adapter=None):
    engines = [
        create_async_engine(h.runtime.engine.url, poolclass=NullPool, hide_parameters=True)
        for _ in range(2)
    ]
    try:
        kernels = [MessagingDatabase(engine, environment="TEST") for engine in engines]
        workers = [
            Worker(
                kernel,
                PaymentWire(),
                fiscal_receipts=True,
                reconciliation=PaymentReconciliation(kernel, adapter, {SHOP.scope: SHOP})
                if adapter is not None
                else None,
            )
            for kernel in kernels
        ]
        return await asyncio.gather(*(worker.run_once() for worker in workers))
    finally:
        for engine in engines:
            await engine.dispose()


def report(case, **evidence):
    print("M8.3 P7", json.dumps({"case": case, **evidence}, default=str, ensure_ascii=False))


def checkout_posts(provider):
    return sum(method == "POST" for method, *_ in provider.requests)


async def test_manual_receipts_recover_and_preserve_money_and_visit(
    scheduling_pg, auth, provider_calls
):
    h = scheduling_pg
    profile = await seed_fiscal_profile(h)
    token, work = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_at_four(h, auth, token, work, day)
    assert (await receipt_view(auth, work, hold))["items"] == []

    await finish_acceptance_turn(h, work)
    payment = await cash(auth, token, work, hold, "p7-first-cash")
    assert await cash(auth, token, work, hold, "p7-first-cash") == payment
    assert (await receipt_view(auth, work, hold))["items"] == []
    assert len(await pair_drain(h, Worker(h.kernel, PaymentWire()))) == 1
    visit = await assert_booked(auth, work, hold, day)
    # Money and the visit were committed while no fiscal worker was running.
    before_fiscal = await effects(h)
    assert any(await restart_workers(h))
    state = await receipt_view(auth, work, hold)
    (first,) = state["items"]
    first_id = first["id"]
    assert state["live_ready"] is False
    assert (first["kind"], first["amount_minor"], first["status"], first["source_movement_id"]) == (
        "PREPAYMENT",
        50_000,
        "REQUIRED",
        payment,
    )
    assert first["profile_version_id"] == str(profile) and first["responsible_id"] == str(UA)
    (monetary,) = (await activity(auth, work, hold))["entries"]
    assert datetime.fromisoformat(first["due_at"]) - datetime.fromisoformat(
        monetary["recorded_at"]
    ) == timedelta(hours=1)
    assert [task["id"] for task in await tasks(auth, work)] == [first_id]

    submit = (auth, token, work, hold, first_id)
    await fiscal_command(*submit, "p7-wait", "WAIT")
    assert (await receipt_view(auth, work, hold))["items"][0]["status"] == "WAITING"
    await modify(
        h,
        """UPDATE platform.fiscal_receipt_obligations SET due_at=source_at+interval '1 millisecond'
        WHERE id=:id AND source_at+interval '1 millisecond'<clock_timestamp()""",
        id=first_id,
    )
    await fiscal_command(*submit, "p7-error", "FAIL", error_code="TEST_PROCEDURE_FAILED")
    (failed,) = await tasks(auth, work)
    assert failed["id"] == first_id and failed["status"] == "FAILED" and failed["overdue"]
    assert failed["error_code"] == "TEST_PROCEDURE_FAILED"
    assert (await owner_booking(auth, work))["booking"] == visit
    assert await effects(h) == before_fiscal

    registration = await issue_fiscal_evidence(h, first_id, "REGISTRATION")
    assert (
        await fiscal_command(*submit, "p7-register", "REGISTER", evidence_token=registration)
        == first_id
    )
    async with browser(auth.settings) as (app, client):
        client.cookies.update(auth.client.cookies)
        (saved,) = (await receipt_view(replace(auth, app=app, client=client), work, hold))["items"]
    assert saved["id"] == first_id and saved["status"] == "REGISTERED"
    assert saved["registered_by"] == str(UA) and saved["registered_at"]
    assert saved["delivered_at"] is None
    assert [task["id"] for task in await tasks(auth, work)] == [first_id]
    delivery = await issue_fiscal_evidence(h, first_id, "DELIVERY")
    for _ in range(2):
        assert (
            await fiscal_command(*submit, "p7-delivery", "DELIVER", evidence_token=delivery)
            == first_id
        )
    assert await tasks(auth, work) == []

    refund = await offline_refund(auth, token, work, hold, payment, "p7-refund")
    assert await offline_refund(auth, token, work, hold, payment, "p7-refund") == refund
    assert any(await restart_workers(h))
    final = {item["kind"]: item for item in (await receipt_view(auth, work, hold))["items"]}
    assert set(final) == {"PREPAYMENT", "REFUND"}
    assert final["PREPAYMENT"]["status"] == "DELIVERED"
    second = final["REFUND"]
    assert (
        second["amount_minor"],
        second["source_movement_id"],
        second["related_movement_id"],
    ) == (30_000, refund, payment)
    assert second["related_receipt_id"] == first_id
    balances = {row["id"]: row for row in (await activity(auth, work, hold))["entries"]}
    assert balances[payment]["amount_minor"] == 50_000
    assert balance(balances[payment]) == (30_000, 0, 20_000)
    assert datetime.fromisoformat(second["due_at"]) == (
        datetime.fromisoformat(balances[refund]["recorded_at"]) + timedelta(minutes=30)
    )
    await restart_workers(h)
    assert {item["kind"]: item for item in (await receipt_view(auth, work, hold))["items"]} == final

    offset = await fiscal_command(*submit, "p7-service", "SERVICE_PERFORMED")
    assert await fiscal_command(*submit, "p7-service-again", "SERVICE_PERFORMED") == offset
    correction = await command_id(
        auth,
        token,
        work,
        hold.hold_id,
        "payment-corrections",
        "p7-correction",
        payment_id=payment,
        amount_minor=10_000,
        reason="Синтетическая коррекция",
    )
    assert any(await restart_workers(h))
    expanded = {item["kind"]: item for item in (await receipt_view(auth, work, hold))["items"]}
    assert expanded["OFFSET"]["id"] == offset and expanded["OFFSET"]["amount_minor"] == 20_000
    assert expanded["OFFSET"]["related_receipt_id"] == first_id
    corrected = expanded["CORRECTION"]
    assert (
        corrected["related_receipt_id"] == first_id
        and corrected["source_movement_id"] == correction
    )
    correction_proof = await issue_fiscal_evidence(h, corrected["id"], "REGISTRATION")
    await fiscal_command(
        auth,
        token,
        work,
        hold,
        corrected["id"],
        "p7-correct-proof",
        "REGISTER",
        evidence_token=correction_proof,
    )
    assert (await owner_booking(auth, work))["booking"] == visit
    assert await effects(h) == before_fiscal and provider_calls == []

    no_deposit = await accept_terms(h, auth, token, "NONE", fixed_price(400_000))
    none, _ = await initial_appointment(
        h, no_deposit, await offer(h, no_deposit, day + timedelta(days=1), "p7-none"), start="16:00"
    )
    assert (await receipt_view(auth, no_deposit, none))["items"] == []
    report(
        "manual",
        profile=profile,
        payment=payment,
        refund=refund,
        receipt=first_id,
        refund_receipt=second["id"],
        offset_receipt=offset,
        correction_receipt=corrected["id"],
        available_minor=20_000,
        appointment=visit["appointment_id"],
        provider_posts=0,
    )


async def test_shop_receipts_survive_webhook_replay_and_new_worker(paid_checkout):
    p = paid_checkout
    await seed_fiscal_profile(p.h, effective_from=datetime(2000, 1, 1, tzinfo=UTC))
    assert any(await restart_workers(p.h))
    (first,) = (await receipt_view(p.auth, p.work, p.hold))["items"]
    assert first["source_movement_id"] == p.receipt and first["amount_minor"] == 50_000
    requested = await request_refund(p, "p7-online-refund", 30_000)
    assert requested.status_code == 200
    assert await refund_worker(p.h, p.adapter).run_once()
    assert len(p.provider.refund_posts) == 1
    (external_id,) = p.provider.refunds
    assert any(await restart_workers(p.h))
    items = (await receipt_view(p.auth, p.work, p.hold))["items"]
    assert len(items) == 2
    _, refund = items
    assert refund["kind"] == "REFUND" and refund["amount_minor"] == 30_000
    assert refund["related_receipt_id"] == first["id"]
    assert [task["id"] for task in await tasks(p.auth, p.work)] == [refund["id"], first["id"]]
    for _ in range(2):
        assert await notify(p.webhook, p.payment) == 200
        assert await notify(p.webhook, external_id, "refund.succeeded") == 200
    await refund_worker(p.h, p.adapter).run_once()
    await restart_workers(p.h)
    assert (await receipt_view(p.auth, p.work, p.hold))["items"] == items
    active = (await activity(p.auth, p.work, p.hold))["entries"]
    assert sorted(row["kind"] for row in active) == ["PAYMENT", "REFUND"]
    assert balance(next(row for row in active if row["kind"] == "PAYMENT")) == (30_000, 0, 20_000)
    assert checkout_posts(p.provider) == len(p.provider.refund_posts) == 1
    await verify_visit(p)
    report(
        "test-shop",
        payment=p.receipt,
        refund=refund["source_movement_id"],
        receipt=first["id"],
        refund_receipt=refund["id"],
        available_minor=20_000,
        appointment=p.appointment["appointment_id"],
        checkout_posts=1,
        refund_posts=1,
        extra_posts=0,
    )


async def test_late_refund_get_keeps_money_and_reviews_execution_time(paid_checkout):
    p = paid_checkout
    profile_a = await seed_fiscal_profile(
        p.h, effective_from=datetime.now(UTC) - timedelta(minutes=5), refund_minutes=1
    )
    assert any(await restart_workers(p.h))
    (advance,) = (await receipt_view(p.auth, p.work, p.hold))["items"]
    p.provider.loss = "timeout"
    request = await request_refund(p, "r2-late-refund", 30_000)
    assert request.status_code == 200
    intent = request.json()["id"]
    assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
    pending_payment, pending = await refund_status(p.auth, p.work, p.hold, p.receipt, intent)
    assert pending["status"] == "UNKNOWN" and balance(pending_payment) == (0, 30_000, 20_000)

    # Switch profiles after the simulator has executed the refund and lost its reply.
    (provider_id,) = p.provider.refunds
    simulator_created_at = datetime.now(UTC)
    p.provider.refunds[provider_id]["created_at"] = simulator_created_at.isoformat()
    await modify(
        p.h,
        """UPDATE platform.payment_refund_intents SET available_at=clock_timestamp()+interval '1 minute'
          WHERE id=:id""",
        id=intent,
    )
    profile_b = await seed_fiscal_profile(
        p.h,
        refund_minutes=120,
        requires_delivery=False,
    )
    assert await notify(p.webhook, provider_id, "refund.succeeded") == 200
    await restart_workers(p.h, p.adapter)
    await restart_workers(p.h)

    advance_after, refund = (await receipt_view(p.auth, p.work, p.hold))["items"]
    assert advance_after == advance
    assert (refund["kind"], refund["amount_minor"], refund["related_receipt_id"]) == (
        "REFUND",
        30_000,
        advance["id"],
    )
    assert refund["related_movement_id"] == p.receipt
    saved_tasks = await tasks(p.auth, p.work)
    (refund_task,) = [t for t in saved_tasks if t["kind"] == "REFUND"]
    assert {k: v for k, v in refund_task.items() if k != "scope"} == refund
    before_replay = await activity(p.auth, p.work, p.hold)
    assert len(before_replay["entries"]) == 2
    active = {entry["kind"]: entry for entry in before_replay["entries"]}
    payment, returned = active["PAYMENT"], active["REFUND"]
    assert payment["amount_minor"] == 50_000 and balance(payment) == (30_000, 0, 20_000)
    assert (returned["id"], returned["status"], returned["amount_minor"]) == (
        intent,
        "SUCCEEDED",
        30_000,
    )
    (movement,) = await query(
        p.h,
        """SELECT id,verified_at FROM app.payment_movements
        WHERE kind='REFUND' AND provider_id=:provider""",
        provider=provider_id,
    )
    assert str(movement["id"]) == refund["source_movement_id"]
    assert (await request_refund(p, "r2-late-refund", 30_000)).json() == {"id": intent}
    for _ in range(2):
        assert await notify(p.webhook, provider_id, "refund.succeeded") == 200
    await restart_workers(p.h, p.adapter)
    assert (await receipt_view(p.auth, p.work, p.hold))["items"] == [advance, refund]
    assert await tasks(p.auth, p.work) == saved_tasks
    assert await activity(p.auth, p.work, p.hold) == before_replay
    await verify_visit(p)
    assert checkout_posts(p.provider) == len(p.provider.refund_posts) == 1
    assert p.provider.verified_gets.count(("refunds", provider_id)) == 1
    report(
        "late-refund",
        profile_a=profile_a,
        profile_b=profile_b,
        profile=refund["profile_version_id"],
        amount_minor=returned["amount_minor"],
        provider_created_at=simulator_created_at,
        verified_at=movement["verified_at"].astimezone(UTC),
        due_at=refund["due_at"],
        status=refund["status"],
        overdue=refund["overdue"],
        requires_delivery=refund["requires_delivery"],
        error_code=refund["error_code"],
        payment=p.receipt,
        refund=movement["id"],
        provider_refund=provider_id,
        intent=intent,
        advance_receipt=advance["id"],
        refund_receipt=refund["id"],
        tasks=len(saved_tasks),
        appointment=p.appointment["appointment_id"],
        allocation=p.hold.allocation_id,
        confirmation=p.confirmation,
        reserved_minor=0,
        available_minor=20_000,
        checkout_posts=1,
        refund_posts=1,
        refund_gets=1,
        extra_posts=0,
    )
    assert (
        refund["status"] == "REVIEW" and refund["error_code"] == "HISTORICAL_OPERATION_TIME_UNKNOWN"
    )
    assert refund["profile_version_id"] is None and refund["due_at"] is None


@pytest.mark.parametrize("switch", ["after_response", "during_request"])
async def test_refund_receipt_uses_initial_success_interval(paid_checkout, monkeypatch, switch):
    p = paid_checkout
    profile_a = await seed_fiscal_profile(
        p.h, effective_from=datetime.now(UTC) - timedelta(minutes=5), refund_minutes=1
    )
    post = p.adapter.refund

    async def switch_profile(_intent):
        await seed_fiscal_profile(p.h, refund_minutes=120, requires_delivery=False)

    async def confirm_then_switch(shop, claim, permit):
        result = await post(shop, claim, permit)
        assert result["status"] == "succeeded"
        await switch_profile(claim.id)
        return result

    if switch == "after_response":
        monkeypatch.setattr(p.adapter, "refund", confirm_then_switch)
    else:
        p.provider.before_refund = switch_profile
    requested = await request_refund(p, "r2-first-post", 30_000)
    assert requested.status_code == 200
    assert await refund_worker(p.h, p.adapter).reconciliation.run_once()
    assert any(await restart_workers(p.h))
    (refund,) = [t for t in await tasks(p.auth, p.work) if t["kind"] == "REFUND"]
    (timing,) = await query(
        p.h,
        """SELECT d.first_request_at,lower(m.refund_succeeded_during) AS earliest,
            upper(m.refund_succeeded_during) AS latest,m.verified_at,r.source_at,
            (SELECT max(effective_from) FROM platform.fiscal_receipt_profiles v
             WHERE (v.workspace_id,v.business_id)=(m.workspace_id,m.business_id)) AS switch_at
          FROM app.payment_movements m JOIN platform.payment_refund_intents d
            ON (d.workspace_id,d.business_id,d.shop_id,d.payment_movement_id,d.provider_id)
              =(m.workspace_id,m.business_id,m.shop_id,m.payment_movement_id,m.provider_id)
          JOIN platform.fiscal_receipt_obligations r
            ON (r.workspace_id,r.business_id,r.provider_movement_id)=(m.workspace_id,m.business_id,m.id)
          WHERE m.id=:refund AND m.kind='REFUND' AND d.id=:intent""",
        refund=refund["source_movement_id"],
        intent=requested.json()["id"],
    )
    assert (
        timing["earliest"] == timing["first_request_at"] < timing["latest"] < timing["verified_at"]
    )
    if switch == "after_response":
        assert timing["latest"] < timing["switch_at"] <= timing["verified_at"]
        assert timing["source_at"] == timing["earliest"]
        assert refund["profile_version_id"] == str(profile_a) and refund["requires_delivery"]
        assert refund["status"] == "REQUIRED" and refund["overdue"] is False
        assert datetime.fromisoformat(refund["due_at"]) == timing["earliest"] + timedelta(minutes=1)
    else:
        assert timing["earliest"] < timing["switch_at"] <= timing["latest"]
        assert timing["source_at"] is None and refund["due_at"] is None
        assert (
            refund["status"] == "REVIEW"
            and refund["error_code"] == "HISTORICAL_OPERATION_TIME_UNKNOWN"
        )
    assert checkout_posts(p.provider) == len(p.provider.refund_posts) == 1
    await verify_visit(p)
    report(
        switch,
        source="first successful POST response",
        earliest=timing["earliest"].astimezone(UTC),
        latest=timing["latest"].astimezone(UTC),
        verified_at=timing["verified_at"].astimezone(UTC),
        switched_at=timing["switch_at"].astimezone(UTC),
        due_at=refund["due_at"],
        status=refund["status"],
        profile_a=profile_a,
        profile=refund["profile_version_id"],
        delivery=refund["requires_delivery"],
        refund=refund["source_movement_id"],
        receipt=refund["id"],
    )


@pytest.mark.parametrize(
    "scenario",
    ["delayed", "timely", "missing", "invalid", "future", "before_checkout", "historical"],
)
async def test_receipt_uses_verified_capture_time(scheduling_pg, auth, payment_webhook, scenario):
    h = scheduling_pg
    webhook, _ = payment_webhook
    effective_a = datetime.now(UTC) - timedelta(minutes=4)
    profile_a = None
    if scenario != "historical":
        profile_a = await seed_fiscal_profile(h, effective_from=effective_a, prepayment_minutes=1)
    provider = RefundWire()
    _, work, hold, day, _, adapter = await start_checkout(h, auth, provider)
    try:
        payment = provider.paid()
        captured_at = datetime.now(UTC)
        profile_b = None
        if scenario == "delayed":
            # Age the checkout and capture together, keeping the real Hold and worker flow.
            captured_at -= timedelta(seconds=62)
            await modify(
                h,
                """UPDATE app.payment_checkout_attempts SET
                created_at=created_at-interval '2 minutes',
                first_request_at=first_request_at-interval '2 minutes'
                WHERE provider_id=:payment""",
                payment=payment["id"],
            )
            profile_b = await seed_fiscal_profile(
                h,
                effective_from=captured_at + timedelta(seconds=1),
                prepayment_minutes=120,
                requires_delivery=False,
            )
        if scenario == "missing":
            del payment["captured_at"]
        else:
            payment["captured_at"] = {
                "invalid": "2026-02-31T12:15:00Z",
                "future": (captured_at + timedelta(hours=1)).isoformat(),
                "before_checkout": (captured_at - timedelta(hours=1)).isoformat(),
            }.get(scenario, captured_at.isoformat().replace("+00:00", "Z"))

        worker = refund_worker(h, adapter)
        if scenario == "historical":
            await retire_fixture_work_dispatches(h, work)
            await _migrate("downgrade", "0042")
            try:
                assert await notify(webhook, payment["id"]) == 200
                assert await worker.run_once()
            finally:
                await _migrate("upgrade", "0060")
            profile_a = await seed_fiscal_profile(
                h, effective_from=effective_a, prepayment_minutes=1
            )
        else:
            assert await notify(webhook, payment["id"]) == 200
        worker.fiscal_receipts = True
        await pair_drain(h, worker)
        visit = await assert_booked(auth, work, hold, day)
        (movement,) = (await activity(auth, work, hold))["entries"]
        (receipt,) = (await receipt_view(auth, work, hold))["items"]
        (task,) = await tasks(auth, work)
        (timing,) = await query(
            h,
            """SELECT verified_at,provider_captured_at
            FROM app.payment_movements WHERE id=:id""",
            id=movement["id"],
        )
        assert timing["verified_at"] == datetime.fromisoformat(movement["recorded_at"])
        assert movement["amount_minor"] == receipt["amount_minor"] == 50_000
        assert movement["id"] == receipt["source_movement_id"]
        assert {k: v for k, v in task.items() if k != "scope"} == receipt
        counters = await effects(h)
        posts_before = checkout_posts(provider) + len(provider.refund_posts)
        assert await notify(webhook, payment["id"]) == 200
        await restart_workers(h, adapter)
        posts_after = checkout_posts(provider) + len(provider.refund_posts)
        assert posts_before == posts_after == 1
        assert provider.verified_gets == [("payments", payment["id"])]
        assert (await activity(auth, work, hold))["entries"] == [movement]
        assert (await receipt_view(auth, work, hold))["items"] == [receipt]
        assert await tasks(auth, work) == [task]
        assert await assert_booked(auth, work, hold, day) == visit
        assert await effects(h) == counters
        report(
            scenario,
            captured_at=payment.get("captured_at"),
            verified_at=movement["recorded_at"],
            stored_captured_at=timing["provider_captured_at"],
            profile_a=profile_a,
            profile_b=profile_b,
            profile=receipt["profile_version_id"],
            due_at=receipt["due_at"],
            overdue=receipt["overdue"],
            requires_delivery=receipt["requires_delivery"],
            error_code=receipt["error_code"],
            amount_minor=movement["amount_minor"],
            movement=movement["id"],
            receipt=receipt["id"],
            tasks=1,
            appointment=visit["appointment_id"],
            appointments=counters["appointments"],
            get=1,
            posts=posts_before,
            extra_posts=0,
        )
        if scenario in ("delayed", "timely"):
            assert timing["provider_captured_at"] == captured_at < timing["verified_at"]
            assert receipt["profile_version_id"] == str(profile_a)
            assert datetime.fromisoformat(receipt["due_at"]) == captured_at + timedelta(minutes=1)
            assert receipt["overdue"] is (scenario == "delayed")
            assert receipt["requires_delivery"] is True
        else:
            assert timing["provider_captured_at"] is None
            assert receipt["status"] == "REVIEW"
            assert receipt["error_code"] == "HISTORICAL_OPERATION_TIME_UNKNOWN"
            assert receipt["profile_version_id"] is None and receipt["due_at"] is None
    finally:
        await adapter.aclose()


async def test_fiscal_gate_blocks_new_posts_and_preserves_known_shop_facts(paid_checkout):
    p = paid_checkout
    h = p.h
    profile = await seed_fiscal_profile(
        h, checkout_details_required=True, refund_details_required=True
    )
    blocked = await receipt_view(p.auth, p.work, p.hold)
    assert (
        blocked["checkout_block_reason"]
        == blocked["refund_block_reason"]
        == "FISCAL_REQUISITE_REQUIRED"
    )
    refused = await request_refund(p, "p7-missing-details", 30_000)
    assert (
        refused.status_code == 409
        and refused.json()["error"]["code"] == "FISCAL_REQUISITE_REQUIRED"
    )
    assert p.provider.refund_posts == []

    work = await accept_terms(
        h, p.auth, p.token, "FIXED_DEPOSIT", fixed_price(400_000), amount=50_000
    )
    date = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=2)
    hold = await hold_work(h, work, date, "p7-fiscal-gate", at="16:00")
    missing = await open_checkout(p.auth, p.token, work, hold.hold_id, "p7-missing")
    assert missing.json() == {"checkout": None, "confirmation_url": None}
    assert checkout_posts(p.provider) == 1 and len(await attempts(h)) == 1
    s = work.selection
    await modify(
        h,
        """INSERT INTO platform.fiscal_receipt_requisites
        (workspace_id,business_id,client_id,profile_id,verified_at)
        VALUES (:workspace,:business,:client,:profile,clock_timestamp())""",
        workspace=s.workspace_id,
        business=s.business_id,
        client=s.client_id,
        profile=profile,
    )
    opened = await open_checkout(p.auth, p.token, work, hold.hold_id, "p7-queued")
    assert opened.json()["checkout"]["status"] == "QUEUED"
    queued = next(row for row in await attempts(h) if str(row["hold_id"]) == hold.hold_id)
    await seed_fiscal_profile(h, status="SUSPENDED")
    worker, adapter = await checkout_worker(h, p.provider)
    try:
        await run_checkout(h, worker, queued)
    finally:
        await adapter.aclose()
    assert checkout_posts(p.provider) == 1 and p.provider.refund_posts == []
    suspended = await receipt_view(p.auth, work, hold)
    assert (
        suspended["checkout_block_reason"]
        == suspended["refund_block_reason"]
        == "FISCAL_PROFILE_ERROR"
    )
    assert suspended["live_ready"] is False
    before = await effects(h)
    external = p.provider.record_refund(p.payment, 30_000)
    assert await notify(p.webhook, external["id"], "refund.succeeded") == 200
    await refund_worker(h, p.adapter).run_once()
    await restart_workers(h)
    (payment,) = [
        row
        for row in (await activity(p.auth, p.work, p.hold))["entries"]
        if row["kind"] == "PAYMENT"
    ]
    assert balance(payment) == (30_000, 0, 20_000)
    assert checkout_posts(p.provider) == 1 and p.provider.refund_posts == []
    assert (await owner_booking(p.auth, p.work))["booking"] == p.appointment
    assert (await effects(h))["appointments"] == before["appointments"]
    report(
        "gated",
        missing_reason="FISCAL_REQUISITE_REQUIRED",
        suspended_reason="FISCAL_PROFILE_ERROR",
        new_checkout_posts=0,
        new_refund_posts=0,
        known_payment=p.receipt,
        available_minor=20_000,
    )


async def test_upgrade_0042_retains_money_and_requires_historical_review(scheduling_pg, auth):
    h = scheduling_pg
    token, work = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_at_four(h, auth, token, work, day)
    await retire_fixture_work_dispatches(h, work)
    await _migrate("downgrade", "0042")
    try:
        payment = await cash(auth, token, work, hold, "p7-old-cash")
        await pair_drain(h, Worker(h.kernel, PaymentWire()))
        visit = await assert_booked(auth, work, hold, day)
        refund = await offline_refund(auth, token, work, hold, payment, "p7-old-refund")
        before = await activity(auth, work, hold)
    finally:
        await _migrate("upgrade", "0060")
    await h.runtime.check()
    await seed_fiscal_profile(h)
    assert any(await restart_workers(h))
    items = (await receipt_view(auth, work, hold))["items"]
    assert [(item["kind"], item["source_movement_id"]) for item in items] == [
        ("PREPAYMENT", payment),
        ("REFUND", refund),
    ]
    assert all(
        item["status"] == "REVIEW" and item["error_code"] == "HISTORICAL_PROFILE_UNKNOWN"
        for item in items
    )
    assert await activity(auth, work, hold) == before
    assert (await owner_booking(auth, work))["booking"] == visit
    await restart_workers(h)
    assert (await receipt_view(auth, work, hold))["items"] == items
    report(
        "0042-to-0048",
        payment=payment,
        refund=refund,
        appointment=visit["appointment_id"],
        receipt_ids=[item["id"] for item in items],
        available_minor=20_000,
    )


async def test_verified_underpayment_has_a_receipt_without_confirming_a_visit(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    await seed_fiscal_profile(h)
    webhook, _ = payment_webhook
    provider = RefundWire()
    _, work, hold, _, _, adapter = await start_checkout(h, auth, provider)
    try:
        payment = provider.paid()
        payment["amount"]["value"] = "300.00"
        assert await notify(webhook, payment["id"]) == 200
        assert await refund_worker(h, adapter).run_once()
        assert any(await restart_workers(h))
        (receipt,) = (await receipt_view(auth, work, hold))["items"]
        (confirmed,) = (await activity(auth, work, hold))["entries"]
        assert receipt["kind"] == "PREPAYMENT" and receipt["amount_minor"] == 30_000
        assert receipt["source_movement_id"] == confirmed["id"]
        assert (await owner_booking(auth, work))["booking"]["outcome"] == "HELD"
        assert (await effects(h))["appointments"] == 0
    finally:
        await adapter.aclose()


async def test_elapsed_appointment_requires_explicit_service_confirmation(paid_checkout):
    p = paid_checkout
    await seed_fiscal_profile(p.h, effective_from=datetime(2000, 1, 1, tzinfo=UTC))
    # Advance the synthetic visit past its end without waiting on the wall clock.
    async with p.h.migrator.begin() as connection:
        await connection.execute(
            text("ALTER TABLE app.appointments DISABLE TRIGGER scheduling_appointment_transition")
        )
        aged = (
            (
                await connection.execute(
                    text("""
                    UPDATE app.appointments
                    SET visit_start=clock_timestamp()-interval '2 hours',
                        visit_end=clock_timestamp()-interval '1 hour',
                        confirmed_at=clock_timestamp()-interval '3 hours'
                    WHERE (workspace_id,business_id,id)=(:workspace,:business,:visit)
                    RETURNING id,visit_end
                """),
                    {
                        "workspace": p.work.selection.workspace_id,
                        "business": p.work.selection.business_id,
                        "visit": p.appointment["appointment_id"],
                    },
                )
            )
            .mappings()
            .one()
        )
        await connection.execute(
            text("ALTER TABLE app.appointments ENABLE TRIGGER scheduling_appointment_transition")
        )
    assert aged["visit_end"] < datetime.now(UTC)
    await restart_workers(p.h)
    await restart_workers(p.h)
    (first,) = (await receipt_view(p.auth, p.work, p.hold))["items"]
    assert first["kind"] == "PREPAYMENT"
    offset = await fiscal_command(
        p.auth, p.token, p.work, p.hold, first["id"], "p7-elapsed-service", "SERVICE_PERFORMED"
    )
    (created,) = [
        item
        for item in (await receipt_view(p.auth, p.work, p.hold))["items"]
        if item["id"] == offset
    ]
    assert created["kind"] == "OFFSET" and created["amount_minor"] == 50_000
    assert await query(
        p.h,
        "SELECT id,visit_end FROM app.appointments WHERE id=:visit",
        visit=p.appointment["appointment_id"],
    ) == [aged]
    assert await effects(p.h) == p.db_effects
