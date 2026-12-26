"""M9.1A through booking, PostgreSQL, the durable worker and Telegram's test wire."""

import asyncio
import json
import os
from contextlib import aclosing, asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.ai.contracts import AdapterResponse, Cost, Usage
from asm.client_payments.checkout import Checkout
from asm.client_payments.yookassa import YooKassa
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase, worker_active
from asm.messaging.errors import Code, MessagingError
from asm.messaging.http_service import OwnerMessagingService
from asm.messaging.worker import Worker
from asm.scheduling.commands import AppointmentResult
from asm.telegram.adapter import TelegramRefresher
from m7_scheduling_fixtures import POLICY, booking_contract
from m8_payment_checkout_fixtures import (
    SHOP,
    ProviderWire,
    SimulatedCrash,
    accept_telegram_agreement,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from test_auth_postgres import cookie
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import claim_job, control, incoming, owner, scalar
from test_m3_1_turns_postgres import wait_due
from test_m4_agent import config
from test_m4_delivery_postgres import application, run_turn
from test_m4_reply_rights_postgres import connection, telegram
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m6_pricing_postgres import publish, sign_in
from test_m6_quote_acceptance_postgres import process, telegram_inbox, tg_reply
from test_m7_scheduling_holds_postgres import offer, pick
from test_m7_scheduling_intents_postgres import approval_pg as approval_pg
from test_m7_scheduling_intents_postgres import assessment_pg as assessment_pg
from test_m7_scheduling_intents_postgres import auth as auth
from test_m7_scheduling_intents_postgres import db as db
from test_m7_scheduling_intents_postgres import intake_pg as intake_pg
from test_m7_scheduling_intents_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m7_scheduling_intents_postgres import pricing_pg as pricing_pg
from test_m7_scheduling_intents_postgres import scheduling_pg as scheduling_pg
from test_m7_scheduling_intents_postgres import search_pg as search_pg
from test_m7_scheduling_intents_postgres import seeded as seeded
from test_m7_scheduling_intents_postgres import service_request_pg as service_request_pg
from test_m7_scheduling_reschedule_postgres import cancel, submit
from test_tenancy_postgres import BA, BB, UA, A, B

pytestmark = pytest.mark.integration
ZONE = ZoneInfo("Europe/Moscow")
PREFIX = "Напоминание о визите: "


class TelegramWire:
    def __init__(self):
        self.sent = []
        self.probes = 0
        self.lost_ack = False
        self.lost_ack_texts = set()
        self.before_probe = None
        self.can_reply = True
        self.connections = {EXTERNAL}

    @property
    def reminders(self):
        return [body for body in self.sent if body["text"].startswith(PREFIX)]

    async def request(self, request):
        assert not worker_active()
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content)
        connection_id = body["business_connection_id"]
        assert connection_id in self.connections
        if method == "getBusinessConnection":
            self.probes += 1
            if self.before_probe is not None:
                before_probe, self.before_probe = self.before_probe, None
                await before_probe()
            observation = connection(reply=self.can_reply).json()
            observation["result"]["id"] = connection_id
            return httpx.Response(200, json=observation)
        assert method == "sendMessage"
        self.sent.append(body)
        if body["text"] in self.lost_ack_texts or (
            self.lost_ack and body["text"].startswith(PREFIX)
        ):
            raise httpx.ReadTimeout(
                "Lost response after the test transport accepted the message", request=request
            )
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "message_id": 99000 + len(self.sent),
                    "chat": {"id": int(body["chat_id"]), "type": "private"},
                    "business_connection_id": connection_id,
                },
            },
        )


async def execute(h, sql, **params):
    async with h.migrator.begin() as conn:
        return (await conn.execute(text(sql), params)).rowcount


async def enable_policy(
    h,
    *,
    workspace=A,
    business=BA,
    actor=UA,
    zone=ZONE,
    quiet=(0, 0),
    interval=60,
    lead=30,
    late=10,
    legacy=False,
):
    settings = (
        ""
        if legacy
        else ",policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes"
    )
    values = "" if legacy else ",:zone,:quiet_start,:quiet_end,:interval"
    await execute(
        h,
        f"""INSERT INTO platform.appointment_reminder_policies(
          workspace_id,business_id,revision,enabled,lead_minutes,late_minutes,owner_user_account_id{settings})
          VALUES(:workspace,:business,1,true,:lead,:late,:actor{values})""",
        workspace=workspace,
        business=business,
        actor=actor,
        lead=lead,
        late=late,
        zone=zone.key,
        quiet_start=quiet[0],
        quiet_end=quiet[1],
        interval=interval,
    )


