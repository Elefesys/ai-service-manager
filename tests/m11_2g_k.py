"""C8 M11.2G: exercise two manual fiscal duties and a separately verified refund."""

from contextlib import AsyncExitStack
from datetime import datetime, timedelta

import pytest
from m8_fiscal_fixtures import issue_fiscal_evidence
from m11_2b_d2 import DEPOSIT
from m11_2b_d2_fixtures import restart
from m11_2e_f1_fixtures import state, transport
from m11_2f_f2 import cancel_only, cancelled_view, execute_refund, reserve_refund
from m11_2f_f2_fixtures import clocks, payment_view, refund_intent, wire_counts
from m11_2g_k_fixtures import MINUTES, console, fiscal_commands, fiscal_timing, paid_chain, record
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
from m11_a1_fixtures import drain, reminder_clock
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_holds_postgres import command_http
from test_m7_scheduling_owner_day_postgres import day_route
from test_m8_fiscal_postgres import tasks
from test_m8_payment_reconciliation_postgres import inbox, notify
from test_m8_refund_postgres import balance
from test_tenancy_postgres import UA

pytestmark = pytest.mark.integration
FAILED_ERROR = "TEST_PROCEDURE_FAILED"


async def fiscal(h, s, run, receipt_id, expected_ids):
    rows = (await payment_view(s, run))["fiscal"]
    assert {row["id"] for row in rows} == set(expected_ids) and len(rows) == len(expected_ids)
    [receipt] = [row for row in rows if row["id"] == receipt_id]
    open_tasks = await tasks(s.owner, run.work)
    scope = run.client.selection | {
        "hold_id": str(run.checkout["hold_id"]),
        "allocation_id": str(run.original["allocation_id"]),
    }
    open_ids = [row["id"] for row in open_tasks]
    assert len(open_ids) == len(set(open_ids))
    assert set(open_ids) == {row["id"] for row in rows if row["status"] != "DELIVERED"}
    by_id = {row["id"]: row for row in rows}
    for task in open_tasks:
        assert task == by_id[task["id"]] | {"scope": scope}
    saved = await fiscal_timing(h, receipt_id)
    assert (saved["status"], saved["error_code"], str(saved["movement_id"])) == (
        receipt["status"],
        receipt["error_code"],
        receipt["source_movement_id"],
    )
    for field in ("registered_by", "delivered_by", "profile_version_id"):
        actual = None if saved[field] is None else str(saved[field])
        assert actual == receipt[field]
    for field in ("due_at", "registered_at", "delivered_at"):
        actual = None if not receipt[field] else datetime.fromisoformat(receipt[field])
        assert actual == saved[field]
    return receipt, saved, open_ids


async def domain(h, s, run):
    saved = await state(h)
    money = await payment_view(s, run)
    day = await owner_get(s.owner, day_route(run.day))
    return {
        "domain": saved
        | {"money": {key: value for key, value in saved["money"].items() if key != "fiscal"}},
        "calendar": (day["entries"], day["history"]),
        "booking": await owner_get(s.owner, run.work.booking_url()),
        "money": (money["obligation"], money["activity"]),
        "transport": transport(s),
        "counters": wire_counts(s),
    }


def unchanged(expected, observed):
    changed = [key for key, value in expected.items() if observed[key] != value]
    assert not changed, f"Unexpected changes in {', '.join(changed)}"


async def observe(browser, stage, receipt, task_ids, intent, *, reload=False):
    assert (
        await browser(
            "observe",
            label=stage,
            receipt=receipt,
            task_ids=task_ids,
            cancelled=intent is not None,
            returned=intent is not None,
            intent=intent,
            reload=reload,
        )
        == "observed"
    )


async def fiscal_command(browser, fiscal_id, task_ids, action, *, proof=None):
    private = {"proof": proof} if proof else {}
    result = await browser("fiscal", id=fiscal_id, task_ids=task_ids, action=action, **private)
    code = result["body"].get("error", {}).get("code")
    record("fiscal_command", receipt=fiscal_id, action=action, http=result["status"], error=code)
    assert result["status"] == 200 and result["body"] == {"id": fiscal_id}
    assert result["key"] and result["command"]["action"] == action
    return result | {"command": result["command"] | ({"evidence_token": proof} if proof else {})}


