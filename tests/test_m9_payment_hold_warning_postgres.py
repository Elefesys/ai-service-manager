"""M9.2C through checkout, the durable worker, and the owner API on PostgreSQL."""

import asyncio
import json
import os
from contextlib import aclosing, asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase, worker_active
from asm.messaging.errors import Code, MessagingError
from asm.messaging.worker import Worker
from m7_scheduling_fixtures import ZONE, Work
from m8_payment_checkout_fixtures import SimulatedCrash, checkout_worker, open_checkout
from m8_payment_obligation_fixtures import accept_terms, fixed_price, hold_work, terms
from sqlalchemy.ext.asyncio import create_async_engine
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, control, reconcile, scalar
from test_m4_reply_rights_postgres import telegram
from test_m5_intake_postgres import next_turn, summary
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m6_pricing_postgres import draft_for_size, price, publish, sign_in
from test_m6_quote_acceptance_postgres import new_reply, read, telegram_send
from test_m6_service_assessments_api_postgres import create_draft, request_assessment
from test_m6_service_requests_api_postgres import route
from test_m7_scheduling_holds_postgres import offer
from test_m7_scheduling_holds_postgres import release as release_hold
from test_m7_scheduling_intents_postgres import configure_wide
from test_m7_scheduling_owner_day_postgres import shorten_hold_fixture
from test_m7_scheduling_reschedule_postgres import initial_appointment, owner_booking, wall
from test_m8_manual_payment_api_postgres import command_id
from test_m8_paid_hold_postgres import assert_booked, reviews, start_checkout
from test_m8_payment_checkout_postgres import attempts, first, run_checkout
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    card,
    movements,
    notify,
    worker_for,
)
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m9_appointment_reminder_postgres import TelegramWire, execute
from test_tenancy_postgres import BA, BA2, BB, UA, A, B

pytestmark = pytest.mark.integration
WARNING = "SEND_PAYMENT_HOLD_WARNING"
PREFIX = "Сеанс удержан на "


class WarningWire(TelegramWire):
    link_outcome = None

    @property
    def warnings(self):
        return [message for message in self.sent if message["text"].startswith(PREFIX)]

    def sends(self):
        return {
            "link": sum(
                "https://yoomoney.ru/checkout/" in message["text"] for message in self.sent
            ),
            "warning": len(self.warnings),
            "confirmation": sum(
                message["text"].startswith("Запись подтверждена на ") for message in self.sent
            ),
        }

    async def request(self, request):
        body = json.loads(request.content)
        if self.link_outcome and "https://yoomoney.ru/checkout/" in body.get("text", ""):
            assert not worker_active()
            self.sent.append(body)
            if self.link_outcome == "UNKNOWN":
                raise httpx.ReadTimeout("Lost response to the original link", request=request)
            return httpx.Response(
                403, json={"ok": False, "error_code": 403, "description": "Forbidden"}
            )
        if self.lost_ack and body.get("text", "").startswith(PREFIX):
            assert not worker_active()
            self.sent.append(body)
            raise httpx.ReadTimeout(
                "Lost response after accepting the test warning", request=request
            )
        return await super().request(request)


@asynccontextmanager
async def checkout_case(h, auth, *, link_outcome=None):
    wire = WarningWire()
    wire.link_outcome = link_outcome
    provider = ReconciliationWire()
    transport = telegram(wire.request)
    async with aclosing(transport):
        token, work, hold, day, worker, adapter = await start_checkout(
            h, auth, provider, telegram_client=transport
        )
        try:
            (attempt,) = await attempts(h)
            assert (attempt["status"], attempt["delivery"], attempt["amount_minor"]) == (
                "READY",
                link_outcome or "SENT",
                50000,
            )
            assert wire.sends() == {"link": 1, "warning": 0, "confirmation": 0}
            yield SimpleNamespace(
                auth=auth,
                token=token,
                work=work,
                hold=hold,
                day=day,
                attempt=attempt,
                telegram=transport,
                provider=provider,
                adapter=adapter,
                worker=worker,
                wire=wire,
            )
        finally:
            await adapter.aclose()


async def enable(h, *, enabled=True, quiet=(0, 0), interval=60, business=BA):
    await execute(
        h,
        """INSERT INTO platform.payment_hold_warning_policies(workspace_id,business_id,revision,enabled,
          lead_minutes,policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes,owner_user_account_id)
        VALUES(:ws,:business,1,:enabled,5,:zone,:start,:end,:interval,:owner)""",
        ws=A,
        business=business,
        enabled=enabled,
        zone=ZONE,
        start=quiet[0],
        end=quiet[1],
        interval=interval,
        owner=UA,
    )


async def goal(h, hold):
    rows = await query(
        h,
        """SELECT w.*,j.status AS job_status,j.available_at,j.outbox_id,
          b.status AS delivery,b.attempt_id,m.text
        FROM platform.payment_hold_warnings w
        JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(w.workspace_id,w.id)
        LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
        LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(w.workspace_id,w.message_id)
        WHERE w.hold_id=:hold""",
        hold=hold,
    )
    assert len(rows) <= 1
    return dict(rows[0]) if rows else None


