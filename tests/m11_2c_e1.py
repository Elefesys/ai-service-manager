"""E1, with real PostgreSQL expiry and two independently paid orders."""

import asyncio
from contextlib import AsyncExitStack
from datetime import UTC, datetime

import m11_1b_fixtures
import m11_a1
import pytest
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_2a_d1 import PRICE, follow
from m11_2a_d1_fixtures import Wire
from m11_2b_d2 import DEPOSIT, apply_payment, choice, hold, offer, prepare_clients, turn
from m11_2b_d2_fixtures import Model, restart, selection_receipt, setup_d2, wait_expiry, wall
from m11_2c_e1_fixtures import (
    assert_b_preserved,
    browser,
    evidence,
    exact_expiry,
    external,
    owner_view,
    record,
    state,
)
from m11_a1 import LIST_REQUEST, ZONE
from m11_a1 import approval_pg as approval_pg
from m11_a1 import assessment_pg as assessment_pg
from m11_a1 import auth as auth
from m11_a1 import db as db
from m11_a1 import intake_pg as intake_pg
from m11_a1 import portfolio_runtime_pg as portfolio_runtime_pg
from m11_a1 import pricing_pg as pricing_pg
from m11_a1 import scheduling_pg as scheduling_pg
from m11_a1 import search_pg as search_pg
from m11_a1 import seeded as seeded
from m11_a1 import service_request_pg as service_request_pg
from m11_a1_fixtures import drain
from test_m3_1_native_context_postgres import scalar
from test_m8_payment_reconciliation_postgres import inbox, notify

pytestmark = pytest.mark.integration


async def reserve(h, s, client, update, message):
    requested = await turn(h, s, client, follow(client, update, message, LIST_REQUEST))
    delivered = await offer(h, s, client, requested)
    slot = delivered.slots["16:00"]
    picked = await turn(h, s, client, choice(client, slot, update + 1, message + 1))
    await selection_receipt(h, picked)
    checkout = await hold(h, s, client, picked, slot)
    return delivered, slot, checkout


async def accept_late_money(h, s, webhook, a_hold, baseline, transports):
    [b_visit] = baseline["appointments"]
    [provider] = [row for row in s.shop.objects.values() if row["id"] == a_hold["provider_id"]]
    assert (provider["status"], provider["paid"]) == ("pending", False)
    previous = dict(await inbox(h, provider["id"]))
    captured = datetime.now(UTC)
    assert captured > max(a_hold["expires_at"], b_visit["confirmed_at"])
    db_before = await scalar(h, "SELECT clock_timestamp()")
    provider.update(status="succeeded", paid=True, captured_at=captured.isoformat())
    status = await notify(webhook, provider["id"])
    notice = dict(await inbox(h, provider["id"]))
    notified = await state(h)
    evidence(
        "late_webhook",
        notified,
        external(s),
        captured=captured,
        db_before=db_before,
        response=status,
        inbox=notice,
        pending_inbox=previous,
    )
    assert status == 200 and notice["id"] == previous["id"] and notice["status"] == "READY"
    assert notified == baseline and external(s) == transports

    async with asyncio.timeout(5):
        while s.shop.verified_gets == transports["verified_gets"]:
            assert await s.reconciliation.run_once()
    checked = external(s)
    assert checked == transports | {
        "verified_gets": transports["verified_gets"] + [("payments", provider["id"])]
    }
    reconciled = dict(await inbox(h, provider["id"]))
    after_get = await state(h)
    evidence("late_get", after_get, checked, inbox=reconciled, provider_id=provider["id"])
    assert reconciled["id"] == notice["id"]
    assert (reconciled["status"], reconciled["reason"]) == ("DONE", None)
    assert reconciled["attempts"] == notice["attempts"] + 1
    assert_b_preserved(baseline, after_get)
    assert after_get["applications"] == baseline["applications"]
    assert after_get["fiscal"] == baseline["fiscal"]
    assert len(after_get["movements"]) == 2
    [posted] = [row for row in after_get["movements"] if row["provider_id"] == provider["id"]]
    assert (posted["kind"], posted["amount_minor"], posted["currency"], posted["credited"]) == (
        "PAYMENT",
        DEPOSIT,
        "RUB",
        True,
    )
    assert all(
        posted[key] == a_hold[key]
        for key in (
            "attempt_id",
            "hold_id",
            "obligation_id",
            "order_id",
            "session_id",
            "client_id",
            "conversation_id",
        )
    )
    [apply] = [job for job in after_get["jobs"] if job["correlation_id"] == posted["id"]]
    assert (apply["kind"], apply["status"], apply["attempt_count"]) == (
        "APPLY_PAID_HOLD",
        "READY",
        0,
    )
    return posted, checked, reconciled


