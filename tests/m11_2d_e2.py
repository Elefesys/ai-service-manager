"""E2, two verified payments on one expired hold with the owner console open."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

import m11_1b_fixtures
import m11_a1
import pytest
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_2a_d1 import PRICE
from m11_2a_d1_fixtures import Wire
from m11_2b_d2 import DEPOSIT, apply_payment, prepare_clients
from m11_2b_d2_fixtures import Model, setup_d2, wait_expiry, wall
from m11_2c_e1 import accept_late_money, assert_late_application, assert_owner, reserve
from m11_2c_e1_fixtures import assert_b_preserved, external, owner_view, state
from m11_2d_e2_fixtures import console, counts_all, owner_data, record, replay, snapshot
from m11_a1 import ZONE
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


async def second_payment(h, s, webhook, worker, a_hold, first):
    original_state, before_calls, totals = await state(h), external(s), await counts_all(h)
    assert totals == {"movements": 2, "checkouts": 2, "manual": 0, "unbound": 0}
    [original] = [row for row in s.shop.objects.values() if row["id"] == a_hold["provider_id"]]
    original_copy = deepcopy(original)
    assert (original["status"], original["paid"], original["test"]) == ("succeeded", True, True)
    captured = datetime.now(UTC)
    assert captured > datetime.fromisoformat(original["captured_at"]) > a_hold["expires_at"]
    payment_id = str(uuid4())
    assert all(row["id"] != payment_id for row in s.shop.objects.values())
    new_payment = deepcopy(original) | {"id": payment_id, "captured_at": captured.isoformat()}
    s.shop.objects[f"e2-{payment_id}"] = new_payment
    snapshot(
        "second_before_webhook",
        original_state,
        before_calls,
        totals,
        first_provider=original["id"],
        first_captured=original["captured_at"],
        provider=payment_id,
        captured=captured,
        db_now=await scalar(h, "SELECT clock_timestamp()"),
    )

    status = await notify(webhook, payment_id)
    notice = dict(await inbox(h, payment_id))
    received, received_calls, received_totals = await state(h), external(s), await counts_all(h)
    snapshot(
        "second_webhook", received, received_calls, received_totals, response=status, inbox=notice
    )
    assert status == 200 and (notice["status"], notice["attempts"]) == ("READY", 0)
    assert received == original_state and received_totals == totals
    same_transport = received_calls == before_calls
    assert same_transport, "Webhook acceptance triggered a provider or Telegram call"

    async with asyncio.timeout(5):
        while s.shop.verified_gets == before_calls["verified_gets"]:
            assert await s.reconciliation.run_once()
    inbox_second = dict(await inbox(h, payment_id))
    verified, verified_calls, verified_totals = await state(h), external(s), await counts_all(h)
    snapshot("second_verified_get", verified, verified_calls, verified_totals, inbox=inbox_second)
    assert (
        inbox_second["id"],
        inbox_second["status"],
        inbox_second["attempts"],
        inbox_second["reason"],
    ) == (notice["id"], "DONE", 1, None)
    assert verified_totals == totals | {"movements": 3}
    assert_b_preserved(original_state, verified)
    assert verified == original_state | {"movements": verified["movements"]}
    expected_calls = before_calls | {
        "verified_gets": before_calls["verified_gets"] + [("payments", payment_id)]
    }
    same_transport = verified_calls == expected_calls
    assert same_transport, "Expected one new verified GET for the new payment ID"
    [movement] = [row for row in verified["movements"] if row["provider_id"] == payment_id]
    binding = (
        "attempt_id",
        "hold_id",
        "obligation_id",
        "order_id",
        "session_id",
        "client_id",
        "conversation_id",
    )
    assert {key: movement[key] for key in binding} == {key: first[key] for key in binding}
    assert (
        movement["kind"],
        movement["amount_minor"],
        movement["currency"],
        movement["credited"],
    ) == ("PAYMENT", DEPOSIT, "RUB", True)
    assert movement["id"] != first["id"]

    await drain(h, worker, before_reminder=True)
    settled, settled_calls, settled_totals = await state(h), external(s), await counts_all(h)
    snapshot(
        "second_processed",
        settled,
        settled_calls,
        settled_totals,
        db_now=await scalar(h, "SELECT clock_timestamp()"),
    )
    assert settled_totals == verified_totals
    assert_b_preserved(verified, settled)
    assert settled == verified | {"fiscal": settled["fiscal"]}
    assert len(settled["fiscal"]) == 3
    assert {row["provider_movement_id"] for row in settled["fiscal"]} == {
        row["id"] for row in settled["movements"]
    }
    assert all(
        (row["kind"], row["status"], row["amount_minor"]) == ("PREPAYMENT", "REQUIRED", DEPOSIT)
        for row in settled["fiscal"]
    )
    same_transport = settled_calls == expected_calls
    assert same_transport, "Processing the second payment triggered an extra external effect"
    assert original == original_copy and len(s.shop.objects) == 3
    return payment_id, movement, settled, settled_calls


def assert_overpayment(before, after, first, second):
    [task] = before["reviews"]["items"]
    [updated] = after["reviews"]["items"]
    assert updated == task | {"amount_minor": 100_000, "overpaid_minor": 50_000}
    payment = before["payment_a"]
    expected_payment = payment | {
        "obligation": payment["obligation"]
        | {
            "received_minor": 100_000,
            "credited_minor": 100_000,
            "overpaid_minor": 50_000,
            "payment_review": "OVERPAYMENT",
        }
    }
    assert after["payment_a"] == expected_payment
    [initial_entry] = before["activity_a"]["entries"]
    entries = after["activity_a"]["entries"]
    assert len(entries) == 2 and initial_entry in entries
    assert {row["id"] for row in entries} == {str(first["id"]), str(second["id"])}
    assert all(
        (row["kind"], row["source"], row["amount_minor"]) == ("PAYMENT", "YOOKASSA", DEPOSIT)
        for row in entries
    )
    assert owner_data(after) == owner_data(before) | {
        "reviews": before["reviews"] | {"items": [updated]},
        "payment_a": expected_payment,
        "activity_a": before["activity_a"] | {"entries": entries},
    }


@pytest.mark.asyncio
async def test_m11_2d_e2(scheduling_pg, auth, monkeypatch):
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
        await wait_expiry(h, a_hold["expires_at"])
        b_offer, b_slot, b_hold = await reserve(h, s, b, 100009, 604)
        assert b_offer.checked_at >= a_hold["expires_at"]
        assert (b_offer.local_date, b_offer.resource_id) == (
            a_offer.local_date,
            a_offer.resource_id,
        )
        assert all(
            b_slot[key] == a_slot[key]
            for key in ("visit_start", "visit_end", "busy_start", "busy_end")
        )
        assert all(
            a_hold[key] != b_hold[key]
            for key in ("hold_id", "allocation_id", "attempt_id", "provider_id")
        )

        webhook, _, visit, _ = await apply_payment(
            h, s, auth, b, b_hold, b_slot, a_hold["provider_id"]
        )
        booked, booked_calls = await state(h), external(s)
        [movement_b] = booked["movements"]
        expired, occupied = booked["allocations"]
        assert (expired["allocation_id"], expired["release_reason"]) == (
            a_hold["allocation_id"],
            "EXPIRED",
        )
        assert expired["released_at"] >= a_hold["expires_at"]
        assert (occupied["allocation_id"], occupied["kind"], occupied["released_at"]) == (
            b_hold["allocation_id"],
            "APPOINTMENT",
            None,
        )
        assert (wall(occupied["busy_start"]), wall(occupied["busy_end"])) == ("15:50", "17:10")
        assert (wall(visit["visit_start"]), wall(visit["visit_end"])) == ("16:00", "17:05")
        [reminder] = booked["reminders"]
        assert (
            reminder["appointment_id"],
            reminder["status"],
            reminder["attempt_count"],
            reminder["message_id"],
        ) == (visit["appointment_id"], "READY", 0, None)
        assert len(wire.accepted) == 7 and not booked["refunds"] and not s.shop.refunds
        assert [(method, path) for method, path, *_ in s.shop.requests] == [
            ("GET", "/v3/payments"),
            ("POST", "/v3/payments"),
            ("POST", "/v3/payments"),
        ]
        snapshot("b_confirmed", booked, booked_calls, await counts_all(h))

        first, checked, first_inbox = await accept_late_money(
            h, s, webhook, a_hold, booked, booked_calls
        )
        await drain(h, a.worker, before_reminder=True)
        first_settled = await state(h)
        late = assert_late_application(first_settled, booked, a_hold, first)
        same_transport = external(s) == checked
        assert same_transport, "Applying the late payment triggered an extra external effect"
        snapshot("first_processed", first_settled, checked, await counts_all(h), inbox=first_inbox)
        day = b_offer.local_date
        initial = await owner_view(s, a, b, a_hold, b_hold, day)
        assert_owner(initial, a, b, a_hold, b_hold, late, visit, first, movement_b)
        record("owner_initial", **initial)
        facts = {
            "workspace": a.selection["workspace_id"],
            "business": a.selection["business_id"],
            "timezone": ZONE.key,
            "day": day,
            "task": late["id"],
            "a": a.selection
            | {
                "hold": a_hold["hold_id"],
                "deadline": initial["payment_a"]["expires_at"],
                "movement": first["id"],
                "obligation": a_hold["obligation_id"],
            },
            "b": b.selection
            | {"appointment": visit["appointment_id"], "obligation": b_hold["obligation_id"]},
        }

        async with console(s.app, auth, facts) as chromium:
            await chromium("initial")
            await replay(h, s, webhook, a, b, (first["provider_id"],), "first_replayed")
            assert owner_data(await owner_view(s, a, b, a_hold, b_hold, day)) == owner_data(initial)
            await chromium("first_replayed")

            provider_id, second, final_state, final_calls = await second_payment(
                h, s, webhook, a.worker, a_hold, first
            )
            overpaid = await owner_view(s, a, b, a_hold, b_hold, day)
            record("owner_overpayment", **overpaid)
            assert_overpayment(initial, overpaid, first, second)
            await chromium("refreshed", second_movement=second["id"])

            await replay(h, s, webhook, a, b, (first["provider_id"], provider_id), "both_replayed")
            assert owner_data(await owner_view(s, a, b, a_hold, b_hold, day)) == owner_data(
                overpaid
            )
            await chromium("reload")
        assert await state(h) == final_state
        same_transport = external(s) == final_calls
        assert same_transport, (
            "Opening or refreshing the owner console triggered an external effect"
        )
