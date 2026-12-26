"""M11.2E F1: one paid visit, a refused move, a successful replacement and its reminder."""

import asyncio
from contextlib import AsyncExitStack
from datetime import datetime, timedelta
from types import SimpleNamespace

import m11_1b_fixtures
import m11_a1
import pytest
from asm.foundation import Settings
from m7_scheduling_fixtures import Work
from m8_payment_obligation_fixtures import fixed_price, get_path, terms
from m10_ops_recovery_fixtures import recovery_operator, workspace_path
from m10_platform_ops_fixtures import OPS_PREFIX, browser_session
from m11_1b_fixtures import journey
from m11_2a_d1 import PRICE, accepted_message, agree, follow, photo_to_quote
from m11_2a_d1_fixtures import Wire
from m11_2b_d2 import DEPOSIT, apply_payment, choice, hold, interval, offer, turn
from m11_2b_d2_fixtures import admit, restart, selection_receipt, wall
from m11_2e_f1_fixtures import (
    MORNING,
    MorningModel,
    command_receipt,
    console,
    process_due_goal,
    record,
    setup_morning,
    state,
    transport,
)
from m11_a1 import PHOTO, TEXT, ZONE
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
from test_m2_3_db_postgres import CLIENT, EXTERNAL
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_holds_postgres import command_http
from test_m7_scheduling_owner_day_postgres import day_route
from test_m8_payment_reconciliation_postgres import inbox, notify
from test_m10_platform_ops_postgres import ORIGIN, login
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
REASON = "Клиент попросил позже"


def times(row, *fields):
    return tuple(wall(row[field]) for field in fields)


async def paid_work(h, s, auth):
    client = SimpleNamespace(
        cid=s.cid, chat=CLIENT, external=EXTERNAL, resumed=s.resumed, start=await s.start()
    )
    base, _ = client.start()
    photo = follow(client, 100003, 502, TEXT, photo=PHOTO)
    await photo_to_quote(h, s, client, photo)
    # Telegram occurrence time has second precision.
    await asyncio.sleep(1.01)
    client.start = await admit(h, s, client, base)
    consent = follow(client, 100005, 503, client.consent)
    await agree(h, s, client, consent)
    morning = follow(client, 100007, 504, MORNING)
    action = await turn(h, s, client, morning)
    offered = await offer(h, s, client, action)
    assert offered.local_date == offered.checked_at.astimezone(ZONE).date() + timedelta(days=1)
    slot = offered.slots["10:00"]
    chosen = choice(client, slot, 100008, 505)
    picked = await turn(h, s, client, chosen)
    await selection_receipt(h, picked)
    checkout = await hold(h, s, client, picked, slot)
    webhook, jobs, visit, fiscal = await apply_payment(h, s, auth, client, checkout, slot, None)
    assert all(job["status"] != "DEAD" for job in jobs)
    assert len(s.wire.accepted) == 4 and len(s.wire.reminders) == 0
    assert s.shop.verified_gets == [("payments", checkout["provider_id"])]
    assert sum(method == "POST" for method, *_ in s.shop.requests) == 1 and not s.shop.refunds
    work = Work(client.url, client.agreement)
    baseline = await state(h)
    [original] = baseline["appointments"]
    [allocation] = baseline["allocations"]
    [goal] = baseline["reminders"]
    [movement] = baseline["money"]["movements"]
    assert (original["id"], original["allocation_id"], original["status"]) == (
        visit["appointment_id"],
        allocation["id"],
        "CONFIRMED",
    )
    assert times(original, "visit_start", "visit_end") == ("10:00", "11:05")
    assert times(allocation, "busy_start", "busy_end") == ("09:50", "11:10")
    assert allocation["kind"] == "APPOINTMENT" and allocation["released_at"] is None
    assert (
        goal["appointment_id"],
        goal["allocation_id"],
        goal["job_status"],
        goal["attempt_count"],
    ) == (
        original["id"],
        allocation["id"],
        "READY",
        0,
    )
    assert goal["due_at"] == goal["available_at"] == original["visit_start"] - timedelta(minutes=30)
    assert wall(goal["due_at"]) == "09:30" and goal["skip_reason"] is None
    assert goal["message_id"] is None and goal["outbox_id"] is None
    assert fiscal["provider_movement_id"] == movement["id"] and movement["amount_minor"] == DEPOSIT
    payment_path = get_path(work, checkout["hold_id"])
    payment = (await owner_get(s.owner, payment_path))["obligation"]
    assert (payment["id"], payment["status"], payment["received_minor"]) == (
        str(checkout["obligation_id"]),
        "PAID",
        DEPOSIT,
    )
    record(
        "original",
        appointment=original,
        allocation=allocation,
        goal=goal,
        money=baseline["money"],
        checkout=checkout["attempt_id"],
        paid_dispatch=visit["outbox_id"],
        fiscal=fiscal["id"],
        accepted=4,
    )
    return SimpleNamespace(
        client=client,
        work=work,
        checkout=checkout,
        webhook=webhook,
        events=(photo, consent, morning, chosen),
        day=offered.local_date,
        baseline=baseline,
        original=original,
        payment=payment,
        payment_path=payment_path,
        effects=transport(s),
    )