def assert_late_application(snapshot, baseline, a_hold, movement):
    assert_b_preserved(baseline, snapshot)
    assert len(snapshot["applications"]) == 2
    [result] = [row for row in snapshot["applications"] if row["hold_id"] == a_hold["hold_id"]]
    assert (result["issue"], result["credited_minor"]) == ("HOLD_EXPIRED", DEPOSIT)
    assert (result["appointment_id"], result["message_id"], result["outbox_id"]) == (
        None,
        None,
        None,
    )
    assert (result["attempt_id"], result["obligation_id"]) == (
        a_hold["attempt_id"],
        a_hold["obligation_id"],
    )
    assert len(snapshot["fiscal"]) == 2
    [fiscal] = [row for row in snapshot["fiscal"] if row["provider_movement_id"] == movement["id"]]
    assert (fiscal["kind"], fiscal["status"], fiscal["amount_minor"]) == (
        "PREPAYMENT",
        "REQUIRED",
        DEPOSIT,
    )
    assert fiscal["profile_version_id"] is not None
    [apply] = [job for job in snapshot["jobs"] if job["correlation_id"] == movement["id"]]
    assert (apply["kind"], apply["status"], apply["attempt_count"], apply["error_code"]) == (
        "APPLY_PAID_HOLD",
        "SUCCEEDED",
        1,
        None,
    )
    assert not any(job["status"] == "DEAD" for job in snapshot["jobs"])
    return result


def assert_owner(view, a, b, a_hold, b_hold, late, visit, movement_a, movement_b):
    [task] = view["reviews"]["items"]
    assert {key: value for key, value in task.items() if key != "visit_start"} == {
        "id": str(late["id"]),
        "reason": "PAID_HOLD_NOT_CONFIRMED",
        "booking_issue": "HOLD_EXPIRED",
        "hold_id": str(a_hold["hold_id"]),
        "amount_minor": DEPOSIT,
        "overpaid_minor": 0,
        "currency": "RUB",
        "timezone": ZONE.key,
    }
    old, booked = view["booking_a"], view["booking_b"]
    assert datetime.fromisoformat(task["visit_start"]) == datetime.fromisoformat(old["visit_start"])
    assert (old["outcome"], old["hold_id"], old["allocation_id"]) == (
        "EXPIRED",
        str(a_hold["hold_id"]),
        str(a_hold["allocation_id"]),
    )
    assert (booked["outcome"], booked["appointment_id"], booked["allocation_id"]) == (
        "CONFIRMED",
        str(visit["appointment_id"]),
        str(b_hold["allocation_id"]),
    )
    [review] = view["review_work"]["entries"]
    [calendar] = view["calendar"]["entries"]
    for row, client, booking, kind in (
        (review, a, old, "HOLD"),
        (calendar, b, booked, "APPOINTMENT"),
    ):
        assert row["kind"] == kind and row["booking"] == booking
        assert row["selection"] == {
            key: value
            for key, value in client.selection.items()
            if key not in ("workspace_id", "business_id")
        }
    for side, checkout, move in (("a", a_hold, movement_a), ("b", b_hold, movement_b)):
        payment = view[f"payment_{side}"]
        assert datetime.fromisoformat(payment["expires_at"]) == checkout["expires_at"]
        obligation = payment["obligation"]
        assert obligation["id"] == str(checkout["obligation_id"])
        assert (
            obligation["received_minor"],
            obligation["credited_minor"],
            obligation["overpaid_minor"],
        ) == (DEPOSIT, DEPOSIT, 0)
        [activity] = view[f"activity_{side}"]["entries"]
        assert (activity["id"], activity["kind"], activity["source"], activity["amount_minor"]) == (
            str(move["id"]),
            "PAYMENT",
            "YOOKASSA",
            DEPOSIT,
        )
    assert view["payment_a"]["hold_status"] == "EXPIRED"


