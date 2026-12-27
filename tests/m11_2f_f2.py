"""M11.2F F2: cancel one paid appointment, then run one Owner-approved online refund."""

from contextlib import AsyncExitStack
from datetime import datetime, timedelta

import m11_1b_fixtures
import m11_a1
import pytest
from asm.foundation import Settings
from asm.scheduling.commands import AppointmentChange
from m8_payment_obligation_fixtures import endpoint, fixed_price, terms
from m8_refund_fixtures import RefundWire
from m10_ops_recovery_fixtures import recovery_operator
from m10_platform_ops_fixtures import OPS_PREFIX, browser_session
from m11_1b_fixtures import journey
from m11_2a_d1 import PRICE
from m11_2a_d1_fixtures import Wire
from m11_2b_d2 import DEPOSIT
from m11_2b_d2_fixtures import admit, restart
from m11_2e_f1 import ops_incidents, owner_view, paid_work, times
from m11_2e_f1_fixtures import (
    MorningModel,
    command_receipt,
    process_due_goal,
    setup_morning,
    state,
    transport,
)
from m11_2f_f2_fixtures import clocks, console, payment_view, record, refund_intent, wire_counts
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
from m11_a1_fixtures import counts, drain, reminder_clock
from test_m2_1_postgres import query
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_holds_postgres import command_http
from test_m7_scheduling_owner_day_postgres import day_route
from test_m8_payment_reconciliation_postgres import inbox, notify
from test_m8_refund_postgres import balance
from test_m10_platform_ops_postgres import ORIGIN, login
from test_tenancy_postgres import BA, UA, A

pytestmark = pytest.mark.integration
CANCEL_REASON = "Клиент попросил отменить визит"
REFUND_REASON = "Решение мастера вернуть предоплату"


async def available_at_ten(s, run):
    preview = await owner_get(s.owner, run.work.preview_url(day=run.day))
    assert (
        preview["timezone"] == ZONE.key
        and preview["session_id"] == run.client.selection["session_id"]
    )
    return [window for window in preview["windows"] if times(window, "visit_start") == ("10:00",)]


async def cancelled_view(s, run, cancelled):
    shown = await owner_get(s.owner, run.work.booking_url())
    day = await owner_get(s.owner, day_route(run.day))
    assert day["timezone"] == ZONE.key and day["entries"] == []
    [past] = day["history"]
    [history] = shown["history"]
    assert shown["booking"] == history == past["booking"] == cancelled
    assert past["successor"] is None
    assert (shown["request_id"], shown["order_id"], shown["session_id"]) == tuple(
        run.client.selection[name] for name in ("request_id", "order_id", "session_id")
    )
    assert past["selection"] == {key: run.client.selection[key] for key in past["selection"]}
    return history


async def duplicate_payment(s, run):
    assert await notify(run.webhook, run.checkout["provider_id"]) == 200