async def link_message_id(h, attempt):
    return int(
        await scalar(
            h,
            "SELECT provider_message_id FROM app.outbox_events WHERE id=:id AND status='SENT'",
            id=attempt["outbox_id"],
        )
    )


@asynccontextmanager
async def at(h, instant):
    original = await scalar(
        h, "SELECT pg_get_functiondef('platform.payment_hold_warning_now()'::regprocedure)"
    )
    assert original.count("clock_timestamp()") == 1
    moment = instant.astimezone(UTC).isoformat()
    await execute(h, original.replace("clock_timestamp()", f"'{moment}'::timestamptz"))
    try:
        yield
    finally:
        await execute(h, original)


async def wake(h, target):
    assert (
        await execute(
            h,
            "UPDATE platform.messaging_jobs SET available_at=clock_timestamp() WHERE id=:id AND status='READY'",
            id=target["id"],
        )
        == 1
    )


@asynccontextmanager
async def restarted(case, *, barrier=None, adapter_barrier=None):
    engine = create_async_engine(os.environ["ASM_DATABASE_URL"], hide_parameters=True)
    try:
        database = MessagingDatabase(engine, barrier=barrier, environment="TEST")
        yield Worker(
            database,
            ControlledAdapter(environment="TEST", barrier=adapter_barrier),
            telegram=case.telegram,
        )
    finally:
        await engine.dispose()


async def discover(h, case):
    assert await goal(h, case.hold.hold_id) is None
    async with restarted(case) as first, restarted(case) as second:
        async with asyncio.timeout(12):
            while any(await asyncio.gather(first.run_once(), second.run_once())):
                pass
    planned = await goal(h, case.hold.hold_id)
    assert planned is not None
    assert (planned["source_attempt_id"], planned["source_outbox_id"], planned["job_status"]) == (
        case.attempt["id"],
        case.attempt["outbox_id"],
        "READY",
    )
    assert planned["expires_at"] == case.attempt["expires_at"]
    assert planned["expires_at"] - planned["due_at"] == timedelta(minutes=5)
    assert not case.wire.warnings
    return planned


async def replay_and_restart(case, claim):
    warnings = len(case.wire.warnings)
    async with restarted(case) as worker:
        assert await worker.database.recover_expired() == 0
        with pytest.raises(MessagingError) as replay:
            await worker.execute(claim)
        assert replay.value.code == Code.STALE_CLAIM
        await worker.run_once()
    assert len(case.wire.warnings) == warnings
    duplicate = await open_checkout(
        case.auth, case.token, case.work, case.hold.hold_id, "checkout-at-1600"
    )
    assert duplicate.status_code == 200


async def domain(h):
    guarded = (
        "app.reservation_holds",
        "app.resource_allocations",
        "app.appointments",
        "app.payment_obligations",
        "app.payment_movements",
        "platform.manual_payment_movements",
        "platform.payment_refund_intents",
        "platform.fiscal_receipt_obligations",
    )
    return {
        name: await scalar(
            h, f"SELECT coalesce(jsonb_agg(to_jsonb(row) ORDER BY row.id),'[]') FROM {name} row"
        )
        for name in guarded
    }


def shop(case):
    return {
        "post": sum(method == "POST" for method, *_ in case.provider.requests),
        "get_payment": len(case.provider.verified_gets),
        "get_shop": sum(
            method == "GET" and path == "/v3/payments"
            for method, path, *_ in case.provider.requests
        ),
    }


def report(scenario, case, target, **extra):
    print(
        "M9.2C",
        json.dumps(
            {
                "scenario": scenario,
                "conversation": case.work.selection.conversation_id,
                "client": case.work.selection.client_id,
                "chat": target["chat_id"],
                "goal": target["id"],
                "hold": case.hold.hold_id,
                "allocation": case.hold.allocation_id,
                "obligation": target["obligation_id"],
                "checkout": target["source_attempt_id"],
                "link_outbox": target["source_outbox_id"],
                "expiry": target["expires_at"],
                "due": target["due_at"],
                "zone": ZONE,
                "warning_outbox": target["outbox_id"],
                "warning_status": target["delivery"],
                "warning_text": target["text"],
                "sends": case.wire.sends(),
                "shop": shop(case),
                **extra,
            },
            ensure_ascii=False,
            default=str,
        ),
        flush=True,
    )