async def configure_calendar(auth, token, work, *, start_minute=945, horizon=14, step=15):
    preview = await owner_get(auth, work.preview_url())
    schedule = await owner_post(
        auth,
        work.preview_url(),
        token,
        {
            "action": "schedule",
            "timezone": ZONE.key,
            "expected_version": preview["schedule_version"],
            "week": [
                {"weekday": idx, "start_minute": start_minute, "end_minute": 1200}
                for idx in range(7)
            ],
        },
    )
    await owner_post(
        auth,
        work.preview_url(),
        token,
        POLICY
        | {
            "buffer_before_minutes": 15,
            "horizon_days": horizon,
            "step_minutes": step,
            "expected_version": schedule["schedule_version"],
        },
    )


async def new_agreement(h, auth):
    token = await sign_in(auth)
    await publish(h, booking_contract("NONE"))
    return token, await accept_telegram_agreement(h, auth, token)


async def setup_agreement(h, auth, *, enabled, start_minute=945, horizon=14, step=15):
    token, work = await new_agreement(h, auth)
    await configure_calendar(
        auth, token, work, start_minute=start_minute, horizon=horizon, step=step
    )
    if enabled:
        await enable_policy(h)
    return work


async def book(h, work, transport, *, time="16:00", day=None, key="m9-available"):
    conversation = UUID(work.selection.conversation_id)
    day = day or (datetime.now(ZONE).date() + timedelta(days=1))
    offered = await offer(h, work, day, key)
    option = next(
        opt for opt in offered.options if opt.visit_start.astimezone(ZONE).strftime("%H:%M") == time
    )
    inbound = tg_reply(h, f"Выбираю окно на {option.visit_start.astimezone(ZONE):%d.%m %H:%M}")
    receipt = await telegram_inbox(h, inbound)
    processed = await process(h, receipt)
    assert processed.message_id is not None
    option_id, selection_key = UUID(option.option_id), str(receipt.inbox_id)
    booked = await pick(h, work, option_id, selection_key)
    assert isinstance(booked, AppointmentResult) and booked.outcome == "CONFIRMED"

    # The automated M7 scheduling dialog is CONTROLLED-only. Use its scoped
    # booking command and deliver the confirmation from the resulting facts
    # through the existing synthetic Telegram reply path.
    value = f"Визит подтверждён. {booked.visit_start.astimezone(ZONE):%d.%m.%Y %H:%M} ({ZONE.key})."
    adapter_result = AdapterResponse(
        kind="OUTPUT",
        output_json=json.dumps(
            {"kind": "reply", "text": value, "reason": None}, ensure_ascii=False
        ),
        usage=Usage(input_tokens=50, output_tokens=25),
        cost=Cost(status="CONFIRMED", amount=Decimal("0.01"), currency=config().limits.currency),
    )
    turn = await scalar(
        h,
        """SELECT turn_id FROM app.conversation_turn_messages
        WHERE workspace_id=:ws AND message_id=:message""",
        ws=A,
        message=processed.message_id,
    )
    await wait_due(h, turn)
    group_job = await scalar(
        h,
        """SELECT j.id FROM platform.messaging_jobs j JOIN app.conversation_turns t
          ON (t.workspace_id,t.id,t.revision)=(j.workspace_id,j.turn_id,j.turn_revision)
          WHERE t.id=:turn AND j.step='GROUP' AND j.status='READY'""",
        turn=turn,
    )
    grouped = await h.kernel.process_turn(await claim_job(h, group_job))
    assert grouped.code == "GROUPED"
    source = await scalar(
        h,
        """SELECT id FROM platform.messaging_jobs WHERE workspace_id=:ws
        AND turn_id=:turn AND turn_revision=:rev AND step='TEST_CONSUME'""",
        ws=A,
        turn=turn,
        rev=grouped.turn_revision,
    )
    worker, model = application(h, (adapter_result,), telegram=transport)
    _, confirmation = await run_turn(h, worker, await claim_job(h, source))
    assert len(model.requests) == 1 and confirmation["selected_kind"] == "reply"
    await worker.execute(await claim_job(h, confirmation["send_job_id"]))
    await drain(worker)
    outbox = confirmation["outbox_id"]
    assert await scalar(h, "SELECT status FROM app.outbox_events WHERE id=:id", id=outbox) == "SENT"
    assert (
        await scalar(h, "SELECT control_mode FROM app.conversations WHERE id=:id", id=conversation)
        == "AI"
    )
    assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
    assert (await pick(h, work, option_id, selection_key)).appointment_id == booked.appointment_id
    return booked, inbound, outbox, h.intake_scope["chat"], worker