async def cancel_only(h, s, run, cancelled, cancel_path, paid):
    record(
        "cancel_response",
        http=cancelled["status"],
        outcome=cancelled["body"].get("outcome"),
        error=cancelled["body"].get("error"),
    )
    assert cancelled["status"] == 200 and cancelled["body"]["outcome"] == "CANCELLED"
    assert cancelled["key"] and cancelled["command"]["reason"] == CANCEL_REASON
    booking = cancelled["body"]["booking"]
    after = await state(h)
    [appointment] = after["appointments"]
    [allocation] = after["allocations"]
    receipt = await command_receipt(h, cancelled["key"])
    assert receipt["action"] == "cancel_appointment"
    assert (
        AppointmentChange.model_validate(receipt["result"]).model_dump(mode="json")
        == cancelled["body"]
    )
    assert booking["cancelled_by"] == str(UA) and booking["cancel_reason"] == CANCEL_REASON
    assert appointment == run.original | {
        "status": "CANCELLED",
        "cancelled_at": datetime.fromisoformat(booking["cancelled_at"]),
        "cancel_reason": CANCEL_REASON,
        "xid": receipt["xid"],
    }
    assert allocation == run.baseline["allocations"][0] | {
        "released_at": appointment["cancelled_at"],
        "release_reason": "RELEASED",
        "xid": receipt["xid"],
    }
    assert receipt["recorded_at"] == appointment["cancelled_at"]
    assert (
        after | {name: run.baseline[name] for name in ("allocations", "appointments")}
        == run.baseline
    )
    assert transport(s) == run.effects and s.shop.refund_posts == [] and s.shop.refund_lists == 0
    assert await payment_view(s, run) == paid
    await cancelled_view(s, run, booking)
    [available] = await available_at_ten(s, run)
    assert times(available, "visit_start", "visit_end", "busy_start", "busy_end") == (
        "10:00",
        "11:05",
        "09:50",
        "11:10",
    )
    record(
        "cancel_committed",
        appointment=appointment,
        allocation=allocation,
        owner=booking["cancelled_by"],
        receipt=receipt,
        availability=available,
        pending_reminder=after["reminders"][0]["id"],
        balance=balance(paid["activity"]["entries"][0]),
        counters=wire_counts(s),
    )

    before_replay = wire_counts(s)
    original_notice = dict(await inbox(h, run.checkout["provider_id"]))
    replay = await command_http(
        s.owner, s.token, cancel_path, cancelled["key"], cancelled["command"]
    )
    assert (replay.status_code, replay.json()) == (200, cancelled["body"])
    await duplicate_payment(s, run)
    async with AsyncExitStack() as stack:
        worker, model = restart(h, s, run.client.worker, stack, "f2-restart-after-cancel")
        recovered = await worker.database.recover_expired()
        jobs = await drain(h, worker, before_reminder=True)
        assert (
            recovered == 0 and not model.requests and all(job["status"] != "DEAD" for job in jobs)
        )
    assert await command_receipt(h, cancelled["key"]) == receipt
    assert await state(h) == after and transport(s) == run.effects
    assert wire_counts(s) == before_replay
    assert await payment_view(s, run) == paid
    assert dict(await inbox(h, run.checkout["provider_id"])) == original_notice
    await cancelled_view(s, run, booking)
    record(
        "cancel_replayed",
        http=replay.status_code,
        recovered=recovered,
        payment_notice=original_notice,
        counters=wire_counts(s),
    )
    return after


async def reserve_refund(h, s, run, requested, refund_path, paid, cancelled):
    record(
        "refund_response",
        http=requested["status"],
        intent=requested["body"].get("id"),
        error=requested["body"].get("error"),
    )
    assert requested["status"] == 200 and requested["key"]
    [original] = paid["activity"]["entries"]
    body = requested["command"]
    assert (body["payment_id"], body["amount_minor"], body["reason"], body["confirm_offline"]) == (
        original["id"],
        DEPOSIT,
        REFUND_REASON,
        False,
    )
    view = await payment_view(s, run)
    payment, entry = view["activity"]["entries"]
    pending = await refund_intent(h)
    assert (
        entry["id"],
        entry["kind"],
        entry["status"],
        entry["payment_id"],
        entry["amount_minor"],
    ) == (
        str(pending["id"]),
        "REFUND",
        "PENDING",
        original["id"],
        DEPOSIT,
    )
    assert requested["body"] == {"id": entry["id"]}
    assert (
        pending["actor_id"],
        pending["payment_movement_id"],
        pending["command_key"],
        pending["reason"],
    ) == (
        UA,
        cancelled["money"]["movements"][0]["id"],
        requested["key"],
        REFUND_REASON,
    )
    assert (pending["status"], pending["attempts"], pending["leased"], pending["authorized"]) == (
        "PENDING",
        0,
        False,
        False,
    )
    assert pending["provider_id"] is pending["first_request_at"] is None
    assert payment == original | {"reserved_minor": DEPOSIT, "available_minor": 0}
    assert (
        view["obligation"]["received_minor"] == DEPOSIT
        and view["obligation"]["refunded_minor"] == 0
    )
    assert view["fiscal"] == paid["fiscal"]
    after = await state(h)
    assert after == cancelled | {"money": cancelled["money"] | {"refunds": [{"id": pending["id"]}]}}
    assert transport(s) == run.effects and s.shop.refund_lists == 0 and s.shop.refund_posts == []
    replay = await command_http(s.owner, s.token, refund_path, requested["key"], body)
    assert (replay.status_code, replay.json()) == (200, requested["body"])
    denied = await command_http(s.owner, s.token, refund_path, "f2-second-while-reserved", body)
    record(
        "reserve",
        intent=entry["id"],
        amount_minor=DEPOSIT,
        balance=balance(payment),
        replay_http=replay.status_code,
        second_http=denied.status_code,
        second_error=denied.json().get("error"),
        counters=wire_counts(s),
    )
    assert (
        denied.status_code == 409
        and denied.json()["error"]["code"] == "REFUND_BALANCE_INSUFFICIENT"
    )
    assert await refund_intent(h) == pending and await state(h) == after
    assert await payment_view(s, run) == view and transport(s) == run.effects
    assert s.shop.refund_posts == [] and s.shop.refund_lists == 0
    return pending, after