@pytest.mark.asyncio
async def test_m11_2c_e1(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", setup_d2)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: Model(route, wire.trace))
    async with journey(
        h, auth, monkeypatch, terms("FIXED_DEPOSIT", fixed_price(PRICE), amount=DEPOSIT), paid=True
    ) as s:
        a, b, _ = await prepare_clients(h, s)
        a_offer, a_slot, a_hold = await reserve(h, s, a, 100007, 504)
        await exact_expiry(h, a_hold)
        await wait_expiry(h, a_hold["expires_at"])
        b_offer, b_slot, b_hold = await reserve(h, s, b, 100009, 604)
        assert (
            b_offer.checked_at >= a_hold["expires_at"] and b_offer.local_date == a_offer.local_date
        )
        assert b_offer.resource_id == a_offer.resource_id
        assert all(
            b_slot[key] == a_slot[key]
            for key in ("visit_start", "visit_end", "busy_start", "busy_end")
        )
        assert (b_slot["code"], b_slot["option_id"]) != (a_slot["code"], a_slot["option_id"])
        assert all(
            a_hold[key] != b_hold[key]
            for key in ("hold_id", "allocation_id", "attempt_id", "provider_id")
        )
        before_payment = await state(h)
        expired, active = before_payment["allocations"]
        assert (expired["allocation_id"], expired["release_reason"]) == (
            a_hold["allocation_id"],
            "EXPIRED",
        )
        assert expired["released_at"] >= a_hold["expires_at"]
        assert (active["allocation_id"], active["kind"], active["released_at"]) == (
            b_hold["allocation_id"],
            "HOLD",
            None,
        )
        assert not before_payment["movements"] and not before_payment["appointments"]
        record("b_held", expired=expired, active=active, checkout=b_hold["attempt_id"])

        webhook, _, visit, _ = await apply_payment(
            h, s, auth, b, b_hold, b_slot, a_hold["provider_id"]
        )
        baseline, transports = await state(h), external(s)
        evidence(
            "b_confirmed", baseline, transports, db_now=await scalar(h, "SELECT clock_timestamp()")
        )
        [booked] = baseline["appointments"]
        [movement_b] = baseline["movements"]
        assert (
            booked["id"] == visit["appointment_id"]
            and movement_b["attempt_id"] == b_hold["attempt_id"]
        )
        assert (wall(booked["visit_start"]), wall(booked["visit_end"])) == ("16:00", "17:05")
        source, occupied = baseline["allocations"]
        assert source == expired and occupied["allocation_id"] == b_hold["allocation_id"]
        assert (
            occupied["kind"],
            occupied["released_at"],
            wall(occupied["busy_start"]),
            wall(occupied["busy_end"]),
        ) == ("APPOINTMENT", None, "15:50", "17:10")
        [reminder] = baseline["reminders"]
        assert (
            reminder["appointment_id"] == booked["id"]
            and reminder["client_id"] == b_hold["client_id"]
        )
        assert (reminder["status"], reminder["attempt_count"], reminder["message_id"]) == (
            "READY",
            0,
            None,
        )
        assert not baseline["refunds"] and not s.shop.refunds
        assert len(wire.accepted) == 7
        assert [(method, path) for method, path, *_ in s.shop.requests] == [
            ("GET", "/v3/payments"),
            ("POST", "/v3/payments"),
            ("POST", "/v3/payments"),
        ]

        movement_a, checked, payment_inbox = await accept_late_money(
            h, s, webhook, a_hold, baseline, transports
        )
        jobs = await drain(h, a.worker, before_reminder=True)
        applied = await state(h)
        evidence(
            "late_applied", applied, external(s), db_now=await scalar(h, "SELECT clock_timestamp()")
        )
        assert external(s) == checked
        late = assert_late_application(applied, baseline, a_hold, movement_a)
        assert {row["id"] for row in applied["movements"]} == {movement_a["id"], movement_b["id"]}
        view = await owner_view(s, a, b, a_hold, b_hold, b_offer.local_date)
        record("owner", **view)
        assert_owner(view, a, b, a_hold, b_hold, late, visit, movement_a, movement_b)

        async with AsyncExitStack() as stack:
            restarted = [
                restart(h, s, client.worker, stack, f"e1-restart-{i}")
                for i, client in enumerate((a, b))
            ]
            assert await notify(webhook, a_hold["provider_id"]) == 200
            for worker, model in restarted:
                assert await worker.database.recover_expired() == 0
                assert await drain(h, worker, before_reminder=True) == jobs
                assert not model.requests
        replayed = await state(h)
        evidence(
            "replayed",
            replayed,
            external(s),
            workers=[worker.worker_id for worker, _ in restarted],
            inbox=dict(await inbox(h, a_hold["provider_id"])),
        )
        assert replayed == applied and external(s) == checked
        assert dict(await inbox(h, a_hold["provider_id"])) == payment_inbox
        after_view = await owner_view(s, a, b, a_hold, b_hold, b_offer.local_date)
        calendar_before = view["calendar"].pop("now")
        calendar_after = after_view["calendar"].pop("now")
        assert datetime.fromisoformat(calendar_after) > datetime.fromisoformat(calendar_before)
        assert after_view == view
        record("owner_replayed", before=calendar_before, after=calendar_after)

        await browser(
            s.app,
            auth,
            {
                "workspace": a.selection["workspace_id"],
                "business": a.selection["business_id"],
                "timezone": ZONE.key,
                "day": b_offer.local_date,
                "task": late["id"],
                "a": a.selection
                | {
                    "hold": a_hold["hold_id"],
                    "deadline": view["payment_a"]["expires_at"],
                    "movement": movement_a["id"],
                    "obligation": a_hold["obligation_id"],
                },
                "b": b.selection
                | {"appointment": visit["appointment_id"], "obligation": b_hold["obligation_id"]},
            },
        )
        assert await state(h) == applied and external(s) == checked