async def reject_proof(h, s, run, before, expected_ids, label, action, proof):
    receipt_id = before[0]["id"]
    audit = await fiscal_commands(h, receipt_id)
    result = await command_http(
        s.owner,
        s.token,
        f"{run.fiscal_path}/{receipt_id}",
        f"k-{receipt_id}-{label}",
        run.refs | {"action": action, "evidence_token": proof},
    )
    status = result.status_code
    code = result.json().get("error", {}).get("code")
    record("bad_evidence", receipt=receipt_id, case=label, action=action, http=status, error=code)
    assert (status, code) == (409, "EVIDENCE_MISMATCH")
    assert await fiscal(h, s, run, receipt_id, expected_ids) == before
    assert await fiscal_commands(h, receipt_id) == audit


async def new_worker(h, s, run, name):
    async with AsyncExitStack() as stack:
        worker, model = restart(h, s, run.client.worker, stack, name)
        recovered = await worker.database.recover_expired()
        jobs = await drain(h, worker, before_reminder=True)
        assert not model.requests and recovered == 0
        assert all(job["status"] != "DEAD" for job in jobs)
    return recovered


async def replay(h, s, run, stage, provider_refund, commands):
    provider_payment = run.checkout["provider_id"]
    notices = [(provider_payment, "payment.succeeded")]
    if provider_refund:
        notices.append((provider_refund, "refund.succeeded"))
    receipts = [dict(await inbox(h, object_id)) for object_id, _ in notices]
    for path, original in commands:
        result = await command_http(s.owner, s.token, path, original["key"], original["command"])
        assert (result.status_code, result.json()) == (200, original["body"])
    for object_id, event in notices:
        assert await notify(run.webhook, object_id, event) == 200
    recovered = await new_worker(h, s, run, f"k-{stage}")
    assert [dict(await inbox(h, object_id)) for object_id, _ in notices] == receipts
    record(
        "replay",
        phase=stage,
        commands=len(commands),
        notifications=len(notices),
        recovered=recovered,
        dead=0,
        counters=wire_counts(s),
    )