async def execute_refund(h, s, run, pending, reserved, paid):
    original_provider_id = run.checkout["provider_id"]
    assert [obj["id"] for obj in s.shop.objects.values()] == [original_provider_id]
    emitted = []

    async def before_post(intent_id):
        begun = await refund_intent(h)
        assert intent_id == str(begun["id"]) == str(pending["id"])
        assert (begun["status"], begun["attempts"], begun["leased"], begun["authorized"]) == (
            "UNKNOWN",
            1,
            True,
            True,
        )
        assert begun["first_request_at"] and begun["provider_id"] is None
        assert await state(h) == reserved
        assert s.shop.verified_gets == [("payments", original_provider_id)] * 2
        assert s.shop.refund_lists == 1 and not s.shop.refund_posts
        emitted.append(begun["first_request_at"])
        record(
            "before_refund_post",
            intent=intent_id,
            admitted_at=begun["first_request_at"],
            counters=wire_counts(s),
        )

    s.shop.before_refund = before_post
    try:
        assert await run.client.worker.reconciliation.run_once()
    finally:
        s.shop.before_refund = None
    [first_request] = emitted
    [(_, request)] = s.shop.refund_posts
    assert request["payment_id"] == original_provider_id and request["amount"] == {
        "value": "500.00",
        "currency": "RUB",
    }
    [external_refund] = s.shop.refunds.values()
    finished = await refund_intent(h)
    assert (finished["id"], finished["provider_id"], finished["status"], finished["leased"]) == (
        pending["id"],
        external_refund["id"],
        "SUCCEEDED",
        False,
    )
    assert finished["first_request_at"] == first_request and finished["attempts"] == 1
    posted = await state(h)
    [movement, returned] = posted["money"]["movements"]
    assert movement == reserved["money"]["movements"][0]
    assert (
        returned["provider_id"],
        returned["amount_minor"],
        returned["kind"],
        returned["credited"],
    ) == (
        external_refund["id"],
        DEPOSIT,
        "REFUND",
        True,
    )
    [link] = await query(
        h,
        "SELECT payment_movement_id,attempt_id,currency FROM app.payment_movements WHERE (workspace_id,id)=(:w,:id)",
        w=A,
        id=returned["id"],
    )
    assert (link["payment_movement_id"], link["attempt_id"], link["currency"]) == (
        movement["id"],
        run.checkout["attempt_id"],
        "RUB",
    )
    assert posted["money"]["fiscal"] == reserved["money"]["fiscal"]
    record(
        "refund_posted",
        intent=finished["id"],
        payment=movement,
        refund=returned,
        inbox=dict(await inbox(h, finished["provider_id"])),
        counters=wire_counts(s),
    )
    await drain(h, run.client.worker, before_reminder=True)
    after = await state(h)
    view = await payment_view(s, run)
    original, row = view["activity"]["entries"]
    first, fiscal_refund = view["fiscal"]
    assert original == paid["activity"]["entries"][0] | {
        "refunded_minor": DEPOSIT,
        "available_minor": 0,
    }
    assert (row["id"], row["status"], row["payment_id"], row["amount_minor"], row["reason"]) == (
        str(finished["id"]),
        "SUCCEEDED",
        str(movement["id"]),
        DEPOSIT,
        REFUND_REASON,
    )
    # Full repayment makes the service offset unavailable. The receipt obligation stays the same.
    assert first == paid["fiscal"][0] | {"can_record_service": False}
    assert fiscal_refund["id"] != first["id"]
    assert tuple(
        fiscal_refund[name]
        for name in (
            "kind",
            "status",
            "amount_minor",
            "source_movement_id",
            "related_movement_id",
            "related_receipt_id",
        )
    ) == (
        "REFUND",
        "REQUIRED",
        DEPOSIT,
        str(returned["id"]),
        str(movement["id"]),
        first["id"],
    )
    assert view["obligation"]["received_minor"] == view["obligation"]["refunded_minor"] == DEPOSIT
    assert view["obligation"]["id"] == run.payment["id"]
    [original_obligation, obligation] = after["money"]["fiscal"]
    assert original_obligation == reserved["money"]["fiscal"][0]
    assert (
        str(obligation["id"]) == fiscal_refund["id"]
        and obligation["provider_movement_id"] == returned["id"]
    )
    expected_money = reserved["money"] | {
        "movements": [movement, returned],
        "fiscal": after["money"]["fiscal"],
    }
    assert after == reserved | {"money": expected_money}
    assert transport(s)["accepted"] == run.effects["accepted"]
    record(
        "refund_confirmed",
        original=original,
        refund=row,
        fiscal=[first, fiscal_refund],
        counters=wire_counts(s),
    )
    return finished, after, view