async def owner_view(s, run, appointment, *, block=None, previous=None):
    selected = await owner_get(s.owner, run.work.booking_url())
    calendar = await owner_get(s.owner, day_route(run.day))
    expected = {
        "appointment_id": str(appointment["id"]),
        "outcome": "CONFIRMED",
        "allocation_id": str(appointment["allocation_id"]),
        "resource_id": str(appointment["resource_id"]),
    }
    assert all(selected["booking"][field] == value for field, value in expected.items())
    assert (
        selected["session_id"]
        == str(appointment["session_id"])
        == run.client.selection["session_id"]
    )
    [live] = [entry for entry in calendar["entries"] if entry["kind"] == "APPOINTMENT"]
    assert live["booking"] == selected["booking"]
    refs = run.client.selection
    assert live["selection"] == {key: refs[key] for key in live["selection"]}
    assert calendar["timezone"] == ZONE.key and calendar["resource_id"] == expected["resource_id"]
    assert len(calendar["entries"]) == 1 + (block is not None)
    if block:
        [block_entry] = [entry for entry in calendar["entries"] if entry["kind"] == "BLOCK"]
        assert block_entry == {
            "kind": "BLOCK",
            "block_id": block,
            **interval(run.day, "11:15", "11:30"),
        }
    if previous:
        [history] = selected["history"]
        [past] = calendar["history"]
        assert past["booking"] == history and history["outcome"] == "CANCELLED"
        assert history["appointment_id"] == str(previous["id"])
        assert past["successor"] == {
            "appointment_id": expected["appointment_id"],
            "date": run.day.isoformat(),
        }
    else:
        assert selected["history"] == calendar["history"] == []
    assert (await owner_get(s.owner, run.payment_path))["obligation"] == run.payment
    record(
        "owner_view",
        appointment=expected,
        booking=selected["booking"],
        history=selected["history"],
        block=block,
        obligation=run.payment["id"],
        received_minor=DEPOSIT,
    )
    return selected


def move_offer(result):
    option = result["option"]
    assert result["offer_id"] and option["option_id"] and result["expires_at"]
    assert times(option, "visit_start", "visit_end", "busy_start", "busy_end") == (
        "10:30",
        "11:35",
        "10:20",
        "11:40",
    )
    record("reschedule_offer", **result)
    return option