@pytest.mark.parametrize("lost_ack", [False, True], ids=["unpaid", "unknown"])
async def test_one_warning_after_delivered_500_ruble_link(scheduling_pg, auth, lost_ack):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        before = await domain(h)
        original_shop = shop(case)
        assert await scalar(
            h,
            """SELECT status='READY' AND notified_at IS NULL
          FROM platform.payment_reconciliation_inbox WHERE attempt_id=:id""",
            id=case.attempt["id"],
        )
        await enable(h)
        planned = await discover(h, case)
        case.wire.lost_ack = lost_ack
        async with at(h, planned["due_at"]):
            await wake(h, planned)
            async with restarted(case) as first, restarted(case) as second:
                workers = (first, second)
                claims = await asyncio.gather(
                    first.database.claim_job(first.worker_id),
                    second.database.claim_job(second.worker_id),
                )
                (claim,) = [
                    claim for claim in claims if claim is not None and claim.kind == WARNING
                ]
                assert claim.job_id == planned["id"]
                await asyncio.gather(
                    *(
                        worker.execute(claimed)
                        for worker, claimed in zip(workers, claims, strict=True)
                        if claimed is not None
                    )
                )
            once = await goal(h, case.hold.hold_id)
            counts = [len(case.wire.warnings)]
            await replay_and_restart(case, claim)
            counts.append(len(case.wire.warnings))
            if lost_ack:
                assert [
                    task["reason"] for task in (await owner_get(auth, tasks_url(case)))["items"]
                ] == ["DELIVERY_UNKNOWN"]
        final = await goal(h, case.hold.hold_id)
        assert final == once and counts == [1, 1]
        assert final["delivery"] == ("UNKNOWN" if lost_ack else "SENT")
        assert final["dispatch_started_at"] == planned["due_at"]
        zone = ZoneInfo(ZONE)
        visit = case.hold.visit_start.astimezone(zone)
        expiry = planned["expires_at"].astimezone(zone)
        assert final["text"] == (
            f"Сеанс удержан на {visit:%d.%m.%Y} в {visit:%H:%M} ({ZONE}). "
            f"Если ещё не внесли предоплату 500 ₽, внесите её до {expiry:%d.%m.%Y %H:%M:%S} "
            f"({ZONE}) по ссылке для этого сеанса. Если ссылка недоступна, уточните её у мастера."
        )
        assert case.wire.warnings[0]["text"] == final["text"]
        assert str(case.wire.warnings[0]["chat_id"]) == final["chat_id"]
        assert case.wire.warnings[0]["reply_parameters"] == {
            "message_id": await link_message_id(h, case.attempt),
            "allow_sending_without_reply": True,
        }
        assert case.wire.sends() == {"link": 1, "warning": 1, "confirmation": 0}
        assert shop(case) == original_shop and await domain(h) == before
        assert list(await attempts(h)) == [case.attempt]
        report(
            "unknown" if lost_ack else "unpaid",
            case,
            final,
            before_due=0,
            after_send_and_restart=counts,
        )


def tasks_url(case, business=None):
    work = case.work.selection
    return f"/api/v1/workspaces/{work.workspace_id}/businesses/{business or work.business_id}/reminder-tasks"