async def replay_after_refund(h, s, run, cancelled, requested, paths, finished):
    cancel_path, refund_path = paths
    payment_notice = dict(await inbox(h, run.checkout["provider_id"]))
    posted_refund = dict(await inbox(h, finished["provider_id"]))
    assert posted_refund["status"] == "DONE" and posted_refund["notified_at"] is None
    assert await notify(run.webhook, finished["provider_id"], "refund.succeeded") == 200
    notified_refund = dict(await inbox(h, finished["provider_id"]))
    assert notified_refund == posted_refund | {"notified_at": notified_refund["notified_at"]}
    assert notified_refund["notified_at"] is not None
    for path, command in ((cancel_path, cancelled), (refund_path, requested)):
        repeated = await command_http(s.owner, s.token, path, command["key"], command["command"])
        assert (repeated.status_code, repeated.json()) == (200, command["body"])
    await duplicate_payment(s, run)
    assert await notify(run.webhook, finished["provider_id"], "refund.succeeded") == 200
    async with AsyncExitStack() as stack:
        worker, model = restart(h, s, run.client.worker, stack, "f2-restart-after-refund")
        recovered = await worker.database.recover_expired()
        jobs = await drain(h, worker, before_reminder=True)
        assert (
            recovered == 0 and not model.requests and all(job["status"] != "DEAD" for job in jobs)
        )
    assert dict(await inbox(h, run.checkout["provider_id"])) == payment_notice
    assert dict(await inbox(h, finished["provider_id"])) == notified_refund
    record(
        "refund_replayed",
        recovered=recovered,
        refund_inbox=notified_refund,
        payment_inbox=payment_notice,
        counters=wire_counts(s),
    )


async def reminder_due(h, s, run, final, finished, operator):
    [goal] = final["reminders"]
    [route] = final["conversation"]
    before = await clocks(h, "before_due")
    assert before < goal["due_at"] < route["last_client_inbound_at"] + timedelta(hours=24)
    assert goal["job_status"] == "READY" and route["is_enabled"] and route["can_reply"]
    effects = transport(s)
    wire_before = wire_counts(s)
    provider_objects = (run.checkout["provider_id"], finished["provider_id"])
    notices = [dict(await inbox(h, object_id)) for object_id in provider_objects]
    counters = [len(s.wire.reminders)]
    async with (
        AsyncExitStack() as stack,
        reminder_clock(h, goal["due_at"]),
        browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
    ):
        at = await clocks(h, "old_due")
        assert (
            await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        ).status_code == 200
        before_ops = await ops_incidents(ops)
        # The previous AI admission expires overnight. Keep the existing worker for the due
        # job, then use a new admission for the restart, just as in F1.
        calls = await process_due_goal(run.client.worker)
        after = await state(h)
        after_ops = await ops_incidents(ops)
        [skipped] = after["reminders"]
        counters.append(len(s.wire.reminders))
        record(
            "old_due",
            at=at,
            before=goal,
            after=skipped,
            calls=calls,
            ops=[before_ops, after_ops],
            counters=wire_counts(s),
        )
        assert calls == [{"action": "appointment_reminder_probe", "job": str(goal["job_id"])}]
        assert skipped == goal | {
            "skip_reason": "CANCELLED",
            "job_status": "SUCCEEDED",
            "attempt_count": 1,
        }
        assert after == final | {"reminders": [skipped]} and transport(s) == effects
        assert wire_counts(s) == wire_before
        assert before_ops == after_ops == (False, {"count": 0, "items": []})

        before_replay = await counts(h)
        for event in run.events:
            await s.send(event)
        await duplicate_payment(s, run)
        assert await notify(run.webhook, finished["provider_id"], "refund.succeeded") == 200
        start = await admit(h, s, run.client, run.client.worker)
        fresh, bootstrap_model = start()
        assert fresh.ai.settings.session_id != run.client.worker.ai.settings.session_id
        assert fresh.ai.settings.conversation_id == run.client.cid
        worker, model = restart(h, s, fresh, stack, "f2-restart-after-due")
        recovered = await worker.database.recover_expired()
        jobs = await drain(h, worker)
        assert recovered == 0 and not bootstrap_model.requests and not model.requests
        assert all(job["status"] == "SUCCEEDED" for job in jobs)
        assert (
            await counts(h) == before_replay and await state(h) == after and transport(s) == effects
        )
        assert await refund_intent(h) == finished and await ops_incidents(ops) == after_ops
        assert wire_counts(s) == wire_before
        assert [dict(await inbox(h, object_id)) for object_id in provider_objects] == notices
        counters.append(len(s.wire.reminders))
        assert counters == [0, 0, 0]
        record(
            "final",
            counts=await counts(h),
            wire=wire_counts(s),
            reminders=counters,
            dead=0,
            recovered=recovered,
            replayed_events=len(run.events) + 2,
        )