async def lifecycle(h, s, run, browser, clock, initial, *, refund=None, prepayment=None):
    fiscal_id = initial["id"]
    kind = initial["kind"]
    intent = str(refund["id"]) if refund else None
    provider_refund = refund["provider_id"] if refund else None
    expected_ids = [fiscal_id, prepayment["id"]] if prepayment else [fiscal_id]
    path = f"{run.fiscal_path}/{fiscal_id}"
    baseline = await domain(h, s, run)
    first, timing, task_ids = await fiscal(h, s, run, fiscal_id, expected_ids)
    record("required", kind=kind, receipt=first, timing=timing, task_ids=task_ids)
    assert first == initial and first["status"] == "REQUIRED"
    assert first["profile_version_id"] == str(run.profile) and first["responsible_id"] == str(UA)
    assert (
        first["amount_minor"] == DEPOSIT
        and first["currency"] == "RUB"
        and first["requires_delivery"]
    )
    assert first["registered_at"] is first["delivered_at"] is first["error_code"] is None
    assert not first["overdue"] and task_ids == [fiscal_id]
    if refund:
        assert timing["provider_id"] == provider_refund
        assert (
            timing["earliest"]
            == timing["first_request_at"]
            <= timing["latest"]
            <= timing["verified_at"]
        )
        assert timing["source_at"] == timing["earliest"]
        assert (
            first["related_movement_id"]
            == prepayment["source_movement_id"]
            == str(timing["payment_movement_id"])
        )
        assert first["related_receipt_id"] == prepayment["id"]
    else:
        assert timing["provider_id"] == run.checkout["provider_id"]
        assert timing["source_at"] == timing["provider_captured_at"] <= timing["verified_at"]
        assert first["related_movement_id"] is first["related_receipt_id"] is None
    due = timing["source_at"] + timedelta(minutes=MINUTES[kind])
    assert timing["due_at"] == due

    await observe(browser, f"{kind}-required", first, task_ids, intent)
    wait = await fiscal_command(browser, fiscal_id, task_ids, "WAIT")
    waiting = await fiscal(h, s, run, fiscal_id, expected_ids)
    assert waiting[0] == first | {"status": "WAITING"}
    await observe(browser, f"{kind}-waiting", waiting[0], waiting[2], intent)
    fail = await fiscal_command(browser, fiscal_id, task_ids, "FAIL")
    failed = await fiscal(h, s, run, fiscal_id, expected_ids)
    assert failed[0] == first | {"status": "FAILED", "error_code": FAILED_ERROR}
    audit = await fiscal_commands(h, fiscal_id)
    assert [row["action"] for row in audit] == ["WAIT", "FAIL"]
    assert audit[-1]["recorded_at"] < due
    await observe(browser, f"{kind}-failed", failed[0], failed[2], intent)
    commands = [(path, wait), (path, fail)]
    await replay(h, s, run, f"{kind}-failed", provider_refund, commands)
    assert await fiscal(h, s, run, fiscal_id, expected_ids) == failed
    assert await fiscal_commands(h, fiscal_id) == audit
    unchanged(baseline, await domain(h, s, run))

    assert await clocks(h, f"{kind}-before-deadline") < due
    await clock.enter_async_context(reminder_clock(h, due + timedelta(seconds=1)))
    assert await clocks(h, f"{kind}-after-deadline") > due
    overdue = await fiscal(h, s, run, fiscal_id, expected_ids)
    assert overdue == (failed[0] | {"overdue": True}, failed[1], task_ids)
    record(
        "overdue",
        receipt=fiscal_id,
        kind=kind,
        source_at=timing["source_at"],
        due_at=due,
        status=overdue[0]["status"],
        error=overdue[0]["error_code"],
        task_ids=task_ids,
    )
    await observe(browser, f"{kind}-overdue", overdue[0], overdue[2], intent, reload=True)

    wrong_stage = await issue_fiscal_evidence(h, fiscal_id, "DELIVERY")
    await reject_proof(
        h, s, run, overdue, expected_ids, "delivery-for-registration", "REGISTER", wrong_stage
    )
    if prepayment:
        wrong_operation = await issue_fiscal_evidence(h, prepayment["id"], "REGISTRATION")
        await reject_proof(
            h, s, run, overdue, expected_ids, "prepayment-for-refund", "REGISTER", wrong_operation
        )
    registration = await issue_fiscal_evidence(h, fiscal_id, "REGISTRATION")
    registered_command = await fiscal_command(
        browser, fiscal_id, task_ids, "REGISTER", proof=registration
    )
    registered = await fiscal(h, s, run, fiscal_id, expected_ids)
    assert registered[0]["registered_by"] == str(UA) and registered[1]["registered_at"] > due
    assert registered[0] == overdue[0] | {
        "status": "REGISTERED",
        "error_code": None,
        "registered_by": str(UA),
        "registered_at": registered[0]["registered_at"],
    }
    assert registered[2] == task_ids
    await observe(browser, f"{kind}-registered", registered[0], registered[2], intent, reload=True)
    await reject_proof(
        h, s, run, registered, expected_ids, "registration-for-delivery", "DELIVER", registration
    )

    delivery = await issue_fiscal_evidence(h, fiscal_id, "DELIVERY")
    if registration == delivery:
        pytest.fail("The two procedure stages require separate evidence")
    delivered_command = await fiscal_command(
        browser, fiscal_id, task_ids, "DELIVER", proof=delivery
    )
    delivered = await fiscal(h, s, run, fiscal_id, expected_ids)
    assert delivered[0]["delivered_by"] == str(UA)
    assert delivered[1]["delivered_at"] > registered[1]["registered_at"]
    assert delivered[0] == registered[0] | {
        "status": "DELIVERED",
        "overdue": False,
        "delivered_by": str(UA),
        "delivered_at": delivered[0]["delivered_at"],
    }
    assert delivered[2] == []
    audit = await fiscal_commands(h, fiscal_id)
    assert [row["action"] for row in audit] == ["WAIT", "FAIL", "REGISTER", "DELIVER"]
    assert all(
        row["actor_id"] == UA and str(row["receipt_id"]) == str(row["result_id"]) == fiscal_id
        for row in audit
    )
    assert [row["recorded_at"] for row in audit[2:]] == [
        delivered[1]["registered_at"],
        delivered[1]["delivered_at"],
    ]
    record(
        "delivered",
        kind=kind,
        receipt=delivered[0],
        timing=delivered[1],
        task_ids=delivered[2],
        audit=audit,
    )
    await observe(browser, f"{kind}-delivered", delivered[0], delivered[2], intent, reload=True)

    unchanged(baseline, await domain(h, s, run))
    commands.extend([(path, registered_command), (path, delivered_command)])
    await replay(h, s, run, f"{kind}-delivered", provider_refund, commands)
    assert await fiscal(h, s, run, fiscal_id, expected_ids) == delivered
    assert await fiscal_commands(h, fiscal_id) == audit
    unchanged(baseline, await domain(h, s, run))
    return delivered[0]