@pytest.mark.parametrize("payment", ["online", "manual"])
async def test_payment_between_lease_and_send_permission(
    scheduling_pg, auth, payment_webhook, payment
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        original_shop = shop(case)
        reached, release = asyncio.Event(), asyncio.Event()

        async def hold_admission(stage):
            if stage == "payment_hold_warning_before_permit":
                reached.set()
                async with asyncio.timeout(10):
                    await release.wait()

        async with at(h, planned["due_at"]), restarted(case, barrier=hold_admission) as worker:
            await wake(h, planned)
            claim = await claim_job(h, planned["id"])
            processing = asyncio.create_task(worker.execute(claim))
            try:
                async with asyncio.timeout(10):
                    await reached.wait()
                assert (
                    not case.wire.warnings
                    and (await goal(h, case.hold.hold_id))["outbox_id"] is None
                )
                if payment == "online":
                    known = case.provider.paid()
                    assert await notify(webhook, known["id"]) == 200
                    reconciliation = await worker_for(h, case.adapter)
                    assert await reconciliation.reconciliation.run_once()
                    receipt = await scalar(
                        h, "SELECT id FROM app.payment_movements WHERE kind='PAYMENT'"
                    )
                    expected_minor, status = 50000, "PAID"
                else:
                    receipt = await command_id(
                        auth,
                        case.token,
                        case.work,
                        case.hold.hold_id,
                        "payment-receipts",
                        "test-partial",
                        method="TRANSFER",
                        amount_minor=20000,
                        reason="Получено вручную",
                        acknowledge_online_risk=True,
                    )
                    expected_minor, status = 20000, "UNPAID"
                view = (await card(auth, case.work, case.hold.hold_id))["obligation"]
                assert (view["received_minor"], view["status"]) == (expected_minor, status)
                persisted = await domain(h)
                after_payment_shop = shop(case)
            finally:
                release.set()
                await processing
            assert shop(case) == after_payment_shop and await domain(h) == persisted
            once = await goal(h, case.hold.hold_id)
            assert once["skip_reason"] == "INACTIVE" and once["outbox_id"] is None
        if payment == "online":
            async with restarted(case) as confirmation, asyncio.timeout(12):
                while await confirmation.run_once():
                    pass
            booking = await assert_booked(auth, case.work, case.hold, case.day)
            assert case.wire.sends()["confirmation"] == 1
            assert after_payment_shop["get_payment"] == original_shop["get_payment"] + 1
        else:
            assert after_payment_shop == original_shop and await domain(h) == persisted
            booking = None
        await replay_and_restart(case, claim)
        assert not case.wire.warnings and case.wire.sends()["link"] == 1
        report(
            payment,
            case,
            once,
            received_minor=expected_minor,
            payment_status=status,
            movement=receipt,
            appointment=booking["appointment_id"] if booking else None,
            at_lease=0,
            after_restart=0,
            shop_before_payment=original_shop,
            shop_after_payment=after_payment_shop,
        )


async def close_window(h, case):
    assert (
        await execute(
            h,
            """UPDATE app.conversations SET last_client_inbound_at=clock_timestamp()-interval '24 hours'
           WHERE (workspace_id,id)=(CAST(:workspace AS uuid),CAST(:conversation AS uuid))""",
            workspace=case.work.selection.workspace_id,
            conversation=case.work.selection.conversation_id,
        )
        == 1
    )


async def run_due(h, case, planned):
    await wake(h, planned)
    async with restarted(case) as worker:
        claim = await claim_job(h, planned["id"])
        await worker.execute(claim)
    return claim


async def closed_window_task(h, auth, case, planned):
    before = await domain(h)
    before_shop = shop(case)
    before_probes = case.wire.probes
    await close_window(h, case)
    claim = await run_due(h, case, planned)
    await replay_and_restart(case, claim)
    (task,) = (await owner_get(auth, tasks_url(case)))["items"]
    assert task == {
        "id": str(planned["id"]),
        "kind": "PAYMENT_HOLD_WARNING",
        "reason": "ROUTE_UNAVAILABLE",
        "route_detail": "REPLY_WINDOW_EXPIRED",
        "conversation_id": case.work.selection.conversation_id,
        "client_id": case.work.selection.client_id,
        "hold_id": case.hold.hold_id,
        "obligation_id": str(case.attempt["obligation_id"]),
        "source_outbox_id": str(case.attempt["outbox_id"]),
        "assignee_user_account_id": str(UA),
    }
    assert (await owner_get(auth, tasks_url(case, BA2)))["items"] == []
    foreign = await auth.client.get(f"/api/v1/workspaces/{B}/businesses/{BB}/reminder-tasks")
    assert (foreign.status_code, foreign.json()) == (403, {"error": {"code": "ACCESS_DENIED"}})
    assert case.wire.probes == before_probes + 1 and case.wire.sends() == {
        "link": 1,
        "warning": 0,
        "confirmation": 0,
    }
    assert await domain(h) == before and shop(case) == before_shop
    row = await goal(h, case.hold.hold_id)
    assert row["skip_reason"] == "ROUTE_UNAVAILABLE" and row["outbox_id"] is None
    return task


async def test_closed_window_task_is_one_and_ceases_after_expiry(scheduling_pg, auth):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        async with at(h, planned["due_at"]):
            task = await closed_window_task(h, auth, case, planned)
        async with at(h, planned["expires_at"]):
            assert (await owner_get(auth, tasks_url(case)))["items"] == []
        report("closed-window", case, await goal(h, case.hold.hold_id), task=task, after_expiry=0)


@pytest.mark.parametrize("event", ["checking", "review", "correction"])
async def test_authoritative_payment_facts_suppress_warning(
    scheduling_pg, auth, payment_webhook, event
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        if event == "correction":
            payment = await command_id(
                auth,
                case.token,
                case.work,
                case.hold.hold_id,
                "payment-receipts",
                "test-corrected-receipt",
                method="CASH",
                amount_minor=20000,
                reason="Ручное поступление",
                acknowledge_online_risk=True,
            )
            await command_id(
                auth,
                case.token,
                case.work,
                case.hold.hold_id,
                "payment-corrections",
                "test-correction",
                payment_id=payment,
                amount_minor=20000,
                reason="Исправлена учётная запись",
            )
            expected = "UNPAID"
        else:
            known = case.provider.paid()
            if event == "review":
                known["amount"]["value"] = "300.00"
            assert await notify(webhook, known["id"]) == 200
            if event == "review":
                reconciliation = await worker_for(h, case.adapter)
                assert await reconciliation.reconciliation.run_once()
            expected = "CHECKING" if event == "checking" else "REVIEW"
        view = (await card(auth, case.work, case.hold.hold_id))["obligation"]
        assert view["status"] == expected
        if event == "correction":
            assert view["received_minor"] == 0
        before = await domain(h)
        before_shop = shop(case)
        async with at(h, planned["due_at"]):
            claim = await run_due(h, case, planned)
            await replay_and_restart(case, claim)
        final = await goal(h, case.hold.hold_id)
        assert final["skip_reason"] == "INACTIVE" and final["outbox_id"] is None
        assert not case.wire.warnings and await domain(h) == before and shop(case) == before_shop
        report(
            event, case, final, payment_status=view["status"], received_minor=view["received_minor"]
        )


@pytest.mark.parametrize("boundary", ["expiry", "released", "quiet", "human", "resume", "disabled"])
async def test_warning_requires_active_hold_policy_and_control(scheduling_pg, auth, boundary):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        display = case.attempt["expires_at"].astimezone(ZoneInfo(ZONE))
        end = display.hour * 60 + display.minute
        quiet = ((end - 15) % 1440, (end + 15) % 1440) if boundary == "quiet" else (0, 0)
        await enable(h, quiet=quiet, enabled=boundary != "disabled")
        if boundary == "disabled":
            async with restarted(case) as worker, asyncio.timeout(12):
                while await worker.run_once():
                    pass
            assert await goal(h, case.hold.hold_id) is None and not case.wire.warnings
            return
        planned = await discover(h, case)
        if boundary == "released":
            released = await release_hold(h, case.work, case.hold, "release-before-payment-warning")
            assert released.outcome == "RELEASED"
        if boundary in ("human", "resume"):
            await control(h, case.work.selection.conversation_id, "TAKEOVER")
            if boundary == "resume":
                await reconcile(h, case.work.selection.conversation_id)
                await control(h, case.work.selection.conversation_id, "RESUME")
        before = await domain(h)
        before_shop = shop(case)
        async with at(h, planned["expires_at" if boundary == "expiry" else "due_at"]):
            claim = await run_due(h, case, planned)
            await replay_and_restart(case, claim)
            tasks = (await owner_get(auth, tasks_url(case)))["items"]
            if boundary == "human":
                assert [task["reason"] for task in tasks] == ["HUMAN_REVIEW"]
                await reconcile(h, case.work.selection.conversation_id)
                await control(h, case.work.selection.conversation_id, "RESUME")
                assert not (await owner_get(auth, tasks_url(case)))["items"]
            else:
                assert not tasks
        final = await goal(h, case.hold.hold_id)
        assert final["outbox_id"] is None
        assert (
            final["skip_reason"]
            == {
                "expiry": "EXPIRED",
                "released": "INACTIVE",
                "quiet": "QUIET_HOURS",
                "human": "HUMAN_REVIEW",
                "resume": "CONTROL_CHANGED",
            }[boundary]
        )
        assert not case.wire.warnings and await domain(h) == before and shop(case) == before_shop
        report(boundary, case, final, skip=final["skip_reason"], tasks=len(tasks))


async def test_late_a_payment_preserves_b_at_1600(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    webhook, _ = payment_webhook
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        # Age the hold in the existing M8 late-payment fixture before B books.
        deadline = await shorten_hold_fixture(h, case.hold, seconds=-0.001)
        b = await accept_terms(h, auth, case.token, "NONE", fixed_price(400000))
        choice = await offer(h, b, case.day, "late-warning-other-client")
        b_hold, _ = await initial_appointment(h, b, choice, "16:00", "late-warning-b-choice")
        b_before = (await owner_booking(auth, b))["booking"]
        assert b_before["outcome"] == "CONFIRMED" and wall(b_before["visit_start"]) == "16:00"
        before_shop = shop(case)
        async with at(h, planned["expires_at"]):
            claim = await run_due(h, case, planned)
            await replay_and_restart(case, claim)
        assert shop(case) == before_shop
        assert not (await movements(h))
        known = case.provider.paid()
        assert await notify(webhook, known["id"]) == 200
        worker = await worker_for(h, case.adapter)
        async with asyncio.timeout(12):
            while await worker.run_once():
                pass
        received = await card(auth, case.work, case.hold.hold_id)
        assert (
            received["hold_status"] == "EXPIRED"
            and received["obligation"]["received_minor"] == 50000
        )
        assert datetime.fromisoformat(received["expires_at"]) == deadline
        (review,) = (await reviews(auth, case.work))["items"]
        assert review["hold_id"] == case.hold.hold_id and review["booking_issue"] == "HOLD_EXPIRED"
        assert b_before == (await owner_booking(auth, b))["booking"]
        assert (await card(auth, b, b_hold.hold_id))["obligation"] is None
        assert len(await attempts(h)) == len(await movements(h)) == 1 and case.wire.sends() == {
            "link": 1,
            "warning": 0,
            "confirmation": 0,
        }
        report(
            "late-A-NONE-B",
            case,
            await goal(h, case.hold.hold_id),
            a_review=review["id"],
            a_received_minor=50000,
            b_appointment=b_before["appointment_id"],
            b_allocation=b_before["allocation_id"],
            b_visit_start=b_before["visit_start"],
            b_checkout=0,
            b_obligation=0,
            expiry_after_fixture=deadline,
        )


@pytest.mark.parametrize("stage", ["before-permit", "after-send"])
async def test_worker_stop_recovers_only_a_pre_permit_job(scheduling_pg, auth, stage):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        before = await domain(h)
        before_shop = shop(case)
        await enable(h)
        planned = await discover(h, case)
        checkpoint = (
            "payment_hold_warning_before_permit" if stage == "before-permit" else "before_finalize"
        )

        async def crash(point):
            if point == checkpoint:
                raise SimulatedCrash

        async with at(h, planned["due_at"]):
            await wake(h, planned)
            async with restarted(case, barrier=crash, adapter_barrier=crash) as first_worker:
                claim = await claim_job(h, planned["id"])
                with pytest.raises(SimulatedCrash):
                    await first_worker.execute(claim)
            seen_before_recovery = len(case.wire.warnings)
            assert seen_before_recovery == int(stage == "after-send")
            await execute(
                h,
                "UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=:id",
                id=planned["id"],
            )
            async with restarted(case) as second:
                assert await second.database.recover_expired() == 1
                recovered = await goal(h, case.hold.hold_id)
                if stage == "before-permit":
                    assert recovered["job_status"] == "READY" and recovered["outbox_id"] is None
                    await wake(h, planned)
                    await second.execute(await claim_job(h, planned["id"]))
                else:
                    assert recovered["job_status"] == "DEAD" and recovered["delivery"] == "UNKNOWN"
                    assert [
                        item["reason"] for item in (await owner_get(auth, tasks_url(case)))["items"]
                    ] == ["DELIVERY_UNKNOWN"]
            await replay_and_restart(case, claim)
        final = await goal(h, case.hold.hold_id)
        assert final["delivery"] == ("SENT" if stage == "before-permit" else "UNKNOWN")
        assert (
            len(case.wire.warnings) == 1 and shop(case) == before_shop and await domain(h) == before
        )
        report(stage, case, final, seen_before_recovery=seen_before_recovery, after_restart=1)


@pytest.mark.parametrize("status", ["PENDING", "FAILED", "UNKNOWN"])
async def test_link_must_have_a_sent_receipt(scheduling_pg, auth, status):
    h = scheduling_pg
    if status == "PENDING":
        provider = ReconciliationWire()
        _, _, _, _, _, _, attempt, worker, adapter = await first(h, auth, provider)
        try:
            assert attempt["delivery"] == status
            await enable(h)
            # A normal claim scan sees the original checkout, without creating a warning.
            await h.kernel.claim_job("planning-with-pending-link")
            assert await goal(h, attempt["hold_id"]) is None
            assert not worker.adapter.calls
        finally:
            await adapter.aclose()
        return
    async with checkout_case(h, auth, link_outcome=status) as case:
        await enable(h)
        async with restarted(case) as worker, asyncio.timeout(12):
            while await worker.run_once():
                pass
        assert await goal(h, case.hold.hold_id) is None and not case.wire.warnings


async def test_warning_replies_to_the_correct_work_in_the_same_chat(scheduling_pg, auth):
    h = scheduling_pg
    await publish(h, terms("FIXED_DEPOSIT", fixed_price(400_000), amount=50_000))
    token = await sign_in(auth)
    conversation, intake, model, _, flower = await draft_for_size(
        h, auth, token, "20 mm", telegram=True
    )

    async def agree(request):
        url = f"{route(conversation)}/{request}"
        await price(auth, url + "/pricing", token)
        await request_assessment(auth, url + "/assessment", token)
        quote = (await read(h, auth, url))["quote"]
        await telegram_send(h, quote)
        reply = await new_reply(h, f"Принимаю {quote['code']}")
        assert reply.quote_reply.outcome == "ACCEPTED"
        return Work(url, (await read(h, auth, url))["agreement"])

    first = await agree(flower)
    model.values = dict(
        idea="bird", placement="shoulder", approximate_size="21 mm", style="linework"
    )
    model.switch = True
    await next_turn(h, intake, "Separate bird shoulder 21 mm linework")
    bird = await create_draft(auth, conversation, token, await summary(h, conversation))
    second = await agree(bird)
    assert first.selection.conversation_id == second.selection.conversation_id == str(conversation)
    assert first.selection.session_id != second.selection.session_id
    await configure_wide(h, auth, token, first)
    preview = await owner_get(auth, first.preview_url())
    await owner_post(
        auth,
        first.preview_url(),
        token,
        {
            "action": "schedule",
            "timezone": ZONE,
            "expected_version": preview["schedule_version"],
            "week": [{"weekday": n, "start_minute": 945, "end_minute": 1200} for n in range(7)],
        },
    )
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    first_hold = await hold_work(h, first, day, "flower", at="16:00")
    second_hold = await hold_work(h, second, day, "bird", at="18:00")
    wire, provider = WarningWire(), ReconciliationWire()
    async with aclosing(telegram(wire.request)) as transport:
        worker, adapter = await checkout_worker(h, provider, telegram_client=transport)
        async with aclosing(adapter):
            for work, hold, key in (
                (first, first_hold, "checkout-at-1600"),
                (second, second_hold, "checkout-at-1800"),
            ):
                opened = await open_checkout(auth, token, work, hold.hold_id, key)
                assert opened.status_code == 200
                await run_checkout(h, worker, (await attempts(h))[-1])
        first_link, second_link = await attempts(h)
        assert [row["amount_minor"] for row in (first_link, second_link)] == [50_000, 50_000]
        assert [await link_message_id(h, row) for row in (first_link, second_link)] == [
            99001,
            99002,
        ]
        assert wire.sends() == {"link": 2, "warning": 0, "confirmation": 0}
        assert wire.sent[0]["chat_id"] == wire.sent[1]["chat_id"]
        assert wire.sent[0]["text"] != wire.sent[1]["text"]
        case = SimpleNamespace(
            auth=auth,
            token=token,
            work=first,
            hold=first_hold,
            attempt=first_link,
            telegram=transport,
            provider=provider,
            wire=wire,
        )
        before, before_shop = await domain(h), shop(case)
        await enable(h)
        planned = await discover(h, case)
        bird_goal = await goal(h, second_hold.hold_id)
        async with at(h, planned["due_at"]):
            claim = await run_due(h, case, planned)
            after_send = len(wire.warnings)
            await replay_and_restart(case, claim)
        after = await goal(h, first_hold.hold_id)
        (warning,) = wire.warnings
        report(
            "r1-two-links-one-chat",
            case,
            after,
            provider_link_ids=[99001, 99002],
            reply_parameters=warning.get("reply_parameters"),
            visit_times=[str(first_hold.visit_start), str(second_hold.visit_start)],
            second_hold=second_hold.hold_id,
            second_goal=bird_goal["id"],
            before_after_restart=[0, after_send, len(wire.warnings)],
        )
        assert warning["reply_parameters"] == {
            "message_id": 99001,
            "allow_sending_without_reply": True,
        }
        assert warning["chat_id"] == wire.sent[0]["chat_id"]
        assert f"{day:%d.%m.%Y} в 16:00 ({ZONE})" in warning["text"]
        assert (
            f"{planned['expires_at'].astimezone(ZoneInfo(ZONE)):%d.%m.%Y %H:%M:%S}"
            in warning["text"]
        )
        assert (
            "предыдущ" not in warning["text"] and f"{day:%d.%m.%Y} в 18:00" not in warning["text"]
        )
        assert after["source_outbox_id"] == first_link["outbox_id"] and after["delivery"] == "SENT"
        assert await goal(h, second_hold.hold_id) == bird_goal
        assert shop(case) == before_shop and await domain(h) == before


@pytest.mark.parametrize(
    ("order", "outcome"),
    [
        pytest.param("sent-first", "SENT", id="sent-first"),
        pytest.param("pending-first", "SENT", id="pending-first"),
        pytest.param("provider-in-flight", "SENT", id="provider-in-flight"),
        pytest.param("pending-first", "PAID", id="pending-paid"),
        pytest.param("pending-first", "EXPIRED", id="pending-expired"),
        pytest.param("pending-first", "UNKNOWN", id="pending-unknown"),
    ],
)
async def test_checkout_replacement_reuses_warning_identity(scheduling_pg, auth, order, outcome):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        # The previous payment was canceled. Keep its actual SENT link receipt.
        await execute(
            h,
            """UPDATE app.payment_checkout_attempts SET status='CANCELED',
            provider_status='canceled',confirmation_url=NULL WHERE id=:id""",
            id=case.attempt["id"],
        )
        replacement = await open_checkout(
            auth,
            case.token,
            case.work,
            case.hold.hold_id,
            "replace-before-warning",
            replace_attempt_id=str(case.attempt["id"]),
        )
        assert replacement.status_code == 200 and len(await attempts(h)) == 2
        _, latest = await attempts(h)
        assert latest["id"] != case.attempt["id"] and latest["hold_id"] == case.attempt["hold_id"]
        waiting = first_claim = None
        before_timer = len(case.wire.warnings)
        if order != "sent-first":
            reached, resume = asyncio.Event(), asyncio.Event()

            async def delay():
                reached.set()
                await resume.wait()

            async def delay_delivery(stage):
                if stage == "checkout_before_send":
                    await delay()

            if order == "provider-in-flight":
                case.provider.start = delay
            else:
                case.worker.adapter.barrier = delay_delivery
            checkout = asyncio.create_task(run_checkout(h, case.worker, latest))
            try:
                async with asyncio.timeout(10):
                    await reached.wait()
                current = (await attempts(h))[-1]
                assert (current["status"], current["delivery"]) == (
                    "UNKNOWN" if order == "provider-in-flight" else "READY",
                    "PENDING",
                )
                async with at(h, planned["due_at"]):
                    first_claim = await run_due(h, case, planned)
                waiting = await goal(h, case.hold.hold_id)
                assert not case.wire.warnings
            finally:
                resume.set()
                await checkout
                case.worker.adapter.barrier = None
                case.provider.start = None
        else:
            await run_checkout(h, case.worker, latest)
        latest = (await attempts(h))[-1]
        assert latest["delivery"] == "SENT"
        if outcome == "PAID":
            await command_id(
                auth,
                case.token,
                case.work,
                case.hold.hold_id,
                "payment-receipts",
                "paid-before-replacement-warning",
                method="TRANSFER",
                amount_minor=50000,
                reason="Получено вручную",
                acknowledge_online_risk=True,
            )
            view = (await card(auth, case.work, case.hold.hold_id))["obligation"]
            assert (view["received_minor"], view["status"]) == (50000, "PAID")
        before, before_shop = await domain(h), shop(case)
        latest_message = await link_message_id(h, latest)
        next_check = (
            planned["expires_at"]
            if outcome == "EXPIRED"
            else planned["due_at"] + timedelta(minutes=3 if waiting else 0)
        )
        case.wire.lost_ack = outcome == "UNKNOWN"
        async with at(h, next_check):
            if first_claim is None:
                first_claim = await run_due(h, case, planned)
                admitted_claim = first_claim
            elif outcome == "PAID":
                # M8 can enqueue its own visit confirmation after the receipt.
                # Select the warning job to measure only M9 effects here.
                async with restarted(case) as worker:
                    admitted_claim = await claim_job(h, planned["id"])
                    await worker.execute(admitted_claim)
            elif waiting["job_status"] == "READY":
                delay = (waiting["available_at"] - datetime.now(UTC)).total_seconds()
                if delay > 0:
                    assert delay <= 10
                    await asyncio.sleep(delay + 0.02)
                async with restarted(case) as first, restarted(case) as second:
                    workers = (first, second)
                    claims = await asyncio.gather(
                        first.database.claim_job(first.worker_id),
                        second.database.claim_job(second.worker_id),
                    )
                    (admitted_claim,) = [
                        claim for claim in claims if claim is not None and claim.kind == WARNING
                    ]
                    assert admitted_claim.job_id == planned["id"]
                    await asyncio.gather(
                        *(
                            worker.execute(claim)
                            for worker, claim in zip(workers, claims, strict=True)
                            if claim is not None
                        )
                    )
            else:
                admitted_claim = first_claim
            after_delivery = len(case.wire.warnings)
            async with restarted(case) as worker:
                for claim in (first_claim, admitted_claim):
                    with pytest.raises(MessagingError) as stale:
                        await worker.execute(claim)
                    assert stale.value.code == Code.STALE_CLAIM
                if outcome != "PAID":
                    await worker.run_once()
        after = await goal(h, case.hold.hold_id)
        report(
            f"r1-replacement-{order}",
            case,
            after,
            previous_link=case.attempt["outbox_id"],
            replacement_link=latest["outbox_id"],
            replacement_message=latest_message,
            test_outcome=outcome,
            while_pending=waiting["job_status"] if waiting else None,
            pending_skip_reason=waiting["skip_reason"] if waiting else None,
            before_after_restart=[before_timer, after_delivery, len(case.wire.warnings)],
        )
        if waiting:
            assert waiting["id"] == planned["id"]
            assert waiting["job_status"] == "READY" and waiting["skip_reason"] is None
            assert waiting["source_outbox_id"] == planned["source_outbox_id"]
        assert after["id"] == planned["id"]
        assert after["expires_at"] == case.attempt["expires_at"]
        if outcome in {"SENT", "UNKNOWN"}:
            assert (after["source_attempt_id"], after["source_outbox_id"], after["delivery"]) == (
                latest["id"],
                latest["outbox_id"],
                outcome,
            )
            assert [before_timer, after_delivery, len(case.wire.warnings)] == [0, 1, 1]
            assert (
                case.wire.warnings[0]["reply_parameters"]["message_id"] == latest_message == 99002
            )
        else:
            reason = "INACTIVE" if outcome == "PAID" else "EXPIRED"
            assert (after["delivery"], after["job_status"], after["skip_reason"]) == (
                None,
                "DEAD",
                reason,
            )
            assert [before_timer, after_delivery, len(case.wire.warnings)] == [0, 0, 0]
        assert shop(case) == before_shop and await domain(h) == before


async def test_warning_cannot_follow_a_foreign_client_in_the_same_business(scheduling_pg, auth):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        other = await accept_terms(h, auth, case.token, "NONE", fixed_price(400000))
        assert other.selection.client_id != case.work.selection.client_id
        await execute(
            h,
            """UPDATE platform.payment_hold_warnings SET client_id=:client,conversation_id=:conversation
                  WHERE id=:id""",
            client=other.selection.client_id,
            conversation=other.selection.conversation_id,
            id=planned["id"],
        )
        async with at(h, planned["due_at"]):
            claim = await run_due(h, case, planned)
            await replay_and_restart(case, claim)
            assert (await owner_get(auth, tasks_url(case)))["items"] == []
        final = await goal(h, case.hold.hold_id)
        assert final["outbox_id"] is None and final["skip_reason"] == "INACTIVE"
        assert not case.wire.warnings
        report("same-business-other-client", case, final, other_client=other.selection.client_id)


async def test_upgrade_with_existing_checkout_is_disabled_until_explicit_policy(
    scheduling_pg, auth
):
    h = scheduling_pg
    await _migrate("downgrade", "0048")
    h.schema_revision = "0048"
    try:
        async with checkout_case(h, auth) as case:
            before = await domain(h)
            original_link = dict(case.attempt)
            await _migrate("upgrade", "0049")
            h.schema_revision = "0049"
            async with restarted(case) as worker, asyncio.timeout(12):
                while await worker.run_once():
                    pass
            assert await goal(h, case.hold.hold_id) is None
            assert before == await domain(h) and [original_link] == list(
                map(dict, await attempts(h))
            )
            assert case.wire.sends() == {"link": 1, "warning": 0, "confirmation": 0}
            await enable(h)
            planned = await discover(h, case)
            assert str(planned["hold_id"]) == case.hold.hold_id
            report("0048-to-0049", case, planned, default_warnings=0)
    finally:
        if h.schema_revision != "0049":
            await _migrate("upgrade", "0049")
            h.schema_revision = "0049"