@pytest.mark.asyncio
async def test_m11_2f_f2(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "ReconciliationWire", RefundWire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", setup_morning)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: MorningModel(route, wire.trace))
    await clocks(h, "start")
    async with journey(
        h,
        auth,
        monkeypatch,
        terms("FIXED_DEPOSIT", fixed_price(PRICE), amount=DEPOSIT),
        paid=True,
    ) as s:
        operator = await s.stack.enter_async_context(recovery_operator(h.migrator))
        run = await paid_work(h, s, auth)
        await owner_view(s, run, run.original)
        assert await available_at_ten(s, run) == []
        paid = await payment_view(s, run)
        [original] = paid["activity"]["entries"]
        [advance] = paid["fiscal"]
        assert (
            original["kind"],
            original["source"],
            original["amount_minor"],
            balance(original),
        ) == (
            "PAYMENT",
            "YOOKASSA",
            DEPOSIT,
            (0, 0, DEPOSIT),
        )
        assert advance["source_movement_id"] == original["id"] and advance["kind"] == "PREPAYMENT"
        assert original["id"] == str(run.baseline["money"]["movements"][0]["id"])
        appointment = str(run.original["id"])
        cancel_path = run.work.booking_url().partition("?")[0] + f"/{appointment}/cancel"
        refund_path = (
            endpoint(run.work, run.checkout["hold_id"])[0].removesuffix("payment-obligation")
            + "payment-refunds"
        )
        config = run.client.selection | {
            "workspace": A,
            "business": BA,
            "day": run.day.isoformat(),
            "timezone": ZONE.key,
            "appointment": appointment,
            "obligation": run.payment["id"],
            "payment_id": original["id"],
            "prepayment_receipt": advance["id"],
            "cancel_path": cancel_path,
            "refund_path": refund_path,
            "cancel_reason": CANCEL_REASON,
            "refund_reason": REFUND_REASON,
        }
        record("paid", visit=appointment, payment=original, fiscal=advance, counters=wire_counts(s))
        async with console(s.app, auth, config) as browser:
            await browser("original")
            cancelled = await browser("cancel")
            cancellation = await cancel_only(h, s, run, cancelled, cancel_path, paid)
            requested = await browser("refund")
            pending, reserved = await reserve_refund(
                h, s, run, requested, refund_path, paid, cancellation
            )
            await browser("pending", intent=str(pending["id"]))
            finished, final, receipts = await execute_refund(h, s, run, pending, reserved, paid)
            await replay_after_refund(
                h, s, run, cancelled, requested, (cancel_path, refund_path), finished
            )
            assert await refund_intent(h) == finished and await state(h) == final
            assert await payment_view(s, run) == receipts
            await cancelled_view(s, run, cancelled["body"]["booking"])
            measured = wire_counts(s)
            assert [
                measured[key]
                for key in (
                    "checkout_posts",
                    "refund_posts",
                    "accepted",
                    "confirmations",
                    "reminders",
                )
            ] == [1, 1, 4, 1, 0]
            assert (
                s.shop.refunds[finished["provider_id"]]["payment_id"] == run.checkout["provider_id"]
            )
            return_receipt = receipts["fiscal"][1]
            await browser(
                "returned",
                intent=str(finished["id"]),
                receipt=return_receipt["id"],
                movement=return_receipt["source_movement_id"],
            )
        await reminder_due(h, s, run, final, finished, operator)