async def owner_refund(h, s, run, browser):
    run.baseline = await state(h)
    paid = await payment_view(s, run)
    cancelled = await browser("cancel")
    after = await cancel_only(h, s, run, cancelled, run.cancel_path, paid)
    requested = await browser("refund")
    pending, reserved = await reserve_refund(h, s, run, requested, run.refund_path, paid, after)
    return cancelled, requested, paid, pending, reserved


def chain_ids(s, run, prepayment, refund, returned):
    [message_id] = [
        str(ack["message_id"])
        for body, ack in s.wire.accepted
        if body["text"].startswith("Запись подтверждена")
    ]
    [confirmation] = [
        row["outbox"]
        for row in run.baseline["deliveries"]
        if row["provider_message_id"] == message_id
    ]
    return {
        **run.client.selection,
        "hold": run.checkout["hold_id"],
        "checkout": run.checkout["attempt_id"],
        "allocation": run.original["allocation_id"],
        "appointment": run.original["id"],
        "payment_obligation": run.payment["id"],
        "payment_movement": prepayment["source_movement_id"],
        "provider_payment": run.checkout["provider_id"],
        "prepayment_receipt": prepayment["id"],
        "refund_intent": refund["id"],
        "provider_refund": refund["provider_id"],
        "refund_movement": returned["source_movement_id"],
        "refund_receipt": returned["id"],
        "confirmation_outbox": confirmation,
        "confirmation_message": message_id,
        "counters": wire_counts(s),
    }


