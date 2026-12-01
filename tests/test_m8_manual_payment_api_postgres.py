"""Manual payment and offline refunds through the owner API and normal worker."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.messaging.worker import Worker
from m7_scheduling_fixtures import ZONE
from m8_payment_checkout_fixtures import PaymentWire, accept_work
from m8_payment_obligation_fixtures import accept_terms, endpoint, fixed_price, hold_work
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m7_scheduling_holds_postgres import command_http, offer
from test_m7_scheduling_owner_day_postgres import shorten_hold_fixture
from test_m7_scheduling_reschedule_postgres import initial_appointment, owner_booking
from test_m8_paid_hold_postgres import assert_booked, job_and_outbox, pair_drain, reviews
from test_m8_payment_checkout_postgres import modify
from test_m8_payment_obligation_postgres import forbidden
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import card
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_tenancy_postgres import BA, BA2, BB, UA, A, B

pytestmark = pytest.mark.integration


def activity_url(work, hold_id):
    url, params = endpoint(work, hold_id)
    return url.removesuffix("payment-obligation") + "payment-activity?" + urlencode(params)


async def payment_command(auth, token, work, hold_id, action, key, **body):
    url, params = endpoint(work, hold_id)
    return await command_http(
        auth, token, url.removesuffix("payment-obligation") + action, key, params | body
    )


async def command_id(*args, **body):
    response = await payment_command(*args, **body)
    assert response.status_code == 200, response.text
    return response.json()["id"]


@pytest.fixture
def provider_calls(monkeypatch):
    calls = []
    monkeypatch.setenv("ASM_YOOKASSA_ISSUE_LINKS", "false")

    async def external_http(_transport, request):
        calls.append(request.method)
        raise AssertionError("Manual payment made an external HTTP request")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", external_http)
    return calls


def proof(case, **fields):
    print(
        "M8.2C", json.dumps({"case": case, **fields}, default=str, ensure_ascii=False), flush=True
    )


async def hold_at_four(h, auth, token, work, day, key="initial"):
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
    return await hold_work(h, work, day, key, at="16:00")


@pytest.mark.parametrize("method", ["CASH", "TRANSFER"], ids=["cash", "transfer"])
async def test_manual_payment_keeps_one_visit_through_correction_and_offline_refund(
    scheduling_pg, auth, provider_calls, method
):
    h = scheduling_pg
    token, work = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_at_four(h, auth, token, work, day)
    assert (await card(auth, work, hold.hold_id))["obligation"] is None
    assert await owner_get(auth, activity_url(work, hold.hold_id)) == {
        "online_payment_uncertain": False,
        "entries": [],
    }
    receipt = {
        "method": method,
        "amount_minor": 50_000,
        "reason": "Владелец подтвердил фактическое получение",
        "acknowledge_online_risk": False,
    }
    before = datetime.now(UTC)
    submit = (auth, token, work, hold.hold_id, "payment-receipts", "manual-first")
    payment_id = await command_id(*submit, **receipt)
    assert await command_id(*submit, **receipt) == payment_id
    forbidden(
        await payment_command(*submit, **(receipt | {"amount_minor": 30_000})),
        409,
        "IDEMPOTENCY_KEY_CONFLICT",
    )
    permits = await pair_drain(h, Worker(h.kernel, PaymentWire()))
    visit = await assert_booked(auth, work, hold, day)
    assert len(permits) == 1
    assert len(await job_and_outbox(h)) == 1

    reloaded = await owner_get(auth, activity_url(work, hold.hold_id))
    (original,) = reloaded["entries"]
    assert not reloaded["online_payment_uncertain"]
    assert (original["id"], original["kind"], original["source"], original["method"]) == (
        payment_id,
        "PAYMENT",
        "MANUAL",
        method,
    )
    assert (
        original["amount_minor"],
        original["actor_id"],
        original["reason"],
        original["status"],
    ) == (
        50_000,
        str(UA),
        receipt["reason"],
        "RECORDED",
    )
    assert before <= datetime.fromisoformat(original["recorded_at"]) <= datetime.now(UTC)
    totals = (await card(auth, work, hold.hold_id))["obligation"]
    assert totals["received_minor"] == 50_000

    effective_minor, refund_minor, correction_id = 50_000, 50_000, None
    if method == "CASH":
        correction_id = await command_id(
            auth,
            token,
            work,
            hold.hold_id,
            "payment-corrections",
            "manual-correction",
            payment_id=payment_id,
            amount_minor=20_000,
            reason="По ошибке указал 500 ₽ вместо 300 ₽",
        )
        entries = (await owner_get(auth, activity_url(work, hold.hold_id)))["entries"]
        rows = {row["id"]: row for row in entries}
        deduction = rows[correction_id]
        assert (deduction["kind"], deduction["amount_minor"], deduction["payment_id"]) == (
            "CORRECTION",
            -20_000,
            payment_id,
        )
        assert deduction["actor_id"] == str(UA) and deduction["reason"]
        assert deduction["refunded_minor"] is None and deduction["reserved_minor"] is None
        assert rows[payment_id]["amount_minor"] == 50_000
        effective_minor, refund_minor = 30_000, 20_000
        assert (await card(auth, work, hold.hold_id))["obligation"][
            "received_minor"
        ] == effective_minor

    refund = {
        "payment_id": payment_id,
        "amount_minor": refund_minor,
        "reason": "Владелец подтвердил фактический возврат клиенту",
        "confirm_offline": True,
    }
    refund_args = (auth, token, work, hold.hold_id, "payment-refunds")
    forbidden(
        await payment_command(
            *refund_args, "no-offline-proof", **(refund | {"confirm_offline": False})
        ),
        409,
        "REFUND_CONFIRMATION_REQUIRED",
    )
    refund_id = await command_id(*refund_args, "manual-refund", **refund)
    assert await command_id(*refund_args, "manual-refund", **refund) == refund_id
    balance = effective_minor - refund_minor
    forbidden(
        await payment_command(
            *refund_args, "above-balance", **(refund | {"amount_minor": balance + 1})
        ),
        409,
        "REFUND_BALANCE_INSUFFICIENT",
    )
    assert await pair_drain(h, Worker(h.kernel, PaymentWire())) == []
    await h.runtime.engine.dispose()
    saved = (await owner_get(auth, activity_url(work, hold.hold_id)))["entries"]
    rows = {row["id"]: row for row in saved}
    receipt_after = rows[payment_id]
    assert len(rows) == (3 if correction_id else 2)
    assert receipt_after == original | {
        "refunded_minor": refund_minor,
        "reserved_minor": 0,
        "available_minor": balance,
    }
    refund_after = rows[refund_id]
    assert (refund_after["kind"], refund_after["status"], refund_after["source"]) == (
        "REFUND",
        "RECORDED",
        "MANUAL",
    )
    assert (refund_after["amount_minor"], refund_after["payment_id"], refund_after["actor_id"]) == (
        refund_minor,
        payment_id,
        str(UA),
    )
    assert refund_after["refunded_minor"] is None and refund_after["reserved_minor"] is None
    assert (await owner_booking(auth, work))["booking"] == visit
    assert len(await job_and_outbox(h)) == 1
    assert await scalar(h, "SELECT count(*) FROM app.appointments") == 1
    assert await scalar(h, "SELECT count(*) FROM app.payment_checkout_attempts") == 0
    assert not provider_calls
    proof(
        "manual-payment-and-offline-refund",
        method=method,
        payment=payment_id,
        correction=correction_id,
        refund=refund_id,
        manual_amount_minor=original["amount_minor"],
        corrected_minor=effective_minor,
        refunded_minor=refund_minor,
        reserved_minor=0,
        available_minor=balance,
        hold=hold.hold_id,
        allocation=hold.allocation_id,
        appointment=visit["appointment_id"],
        confirmation_count=len(permits),
        provider_calls=len(provider_calls),
    )


async def test_manual_payment_requires_current_owner_and_exact_hold_scope(scheduling_pg, auth):
    h = scheduling_pg
    token, work = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_work(h, work, day)
    url, refs = endpoint(work, hold.hold_id)
    path = url.removesuffix("payment-obligation") + "payment-receipts"
    body = refs | {
        "method": "TRANSFER",
        "amount_minor": 50_000,
        "reason": "Перевод подтверждён владельцем",
        "acknowledge_online_risk": False,
    }
    no_csrf = await auth.client.post(
        path, headers={"Origin": token["Origin"], "Idempotency-Key": "no-csrf"}, json=body
    )
    forbidden(no_csrf, 403, "CSRF_REJECTED")
    forbidden(await auth.client.post(path, headers=token, json=body), 422, "INVALID_INPUT")
    for invalid in (
        {"actor_id": str(UA)},
        {"source": "YOOKASSA"},
        {"method": "SCREENSHOT"},
        {"amount_minor": True},
        {"reason": "   "},
    ):
        forbidden(
            await command_http(auth, token, path, "invalid", body | invalid), 422, "INVALID_INPUT"
        )
    for url, status, error in (
        (path.replace(f"/businesses/{BA}/", f"/businesses/{BA2}/"), 404, "NOT_FOUND"),
        (path.replace(f"/{A}/businesses/{BA}/", f"/{B}/businesses/{BB}/"), 403, "ACCESS_DENIED"),
    ):
        forbidden(await command_http(auth, token, url, "wrong-scope", body), status, error)

    role_sql = """UPDATE platform.workspace_memberships SET role=:role
                  WHERE (workspace_id,user_account_id)=(:workspace,:actor)"""
    for role in ("ADMIN", "PROVIDER"):
        await modify(h, role_sql, role=role, workspace=A, actor=UA)
        try:
            forbidden(await auth.client.get(activity_url(work, hold.hold_id)), 403, "ACCESS_DENIED")
            for action in ("payment-receipts", "payment-corrections", "payment-refunds"):
                details = {"amount_minor": 50_000, "reason": "Проверка полномочий"}
                if action == "payment-receipts":
                    details.update(method="CASH", acknowledge_online_risk=False)
                else:
                    details["payment_id"] = str(uuid4())
                    if action == "payment-refunds":
                        details["confirm_offline"] = True
                failed = await payment_command(
                    auth, token, work, hold.hold_id, action, "revoked", **details
                )
                forbidden(failed, 403, "ACCESS_DENIED")
        finally:
            await modify(h, role_sql, role="OWNER", workspace=A, actor=UA)
    assert (await owner_get(auth, activity_url(work, hold.hold_id)))["entries"] == []
    assert (await card(auth, work, hold.hold_id))["obligation"] is None
    assert await scalar(h, "SELECT count(*) FROM app.appointments") == 0


async def test_late_manual_payment_keeps_b_booking_and_none_money_empty(
    scheduling_pg, auth, provider_calls
):
    h = scheduling_pg
    token, a = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_at_four(h, auth, token, a, day, "hold-a")
    b = await accept_terms(h, auth, token, "NONE", fixed_price(400_000))
    deadline = await shorten_hold_fixture(h, hold, seconds=-0.001)
    offered = await offer(h, b, day, "other-client-offer")
    appointment, _ = await initial_appointment(h, b, offered, "16:00", "other-client-choice")
    b_before = await owner_booking(auth, b)
    b_activity = await owner_get(auth, activity_url(b, appointment.hold_id))
    assert b_activity == {"online_payment_uncertain": False, "entries": []}

    late = (auth, token, a, hold.hold_id, "payment-receipts", "late-transfer")
    receipt = {
        "method": "TRANSFER",
        "amount_minor": 50_000,
        "reason": "Перевод получен после истечения",
        "acknowledge_online_risk": False,
    }
    payment_id = await command_id(*late, **receipt)
    assert await pair_drain(h, Worker(h.kernel, PaymentWire())) == []
    (review,) = (await reviews(auth, a))["items"]
    assert (review["hold_id"], review["booking_issue"], review["amount_minor"]) == (
        hold.hold_id,
        "HOLD_EXPIRED",
        50_000,
    )
    view = await card(auth, a, hold.hold_id)
    assert (
        view["hold_status"] == "EXPIRED" and datetime.fromisoformat(view["expires_at"]) == deadline
    )
    assert view["obligation"]["received_minor"] == 50_000
    assert await command_id(*late, **receipt) == payment_id
    assert await pair_drain(h, Worker(h.kernel, PaymentWire())) == []
    assert (await reviews(auth, a))["items"] == [review]
    assert await owner_booking(auth, b) == b_before
    assert await owner_get(auth, activity_url(b, appointment.hold_id)) == b_activity
    assert (await card(auth, b, appointment.hold_id))["obligation"] is None
    assert await job_and_outbox(h) == []
    assert await scalar(h, "SELECT count(*) FROM app.appointments") == 1
    assert not provider_calls
    proof(
        "late-manual-payment",
        payment=payment_id,
        hold=hold.hold_id,
        review=review["id"],
        b_appointment=appointment.appointment_id,
        b_allocation=appointment.allocation_id,
        a_received_minor=view["obligation"]["received_minor"],
        a_appointments=0,
        a_confirmations=0,
        b_money_rows=0,
        provider_calls=len(provider_calls),
    )