async def drain(worker):
    async with asyncio.timeout(12):
        while await worker.run_once():
            pass


async def facts(h, appointment, *, paid=False):
    (row,) = await query(
        h,
        """SELECT a.id,a.status,a.visit_start,a.visit_end,a.allocation_id,
      a.hold_id,h.expires_at AS hold_expires_at,lower(l.occupied) AS busy_start,l.released_at,
      (SELECT count(*) FROM app.payment_obligations) AS obligations,
      (SELECT count(*) FROM app.payment_checkout_attempts) AS payment_attempts,
      (SELECT count(*) FROM app.payment_movements) AS payment_movements,
      (SELECT count(*) FROM platform.manual_payment_movements) AS manual_payment_movements
      FROM app.appointments a
      JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(a.workspace_id,a.business_id,a.hold_id)
      JOIN app.resource_allocations l ON (l.workspace_id,l.business_id,l.id)=(a.workspace_id,a.business_id,a.allocation_id)
      WHERE a.id=:appointment""",
        appointment=appointment,
    )
    assert paid or all(
        row[field] == 0
        for field in (
            "obligations",
            "payment_attempts",
            "payment_movements",
            "manual_payment_movements",
        )
    )
    return dict(row)


async def reminder(h, appointment):
    (row,) = await query(
        h,
        """SELECT r.id,r.appointment_id,r.due_at,r.expires_at,r.policy_revision,r.message_id,
      r.skip_reason,b.id AS outbox_id,b.status AS delivery,j.status AS job_status,j.available_at,j.attempt_count,
      b.provider_message_id,m.text,m.provider_chat_id
      FROM platform.appointment_reminders r JOIN platform.messaging_jobs j
        ON (j.workspace_id,j.id)=(r.workspace_id,r.id)
      LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
      LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(r.workspace_id,r.message_id)
      WHERE r.appointment_id=:appointment""",
        appointment=appointment,
    )
    return row


@asynccontextmanager
async def reach_due(h, planned, *, at=None, extra=(), ready=True, freeze_telegram=True):
    # Freeze the reminder and Telegram rights checks at the same due_at.
    # Preserve the actual window predicate and same-transaction observation.
    instant = (at or planned["due_at"]).astimezone(UTC).isoformat()
    signatures = {"platform.appointment_reminder_now()": 1}
    if freeze_telegram:
        signatures.update(
            {
                "platform.telegram_save_observation(uuid,uuid,bigint,bigint,jsonb)": 1,
                "platform.telegram_can_send(uuid,uuid,uuid,boolean)": 2,
            }
        )
    originals = []
    async with h.migrator.begin() as conn:
        for signature, reads in signatures.items():
            sql = (
                await conn.execute(
                    text("SELECT pg_get_functiondef(to_regprocedure(:signature))"),
                    {"signature": signature},
                )
            ).scalar_one()
            assert sql.count("clock_timestamp()") == reads
            originals.append(sql)
            await conn.execute(text(sql.replace("clock_timestamp()", f"'{instant}'::timestamptz")))
        # Claiming and lease recovery continue to use PostgreSQL's real clock.
        if ready:
            for goal in (planned, *extra):
                result = await conn.execute(
                    text("""UPDATE platform.messaging_jobs SET available_at=clock_timestamp()
                    WHERE id=:job AND status='READY'"""),
                    {"job": goal["id"]},
                )
                assert result.rowcount == 1
    try:
        yield
    finally:
        async with h.migrator.begin() as conn:
            for sql in reversed(originals):
                await conn.execute(text(sql))


@asynccontextmanager
async def fresh_worker(wire, provider, *, barrier=None, via_factory=False):
    engine = create_async_engine(os.environ["ASM_DATABASE_URL"], hide_parameters=True)
    async with (
        aclosing(telegram(wire.request)) as transport,
        aclosing(
            YooKassa(environment="TEST", transport=httpx.MockTransport(provider.call))
        ) as payment,
    ):
        database = MessagingDatabase(engine, environment="TEST")
        adapter = ControlledAdapter(environment="TEST", barrier=barrier)
        if via_factory:
            worker, _ = application(
                SimpleNamespace(kernel=database, schema_revision="0062"),
                adapter=adapter,
                telegram=transport,
            )
        else:
            worker = Worker(
                database, adapter, telegram=transport, checkout=Checkout(database, payment)
            )
        try:
            yield worker
        finally:
            await engine.dispose()