async def refused_move(h, s, run, browser, move_path, option, original_view):
    blocks = day_route().removesuffix("/day") + "/blocks"
    response = await command_http(
        s.owner,
        s.token,
        blocks,
        "f1-block-after-offer",
        interval(run.day, "11:15", "11:30"),
    )
    block = response.json()
    assert response.status_code == 200 and block["outcome"] == "BLOCKED", block
    block_id = block["block_id"]
    blocked = await state(h)
    [block_row] = [row for row in blocked["allocations"] if row["kind"] == "BLOCK"]
    assert (
        str(block_row["id"]) == block_id and block_row["resource_id"] == run.original["resource_id"]
    )
    [original_allocation] = run.baseline["allocations"]
    assert (
        original_allocation["busy_end"]
        < block_row["busy_start"]
        < datetime.fromisoformat(option["busy_end"])
    )
    assert times(block_row, "busy_start", "busy_end") == ("11:15", "11:30")
    assert blocked | {"allocations": [original_allocation]} == run.baseline
    assert original_allocation in blocked["allocations"]
    assert await owner_view(s, run, run.original, block=block_id) == original_view
    record("block", http=response.status_code, **block_row)

    refusal = await browser("blocked", id=block_id)
    error = {"code": "CALENDAR_CONFLICT", "affected": [{"kind": "BLOCK", "id": block_id}]}
    assert (refusal["status"], refusal["body"]) == (409, {"error": error})
    assert (
        refusal["command"]["option_id"] == option["option_id"]
        and refusal["command"]["reason"] == REASON
    )
    receipt = await command_receipt(h, refusal["key"])
    assert receipt["result"] == {"outcome": "CALENDAR_CONFLICT", "affected": error["affected"]}
    assert await state(h) == blocked and transport(s) == run.effects
    assert await owner_view(s, run, run.original, block=block_id) == original_view

    removed = await command_http(
        s.owner, s.token, f"{blocks}/{block_id}/release", "f1-block-release", {}
    )
    assert (removed.status_code, removed.json()["outcome"]) == (200, "RELEASED")
    released = await state(h)
    [released_block] = [row for row in released["allocations"] if row["kind"] == "BLOCK"]
    assert (
        released_block["id"] == block_row["id"] and released_block["release_reason"] == "RELEASED"
    )
    assert released_block["released_at"] is not None
    replay = await command_http(s.owner, s.token, move_path, refusal["key"], refusal["command"])
    assert (replay.status_code, replay.json()) == (refusal["status"], refusal["body"])
    assert await command_receipt(h, refusal["key"]) == receipt
    assert await state(h) == released and transport(s) == run.effects
    assert await owner_view(s, run, run.original) == original_view
    record(
        "conflict_replay",
        error=error,
        http=replay.status_code,
        release_http=removed.status_code,
        released_at=released_block["released_at"],
        key=refusal["key"],
        receipt=receipt,
        original=run.original["id"],
        reminder=run.baseline["reminders"][0]["id"],
        accepted=4,
    )
    return refusal["key"]


async def moved_visit(h, s, run, browser, move_path, declined_key):
    moved = await browser("move")
    assert moved["status"] == 200 and moved["body"]["outcome"] == "RESCHEDULED"
    assert moved["key"] != declined_key
    option = move_offer(moved["proposal"])
    assert (
        moved["command"]["option_id"] == option["option_id"]
        and moved["command"]["reason"] == REASON
    )
    result = await state(h)
    [old] = [row for row in result["appointments"] if row["status"] == "CANCELLED"]
    [new] = [row for row in result["appointments"] if row["status"] == "CONFIRMED"]
    assert len(result["appointments"]) == 2 and old["id"] == run.original["id"]
    assert str(new["id"]) == moved["body"]["booking"]["appointment_id"]
    assert new["previous_appointment_id"] == old["id"] and old["cancel_reason"] == REASON
    assert str(new["reschedule_option_id"]) == option["option_id"]
    assert (new["session_id"], new["resource_id"]) == (old["session_id"], old["resource_id"])
    assert times(new, "visit_start", "visit_end") == ("10:30", "11:35")
    [old_allocation] = [row for row in result["allocations"] if row["id"] == old["allocation_id"]]
    [active] = [row for row in result["allocations"] if row["released_at"] is None]
    assert active["id"] == new["allocation_id"] != old_allocation["id"]
    assert (active["kind"], active["resource_id"], active["session_id"]) == (
        "APPOINTMENT",
        new["resource_id"],
        new["session_id"],
    )
    assert times(active, "busy_start", "busy_end") == ("10:20", "11:40")
    assert old_allocation["release_reason"] == "RELEASED"
    receipt = await command_receipt(h, moved["key"])
    assert (
        old_allocation["released_at"]
        == old["cancelled_at"]
        == new["confirmed_at"]
        == active["created_at"]
        == receipt["recorded_at"]
    )
    assert old_allocation["xid"] == old["xid"] == new["xid"] == active["xid"] == receipt["xid"]
    assert (
        result["money"] == run.baseline["money"]
        and result["deliveries"] == run.baseline["deliveries"]
    )
    assert result["conversation"] == run.baseline["conversation"] and transport(s) == run.effects
    record(
        "replacement",
        http=moved["status"],
        key=moved["key"],
        receipt=receipt,
        old=old,
        old_allocation=old_allocation,
        new=new,
        active=active,
        goals=result["reminders"],
    )
    updated = await owner_view(s, run, new, previous=old)
    assert updated["booking"] == moved["body"]["booking"]
    replay = await command_http(s.owner, s.token, move_path, moved["key"], moved["command"])
    assert (replay.status_code, replay.json()) == (200, moved["body"])
    assert await command_receipt(h, moved["key"]) == receipt
    assert await state(h) == result and transport(s) == run.effects
    record(
        "success_replay", http=replay.status_code, receipt_xid=receipt["xid"], appointment=new["id"]
    )
    return result, new