@pytest.mark.asyncio
async def test_m11_2g_k_main(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    async with paid_chain(h, auth, monkeypatch) as (s, run, prepayment, config):
        async with (
            console(s.app, auth, config) as browser,
            AsyncExitStack() as clock,
        ):
            advance = await lifecycle(h, s, run, browser, clock, prepayment)
            _, _, paid, pending, reserved = await owner_refund(h, s, run, browser)
            finished, _, view = await execute_refund(h, s, run, pending, reserved, paid)
            # Establish the accepted notification before measuring its idempotent repeats.
            assert await notify(run.webhook, finished["provider_id"], "refund.succeeded") == 200
            [returned] = [row for row in view["fiscal"] if row["kind"] == "REFUND"]
            assert returned["id"] != advance["id"]
            completed = await lifecycle(
                h,
                s,
                run,
                browser,
                clock,
                returned,
                refund=finished,
                prepayment=advance,
            )
            assert (await payment_view(s, run))["fiscal"] == [
                advance | {"can_record_service": False},
                completed,
            ]
            assert await tasks(s.owner, run.work) == []
            counts = wire_counts(s)
            assert (
                counts["checkout_posts"],
                counts["refund_posts"],
                counts["payment_gets"],
                counts["refund_gets"],
            ) == (1, 1, 2, 0)
            assert (counts["accepted"], counts["confirmations"], counts["reminders"]) == (4, 1, 0)
            record("main_complete", **chain_ids(s, run, advance, finished, completed))


@pytest.mark.asyncio
async def test_m11_2g_k_unknown_time(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    async with paid_chain(h, auth, monkeypatch, lost=True) as (s, run, prepayment, config):
        async with console(s.app, auth, config) as browser:
            cancelled, requested, paid, pending, reserved = await owner_refund(h, s, run, browser)
            s.shop.loss = "timeout"
            assert await run.client.worker.reconciliation.run_once()
            unknown = await refund_intent(h)
            [external] = s.shop.refunds.values()
            assert (
                external["status"] == "succeeded"
                and external["payment_id"] == run.checkout["provider_id"]
            )
            assert "succeeded_at" not in external and external["created_at"]
            assert external["amount"] == {"value": "500.00", "currency": "RUB"}
            assert (unknown["id"], unknown["status"], unknown["attempts"], unknown["leased"]) == (
                pending["id"],
                "UNKNOWN",
                1,
                False,
            )
            assert unknown["provider_id"] is None and unknown["first_request_at"] is not None
            before = await payment_view(s, run)
            original, refund = before["activity"]["entries"]
            assert (refund["id"], refund["status"], refund["amount_minor"]) == (
                str(pending["id"]),
                "UNKNOWN",
                DEPOSIT,
            )
            assert balance(original) == (0, DEPOSIT, 0)
            assert before["fiscal"] == paid["fiscal"] and before["obligation"] == paid["obligation"]
            assert await state(h) == reserved
            counts = wire_counts(s)
            assert (counts["refund_posts"], counts["refund_gets"]) == (1, 0)
            record(
                "refund_answer_lost",
                intent=unknown["id"],
                status=unknown["status"],
                reserve=DEPOSIT,
                provider_refund=external["id"],
                provider_created_at=external["created_at"],
                first_request_at=unknown["first_request_at"],
                movements=1,
                receipts=1,
                counters=counts,
            )

            assert await notify(run.webhook, external["id"], "refund.succeeded") == 200
            await new_worker(h, s, run, "unknown-refund-verify")
            finished = await refund_intent(h)
            assert (
                finished["id"],
                finished["status"],
                finished["provider_id"],
                finished["first_request_at"],
            ) == (
                unknown["id"],
                "SUCCEEDED",
                external["id"],
                unknown["first_request_at"],
            )
            assert finished["attempts"] == 1
            assert s.shop.verified_gets == [("payments", run.checkout["provider_id"])] * 2 + [
                ("refunds", external["id"])
            ]
            final = await payment_view(s, run)
            original, refunded = final["activity"]["entries"]
            assert balance(original) == (DEPOSIT, 0, 0)
            assert refunded["status"] == "SUCCEEDED" and refunded["id"] == str(unknown["id"])
            assert (
                refunded["amount_minor"]
                == final["obligation"]["received_minor"]
                == final["obligation"]["refunded_minor"]
                == DEPOSIT
            )
            assert final["obligation"]["id"] == run.payment["id"]
            advance, returned = final["fiscal"]
            assert advance == prepayment | {"can_record_service": False}
            ids = [advance["id"], returned["id"]]
            review, timing, task_ids = await fiscal(h, s, run, returned["id"], ids)
            record("unknown_refund_verified", receipt=review, timing=timing, task_ids=task_ids)
            assert (
                review["kind"],
                review["status"],
                review["error_code"],
                review["amount_minor"],
            ) == (
                "REFUND",
                "REVIEW",
                "HISTORICAL_OPERATION_TIME_UNKNOWN",
                DEPOSIT,
            )
            assert (
                review["profile_version_id"] is review["due_at"] is review["responsible_id"] is None
            )
            assert not review["overdue"] and not review["requires_delivery"]
            assert timing["source_at"] is timing["earliest"] is timing["latest"] is None
            assert timing["verified_at"] is not None and timing["provider_id"] == external["id"]
            assert (
                review["related_movement_id"]
                == advance["source_movement_id"]
                == str(timing["payment_movement_id"])
            )
            assert review["related_receipt_id"] == advance["id"]
            assert review["registered_at"] is review["delivered_at"] is None
            assert await fiscal_commands(h, review["id"]) == []
            after = await state(h)
            restored_money = reserved["money"] | {
                "movements": after["money"]["movements"],
                "fiscal": after["money"]["fiscal"],
            }
            assert after == reserved | {"money": restored_money}
            deposit, refund_movement = after["money"]["movements"]
            assert deposit == reserved["money"]["movements"][0]
            assert (
                str(refund_movement["id"]),
                refund_movement["kind"],
                refund_movement["amount_minor"],
                refund_movement["credited"],
            ) == (
                review["source_movement_id"],
                "REFUND",
                DEPOSIT,
                True,
            )
            await cancelled_view(s, run, cancelled["body"]["booking"])
            baseline = await domain(h, s, run)
            await observe(
                browser, "REFUND-unknown-time", review, task_ids, str(finished["id"]), reload=True
            )

            await replay(
                h,
                s,
                run,
                "unknown-time",
                finished["provider_id"],
                [(run.cancel_path, cancelled), (run.refund_path, requested)],
            )
            assert await fiscal(h, s, run, review["id"], ids) == (review, timing, task_ids)
            assert await fiscal_commands(h, review["id"]) == []
            assert await refund_intent(h) == finished
            unchanged(baseline, await domain(h, s, run))
            counts = wire_counts(s)
            assert (
                counts["checkout_posts"],
                counts["refund_posts"],
                counts["payment_gets"],
                counts["refund_gets"],
            ) == (1, 1, 2, 1)
            assert (counts["accepted"], counts["confirmations"], counts["reminders"]) == (4, 1, 0)
            record("control_complete", **chain_ids(s, run, advance, finished, review))