async def owner_review(h, appointment):
    return await owner(
        h,
        "SELECT platform.appointment_reminder_review(:business,:appointment)",
        business=BA,
        appointment=appointment,
    )


async def service_job(h, worker, job):
    # Exercise the normal claim, execution and scheduling interfaces.
    async with asyncio.timeout(12):
        while (
            await scalar(h, "SELECT status FROM platform.messaging_jobs WHERE id=:id", id=job)
            == "READY"
        ):
            if not await worker.run_once():
                await asyncio.sleep(0.02)


def evidence(case, **data):
    print("M9.1A", json.dumps({"case": case, **data}, ensure_ascii=False, default=str), flush=True)


@pytest.mark.parametrize(
    "case",
    [
        "sent",
        "cancelled",
        "human",
        "foreign-client",
        "foreign-workspace",
        "closing-boundary",
        "closed-window",
        "reply-forbidden",
        "lost-response",
        "crash-before-finalize",
    ],
)
async def test_m9_appointment_reminder(scheduling_pg, auth, case):
    h = scheduling_pg
    provider = ProviderWire()
    wire = TelegramWire()
    async with aclosing(telegram(wire.request)) as transport:
        work = await setup_agreement(h, auth, enabled=True)
        async with aclosing(
            YooKassa(environment="TEST", transport=httpx.MockTransport(provider.call))
        ) as payment:
            assert await Checkout(h.kernel, payment).register((SHOP,)) == 1
        payment_before = list(provider.requests)
        booked, inbound, confirmation_outbox, recipient, factory_worker = await book(
            h, work, transport
        )
        confirmation_probes = wire.probes
        conversation = UUID(work.selection.conversation_id)
        appointment = UUID(booked.appointment_id)
        original = await facts(h, appointment)
        assert original["busy_start"].astimezone(ZONE).strftime("%H:%M") == "15:45"
        assert original["visit_start"].astimezone(ZONE).strftime("%H:%M") == "16:00"

        planned = await reminder(h, appointment)
        assert planned["policy_revision"] == 1 and planned["job_status"] == "READY"
        assert (
            planned["due_at"]
            == planned["available_at"]
            == original["visit_start"] - timedelta(minutes=30)
        )
        assert planned["due_at"].astimezone(ZONE).strftime("%H:%M") == "15:30"
        assert planned["message_id"] is planned["outbox_id"] is None
        assert len(wire.sent) == 1
        assert wire.reminders == []
        assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
        assert await reminder(h, appointment) == planned
        assert await h.kernel.claim_job("m9-before-due") is None
        assert wire.reminders == []

        if case == "cancelled":
            assert (await submit(h, cancel(work, booked))).outcome == "CANCELLED"
        elif case == "human":

            async def take_over():
                await control(h, conversation, "TAKEOVER")

            # Change authority while the out-of-transaction rights probe is in flight.
            wire.before_probe = take_over
        elif case == "foreign-client":
            _, _, other = await incoming(
                h, 3373, provider="TELEGRAM", chat="2001001", sender="2001001"
            )
            assert other != conversation and recipient != "2001001"
            assert (
                await execute(
                    h,
                    """UPDATE platform.appointment_reminders r
              SET client_id=c.client_id,identity_id=c.identity_id,conversation_id=c.id,chat_id=c.provider_chat_id
              FROM app.conversations c WHERE r.id=:id AND c.id=:other""",
                    id=planned["id"],
                    other=other,
                )
                == 1
            )
        elif case == "foreign-workspace":
            _, _, other = await incoming(
                h,
                3379,
                bot_identity="bot-b",
                external_connection_id="conn-b",
                chat_id="foreign-workspace",
                sender_id="foreign-workspace",
            )
            (foreign,) = await query(
                h, "SELECT * FROM app.conversations WHERE id=:other", other=other
            )
            assert foreign["workspace_id"] == B
            with pytest.raises(IntegrityError):
                await execute(
                    h,
                    """UPDATE platform.appointment_reminders SET workspace_id=:ws,business_id=:business
                  WHERE id=:id""",
                    ws=B,
                    business=BB,
                    id=planned["id"],
                )
            await execute(
                h,
                "UPDATE platform.messaging_jobs SET available_at=clock_timestamp() WHERE id=:id",
                id=planned["id"],
            )
            claim = await claim_job(h, planned["id"])
            async with fresh_worker(wire, provider) as worker:
                with pytest.raises(MessagingError) as error:
                    await worker.execute(
                        claim.model_copy(
                            update={"workspace_id": B, "connection_id": foreign["connection_id"]}
                        )
                    )
                assert error.value.code == Code.STALE_CLAIM
            assert not wire.reminders and (await reminder(h, appointment))["message_id"] is None
            assert wire.probes == confirmation_probes
            assert await facts(h, appointment) == original and provider.requests == payment_before
            evidence(
                case,
                appointment=appointment,
                intent=planned["id"],
                hold=original["hold_id"],
                hold_expires=original["hold_expires_at"],
                rights_calls=0,
                send_calls=0,
                movements=0,
                payment_calls=0,
            )
            return

        async def stop_after_send(name):
            if name == "before_finalize":
                raise SimulatedCrash

        window_rejections = {"closing-boundary", "closed-window", "reply-forbidden"}
        inbound_age = {
            "closing-boundary": timedelta(hours=24),
            "closed-window": timedelta(hours=25),
        }.get(case, timedelta(hours=24) - timedelta(seconds=1))
        last_inbound = planned["due_at"] - inbound_age
        wire.can_reply = case != "reply-forbidden"
        wire.lost_ack = case in {"lost-response", "crash-before-finalize"}
        console = None
        async with reach_due(h, planned):
            assert (
                await execute(
                    h,
                    """UPDATE app.conversations SET last_client_inbound_at=:last_inbound
                    WHERE workspace_id=:ws AND id=:id""",
                    last_inbound=last_inbound,
                    ws=A,
                    id=conversation,
                )
                == 1
            )
            assert (
                await scalar(
                    h,
                    """SELECT platform.appointment_reminder_now()-last_client_inbound_at
                FROM app.conversations WHERE workspace_id=:ws AND id=:id""",
                    ws=A,
                    id=conversation,
                )
                == inbound_age
            )

            if case == "crash-before-finalize":
                async with fresh_worker(wire, provider, barrier=stop_after_send) as worker:
                    with pytest.raises(SimulatedCrash):
                        await service_job(h, worker, planned["id"])
                assert (await reminder(h, appointment))["delivery"] == "DISPATCHING"
                await execute(
                    h,
                    """UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second'
                    WHERE id=:id""",
                    id=planned["id"],
                )
            else:
                # This is the same worker assembled by create_worker as for the confirmation.
                await service_job(h, factory_worker, planned["id"])

            before_restart = await reminder(h, appointment)
            sends_before_restart = len(wire.reminders)
            probes_before_restart = wire.probes
            assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
            async with fresh_worker(wire, provider, via_factory=case == "sent") as restarted:
                assert await restarted.database.recover_expired() == int(
                    case == "crash-before-finalize"
                )
                await drain(restarted)
            assert len(wire.reminders) == sends_before_restart
            assert wire.probes == probes_before_restart
            result = await reminder(h, appointment)
            review = await owner_review(h, appointment)
            assert await owner_review(h, appointment) == review
            if case in window_rejections:
                service = OwnerMessagingService(auth.service, "TEST", TelegramRefresher(transport))
                before_console = (wire.probes, len(wire.sent))
                with pytest.raises(MessagingError) as error:
                    await service.send(cookie(auth), A, conversation, "Проверка окна", "m9-console")
                assert error.value.code == Code.NOT_ALLOWED
                assert (
                    await scalar(
                        h,
                        """SELECT count(*) FROM platform.messaging_command_receipts
                        WHERE workspace_id=:ws AND idempotency_key='m9-console'""",
                        ws=A,
                    )
                    == 0
                )
                console = {
                    "result": error.value.code.value,
                    "rights_calls": wire.probes - before_console[0],
                    "send_calls": len(wire.sent) - before_console[1],
                }
                assert (console["rights_calls"], console["send_calls"]) == (1, 0)

        expected_reason = {
            "cancelled": "CANCELLED",
            "human": "HUMAN_REVIEW",
            "foreign-client": "RECIPIENT_MISMATCH",
        }.get(case, "ROUTE_UNAVAILABLE" if case in window_rejections else None)
        rights_calls = probes_before_restart - confirmation_probes
        assert result["skip_reason"] == expected_reason, (
            f"age={inbound_age} probe={rights_calls} send={sends_before_restart} "
            f"job={result['job_status']} outbox={result['outbox_id']} task={review}"
        )
        assert rights_calls == (0 if case in {"cancelled", "foreign-client"} else 1)
        assert (result["id"], result["message_id"], result["outbox_id"]) == (
            before_restart["id"],
            before_restart["message_id"],
            before_restart["outbox_id"],
        )
        if expected_reason:
            assert sends_before_restart == 0
            assert result["message_id"] is result["outbox_id"] is None
            assert result["job_status"] == ("SUCCEEDED" if case == "cancelled" else "DEAD")
        else:
            assert sends_before_restart == 1
            assert result["delivery"] == ("SENT" if case == "sent" else "UNKNOWN")
            local_date = original["visit_start"].astimezone(ZONE).strftime("%d.%m.%Y")
            expected = f"{PREFIX}{local_date} 16:00 ({ZONE.key})."
            assert result["text"] == expected and result["provider_chat_id"] == recipient
            assert wire.reminders == [
                {"business_connection_id": EXTERNAL, "chat_id": recipient, "text": expected}
            ]

        review_reason = (
            expected_reason
            if case == "human" or case in window_rejections
            else ("UNKNOWN" if case in {"lost-response", "crash-before-finalize"} else None)
        )
        assert (review["reason"] if review else None) == review_reason
        if review:
            assert review["id"] == str(planned["id"]) and review["appointment_id"] == str(
                appointment
            )
            assert review["assignee_user_account_id"] == str(UA)

        before_confirmation = confirmation_outbox
        assert len(wire.sent) == 1 + sends_before_restart
        assert [
            body["chat_id"] for body in wire.sent if body["text"].startswith("Визит подтверждён.")
        ] == [recipient]
        assert (
            await scalar(
                h, "SELECT status FROM app.outbox_events WHERE id=:id", id=before_confirmation
            )
            == "SENT"
        )
        after = await facts(h, appointment)
        if case == "cancelled":
            assert after["status"] == "CANCELLED" and after["released_at"] is not None
            after |= {"status": "CONFIRMED", "released_at": None}
        assert after == original and provider.requests == payment_before
        evidence(
            case,
            confirmation_outbox=before_confirmation,
            confirmation_calls=1,
            confirmation_rights_calls=confirmation_probes,
            recipient=recipient,
            appointment=appointment,
            visit=original["visit_start"].astimezone(ZONE),
            buffer_starts=original["busy_start"].astimezone(ZONE),
            allocation=original["allocation_id"],
            hold=original["hold_id"],
            hold_expires=original["hold_expires_at"],
            due=planned["due_at"].astimezone(ZONE),
            last_inbound=last_inbound.astimezone(ZONE),
            inbound_age_seconds=int(inbound_age.total_seconds()),
            intent=result["id"],
            message=result["message_id"],
            outbox=result["outbox_id"],
            payload=result["text"],
            rights_calls=rights_calls,
            send_calls=sends_before_restart,
            after_restart=len(wire.reminders),
            reason=expected_reason,
            owner_task=review,
            delivery=result["delivery"],
            movements=0,
            payment_calls=0,
            console=console,
        )


async def test_m9_upgrade_preserves_existing_appointment_with_reminders_off(scheduling_pg, auth):
    h = scheduling_pg
    wire = TelegramWire()
    async with aclosing(telegram(wire.request)) as transport:
        await _migrate("downgrade", "0044")
        try:
            work = await setup_agreement(h, auth, enabled=False)
            booked, inbound, _, _, _ = await book(h, work, transport)
            appt = UUID(booked.appointment_id)
            before = await facts(h, appt)
        finally:
            await _migrate("upgrade", "0046")
            await _migrate("upgrade", "0062")
        assert (await telegram_inbox(h, inbound)).code == "DUPLICATE"
        assert await facts(h, appt) == before
        assert await scalar(h, "SELECT count(*) FROM platform.appointment_reminders") == 0
        assert await h.kernel.claim_job("m9-after-upgrade") is None
        assert not wire.reminders
        evidence(
            "0044-to-0046",
            appointment=appt,
            allocation=before["allocation_id"],
            hold=before["hold_id"],
            hold_expires=before["hold_expires_at"],
            reminders=0,
            send_calls=0,
            movements=0,
        )