async def ops_incidents(client):
    directory = await client.get(f"{OPS_PREFIX}/workspaces", params={"q": str(A)})
    health = await client.get(f"{workspace_path()}/health")
    assert directory.status_code == health.status_code == 200
    [workspace] = directory.json()["items"]
    assert workspace["id"] == health.json()["workspace"]["id"] == str(A)
    return workspace["has_dead_jobs"], health.json()["jobs"]["dead"]


async def reminder_delivery(h, s, run, moved, new, operator):
    old_goal, new_goal = moved["reminders"]
    assert old_goal == run.baseline["reminders"][0]
    assert (
        new_goal["appointment_id"] == new["id"]
        and new_goal["allocation_id"] == new["allocation_id"]
    )
    assert new_goal["id"] != old_goal["id"] and new_goal["job_id"] != old_goal["job_id"]
    assert (
        new_goal["due_at"] == new_goal["available_at"] == new["visit_start"] - timedelta(minutes=30)
    )
    assert (
        new_goal["job_status"] == "READY"
        and new_goal["attempt_count"] == 0
        and wall(new_goal["due_at"]) == "10:00"
    )
    [route] = moved["conversation"]
    assert route["id"] == run.client.cid and route["is_enabled"] and route["can_reply"]
    now = await scalar(h, "SELECT clock_timestamp()")
    assert (
        now
        < old_goal["due_at"]
        < new_goal["due_at"]
        < route["last_client_inbound_at"] + timedelta(hours=24)
    )
    totals = await counts(h)
    provider = run.checkout["provider_id"]
    initial_notice = dict(await inbox(h, provider))
    async with AsyncExitStack() as stack:
        worker, model = restart(h, s, run.client.worker, stack, "f1-restart-before-due")
        assert await worker.database.recover_expired() == 0
        await drain(h, worker, before_reminder=True)
        assert not model.requests and await state(h) == moved and transport(s) == run.effects
        counters = [len(s.wire.reminders)]
        record(
            "before_due", checked_at=now, route=route, count=counters[-1], goals=moved["reminders"]
        )

        async with (
            reminder_clock(h, old_goal["due_at"]),
            browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
        ):
            login_result = await login(ops, f"{OPS_PREFIX}/auth", operator.login, operator.password)
            assert login_result.status_code == 200
            before = await ops_incidents(ops)
            assert before == (False, {"count": 0, "items": []})
            assert await state(h) == moved
            due_checked_at = await scalar(h, "SELECT clock_timestamp()")
            calls = await process_due_goal(worker)
            skipped = await state(h)
            old_result, waiting = skipped["reminders"]
            after = await ops_incidents(ops)
            record("ops", before=before, after=after)
            counters.append(len(s.wire.reminders))
            record(
                "old_due",
                at=due_checked_at,
                database_calls=calls,
                old_before=old_goal,
                old_after=old_result,
                new_after=waiting,
                dead=await scalar(
                    h,
                    "SELECT count(*) FROM platform.messaging_jobs WHERE workspace_id=:w AND status='DEAD'",
                    w=A,
                ),
                telegram_calls=len(s.wire.calls) - len(run.effects["telegram_calls"]),
                accepted=len(s.wire.accepted),
                count=counters[-1],
            )
            assert waiting == new_goal
            assert skipped | {"reminders": moved["reminders"]} == moved
            assert transport(s) == run.effects
            assert old_result["skip_reason"] == "CANCELLED"
            assert old_result["message_id"] is old_result["outbox_id"] is None
            # Keep the 09:30 snapshot. Also exercise the 10:00 delivery and replay
            # before checking the job outcome, so a false incident cannot mask them.

            async with reminder_clock(h, new_goal["due_at"]):
                jobs = await drain(h, worker, before_reminder=True)
                sent = await state(h)
                previous, complete = sent["reminders"]
                assert previous == old_result
                assert (
                    complete["id"],
                    complete["job_id"],
                    complete["due_at"],
                    complete["available_at"],
                ) == (
                    new_goal["id"],
                    new_goal["job_id"],
                    new_goal["due_at"],
                    new_goal["available_at"],
                )
                assert (
                    complete["job_status"],
                    complete["delivery"],
                    complete["attempt_count"],
                    complete["skip_reason"],
                ) == (
                    "SUCCEEDED",
                    "SENT",
                    1,
                    None,
                )
                assert complete["message_id"] and complete["outbox_id"]
                message = await accepted_message(h, s, run.client, complete["outbox_id"])
                expected = f"Напоминание о визите: {run.day:%d.%m.%Y} 10:30 ({ZONE.key})."
                assert message["message"] == complete["message_id"] and message["text"] == expected
                assert s.wire.reminders == [
                    {"chat_id": CLIENT, "business_connection_id": EXTERNAL, "text": expected}
                ]
                assert (
                    sent | {"reminders": moved["reminders"], "deliveries": moved["deliveries"]}
                    == moved
                )
                counters.append(len(s.wire.reminders))
                record(
                    "new_due",
                    at=await scalar(h, "SELECT clock_timestamp()"),
                    goal=complete,
                    count=counters[-1],
                )
                effects = transport(s)
                assert effects["accepted"][:-1] == run.effects["accepted"]
                assert (
                    effects["verified_gets"] == run.effects["verified_gets"]
                    and effects["shop_calls"] == run.effects["shop_calls"]
                )

                before_replay = await counts(h)
                for event in run.events:
                    await s.send(event)
                assert await notify(run.webhook, provider) == 200
                # The next-day clock is past the 15-minute synthetic AI admission.
                start = await admit(h, s, run.client, run.client.worker)
                fresh, bootstrap_model = start()
                assert fresh.ai.settings.session_id != worker.ai.settings.session_id
                assert fresh.ai.settings.conversation_id == run.client.cid
                replay, model = restart(h, s, fresh, stack, "f1-restart-after-reminder")
                assert not bootstrap_model.requests
                assert await replay.database.recover_expired() == 0
                final = await drain(h, replay)
                assert not model.requests and [dict(job) for job in final] == [
                    dict(job) for job in jobs
                ]
                assert dict(await inbox(h, provider)) == initial_notice
                assert (
                    await counts(h) == before_replay
                    and await state(h) == sent
                    and transport(s) == effects
                )
                counters.append(len(s.wire.reminders))
                assert counters == [0, 0, 1, 1]
                assert totals["appointments"] == 2 and len(effects["accepted"]) == 5
                dead = sum(job["status"] == "DEAD" for job in final)
                record(
                    "final",
                    counts=await counts(h),
                    reminders=counters,
                    dead=dead,
                    accepted=len(effects["accepted"]),
                    sends=s.wire.calls.count("sendMessage"),
                    checkout_posts=sum(method == "POST" for method, *_ in s.shop.requests),
                    verified_gets=len(s.shop.verified_gets),
                    refunds=len(s.shop.refunds),
                    replayed_events=len(run.events) + 1,
                )

                assert old_result == old_goal | {
                    "job_status": "SUCCEEDED",
                    "attempt_count": 1,
                    "skip_reason": "CANCELLED",
                }, "A cancelled visit must end the old reminder without a dead job"
                assert after == before
                assert dead == 0 and all(job["status"] == "SUCCEEDED" for job in jobs)


@pytest.mark.asyncio
async def test_m11_2e_f1(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", setup_morning)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: MorningModel(route, wire.trace))
    async with journey(
        h,
        auth,
        monkeypatch,
        terms("FIXED_DEPOSIT", fixed_price(PRICE), amount=DEPOSIT),
        paid=True,
    ) as s:
        operator = await s.stack.enter_async_context(recovery_operator(h.migrator))
        run = await paid_work(h, s, auth)
        original_view = await owner_view(s, run, run.original)
        appointment = str(run.original["id"])
        move_path = run.work.booking_url().partition("?")[0] + f"/{appointment}/reschedule"
        config = run.client.selection | {
            "workspace": A,
            "business": BA,
            "day": run.day.isoformat(),
            "timezone": ZONE.key,
            "original": appointment,
            "obligation": run.payment["id"],
            "move_path": move_path,
            "new_start": interval(run.day, "10:30", "11:35")["start"],
        }
        async with console(s.app, auth, config) as browser:
            proposal = move_offer(await browser("proposal"))
            decline = await refused_move(h, s, run, browser, move_path, proposal, original_view)
            moved, new = await moved_visit(h, s, run, browser, move_path, decline)
        await reminder_delivery(h, s, run, moved, new, operator)
