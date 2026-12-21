"""Exercise the paid-confirmation boundary through the runtime role and worker."""

from contextlib import aclosing, asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from generic_pg_schema import assert_schema, current_snapshot
from m7_scheduling_fixtures import ZONE
from m8_payment_checkout_fixtures import (
    SimulatedCrash,
    accept_telegram_work,
    checkout_worker,
    open_checkout,
    run_checkout,
)
from m8_payment_obligation_fixtures import hold_work
from m11_2b_d2_fixtures import confirmation_context
from sqlalchemy import text
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, control, policy, reconcile, scalar
from test_m4_reply_rights_postgres import telegram
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m6_quote_acceptance_postgres import new_reply, telegram_inbox, tg_reply
from test_m7_scheduling_reschedule_postgres import cancel, move, option_at, reschedule_offer, submit
from test_m8_paid_hold_postgres import assert_booked, job_and_outbox
from test_m8_payment_checkout_postgres import attempts
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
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
from test_m9_3_reminder_route_r2_postgres import outbox
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_appointment_reminder_postgres import TelegramWire, execute, fresh_worker
from test_tenancy_postgres import A

pytestmark = pytest.mark.integration
COVERAGE = "CONTEXT_COVERAGE_REQUIRED"


async def add_history(h, conversation, count):
    # Pad the isolated regression history. D2 obtains every row from the normal journey.
    assert count >= 0
    assert (
        await execute(
            h,
            """INSERT INTO app.messages(workspace_id,conversation_id,connection_id,provider_chat_id,
                    direction,content_type,text,occurred_at)
           SELECT c.workspace_id,c.id,c.connection_id,c.provider_chat_id,
                    'OUTBOUND','TEXT','Earlier synthetic message',clock_timestamp()
           FROM app.conversations c CROSS JOIN generate_series(1,:count)
           WHERE (c.workspace_id,c.id)=(:ws,:conversation)""",
            ws=A,
            conversation=conversation,
            count=count,
        )
        == count
    )


@asynccontextmanager
async def paid_confirmation(h, auth, webhook, previous=16, disposition="CANONICAL_SUFFICIENT"):
    token, work = await accept_telegram_work(h, auth)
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
    conversation = UUID(work.selection.conversation_id)
    connection = await scalar(
        h, "SELECT connection_id FROM app.conversations WHERE id=:id", id=conversation
    )
    if (
        await scalar(h, "SELECT control_mode FROM app.conversations WHERE id=:id", id=conversation)
        == "AI"
    ):
        await control(h, conversation, "TAKEOVER")
    await execute(
        h,
        "UPDATE platform.telegram_connection_state SET material_enabled=true WHERE connection_id=:id",
        id=connection,
    )
    await policy(h, connection)
    await reconcile(h, conversation, disposition=disposition)
    await control(h, conversation)

    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold = await hold_work(h, work, day, "context-hold", at="16:00")
    wire, provider = TelegramWire(), ReconciliationWire()
    async with aclosing(telegram(wire.request)) as transport:
        worker, adapter = await checkout_worker(h, provider, telegram_client=transport)
        async with aclosing(adapter):
            assert (
                await open_checkout(auth, token, work, hold.hold_id, "context-checkout")
            ).status_code == 200
            (attempt,) = await attempts(h)
            await run_checkout(h, worker, attempt)
            assert (await attempts(h))[0]["delivery"] == "SENT"

            history = await confirmation_context(h, conversation)
            await add_history(h, conversation, previous - history["messages"])
            assert (await confirmation_context(h, conversation))["messages"] == previous
            payment = provider.paid()
            assert await notify(webhook, payment["id"]) == 200
            assert await (await worker_for(h, adapter)).reconciliation.run_once()
            apply_job = await scalar(
                h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'"
            )
            await worker.execute(await claim_job(h, apply_job))
            booking = await assert_booked(auth, work, hold, day)
            (pending,) = await job_and_outbox(h)
            initial = await outbox(h, pending["outbox_id"])
            assert (initial["status"], initial["job_status"], initial["attempt_id"]) == (
                "PENDING",
                "READY",
                None,
            )
            yield SimpleNamespace(
                conversation=conversation,
                work=work,
                day=day,
                booking=SimpleNamespace(**booking),
                worker=worker,
                wire=wire,
                provider=provider,
                initial=initial,
                payment=payment,
            )


async def run_confirmation(h, case, *, worker=None):
    await (worker or case.worker).execute(await claim_job(h, case.initial["job_id"]))
    result = await outbox(h, case.initial["id"])
    assert all(result[field] == case.initial[field] for field in ("id", "job_id", "message_id"))
    return result


@pytest.mark.parametrize(
    "previous,disposition,blockers,delivery",
    [
        (15, "CANONICAL_SUFFICIENT", [], "SENT"),
        (16, "CANONICAL_SUFFICIENT", [COVERAGE], "SENT"),
        (17, "CANONICAL_SUFFICIENT", [COVERAGE], "FAILED"),
        (17, "OWNER_TEXT", [], "SENT"),
    ],
)
async def test_history_boundary(
    scheduling_pg, auth, payment_webhook, previous, disposition, blockers, delivery
):
    h = scheduling_pg
    async with paid_confirmation(h, auth, payment_webhook[0], previous, disposition) as case:
        state = await confirmation_context(h, case.conversation)
        assert (
            state["messages"] == previous + 1
            and state["latest_message"] == case.initial["message_id"]
        )
        assert (state["policy"], state["disposition"], state["blockers"]) == (
            "ON",
            disposition,
            blockers,
        )
        assert state["coverage"] == (
            "OWNER_TEXT"
            if disposition == "OWNER_TEXT"
            else "CANONICAL_TRUNCATED"
            if blockers
            else "CANONICAL_COMPLETE"
        )
        admission = await scalar(
            h, "SELECT platform.human_context_admission(:ws,:c,NULL)", ws=A, c=case.conversation
        )
        assert admission == (COVERAGE if blockers else "CURRENT")
        probes, sends = case.wire.probes, len(case.wire.sent)
        result = await run_confirmation(h, case)
        if delivery == "SENT":
            assert (result["status"], result["job_status"]) == ("SENT", "SUCCEEDED")
            assert case.wire.probes == probes + 1
            [sent] = case.wire.sent[sends:]
            assert str(sent["chat_id"]) == result["provider_chat_id"]
            assert (
                sent["text"]
                == result["text"]
                == f"Запись подтверждена на {case.day:%d.%m.%Y} 16:00 ({ZONE})."
            )
        else:
            assert (result["status"], result["job_status"], result["attempt_id"]) == (
                "FAILED",
                "DEAD",
                None,
            )
            assert case.wire.probes == probes and len(case.wire.sent) == sends


@pytest.mark.parametrize(
    "change", ["another_last", "pending_input", "changed_text", "other_client"]
)
async def test_only_original_confirmation_can_use_exception(
    scheduling_pg, auth, payment_webhook, change
):
    h = scheduling_pg
    async with paid_confirmation(
        h, auth, payment_webhook[0], previous=15 if change == "another_last" else 16
    ) as case:
        if change == "another_last":
            await add_history(h, case.conversation, 1)
        elif change == "pending_input":
            inbound = await telegram_inbox(h, tg_reply(h, "Новое сообщение до отправки"))
            assert inbound.job_id is not None
        else:
            if change == "other_client":
                await new_reply(h, "Другой клиент", chat="7020061")
            statement = (
                "UPDATE app.messages SET text='Другой текст' WHERE (workspace_id,id)=(:ws,:message)"
                if change == "changed_text"
                else """UPDATE app.messages m SET conversation_id=c.id,provider_chat_id=c.provider_chat_id
                   FROM app.conversations c WHERE (m.workspace_id,m.id)=(:ws,:message)
                     AND (c.workspace_id,c.connection_id,c.provider_chat_id)
                       =(m.workspace_id,m.connection_id,'7020061')"""
            )
            # Inject inconsistent stored evidence, then restore the immutable trigger
            # within the same TEST transaction before exercising the runtime role.
            assert h.migrator.url.database == "asm_test"
            async with h.migrator.begin() as connection:
                await connection.execute(
                    text("ALTER TABLE app.messages DISABLE TRIGGER messaging_immutable")
                )
                assert (
                    await connection.execute(
                        text(statement), {"ws": A, "message": case.initial["message_id"]}
                    )
                ).rowcount == 1
                await connection.execute(
                    text("ALTER TABLE app.messages ENABLE TRIGGER messaging_immutable")
                )
            if change == "other_client":
                await add_history(h, case.conversation, 1)
        state = await confirmation_context(h, case.conversation)
        assert state["messages"] == 17 and state["coverage"] == "CANONICAL_TRUNCATED"
        assert state["blockers"] == (
            [COVERAGE, "CONTEXT_INPUT_PENDING"] if change == "pending_input" else [COVERAGE]
        )
        assert (state["latest_message"] == case.initial["message_id"]) == (
            change in {"pending_input", "changed_text"}
        )
        probes, sends = case.wire.probes, len(case.wire.sent)
        result = await run_confirmation(h, case)
        assert (result["status"], result["error_code"], result["attempt_id"]) == (
            "FAILED",
            "NOT_ALLOWED",
            None,
        )
        assert case.wire.probes == probes and len(case.wire.sent) == sends


@pytest.mark.parametrize("change", ["takeover", "rights", "window", "cancel", "move"])
async def test_begin_rechecks_current_authority_and_visit(
    scheduling_pg, auth, payment_webhook, change
):
    h = scheduling_pg
    async with paid_confirmation(h, auth, payment_webhook[0]) as case:

        async def change_after_probe():
            assert (await confirmation_context(h, case.conversation))["blockers"] == [COVERAGE]
            pending = await outbox(h, case.initial["id"])
            assert (pending["status"], pending["job_status"], pending["attempt_id"]) == (
                "PENDING",
                "RUNNING",
                None,
            )
            if change == "takeover":
                await control(h, case.conversation, "TAKEOVER")
            elif change == "rights":
                case.wire.can_reply = False
            elif change == "window":
                await set_open_window(h, case.work, datetime.now(UTC), age=timedelta(days=2))
            elif change == "cancel":
                assert (await submit(h, cancel(case.work, case.booking))).outcome == "CANCELLED"
            else:
                offered = await reschedule_offer(h, case.work, case.booking, case.day)
                moved = await submit(h, move(case.work, case.booking, option_at(offered, "16:30")))
                assert moved.outcome == "RESCHEDULED"
                assert moved.booking.appointment_id != case.booking.appointment_id

        case.wire.before_probe = change_after_probe
        probes, sends = case.wire.probes, len(case.wire.sent)
        result = await run_confirmation(h, case)
        assert case.wire.probes == probes + 1 and len(case.wire.sent) == sends
        assert (result["status"], result["job_status"], result["attempt_id"]) == (
            "FAILED",
            "DEAD",
            None,
        )


@pytest.mark.parametrize("failure", ["before_permit", "unknown"])
async def test_restart_keeps_original_confirmation_and_transport_fence(
    scheduling_pg, auth, payment_webhook, failure
):
    h = scheduling_pg
    webhook, _ = payment_webhook
    async with paid_confirmation(h, auth, webhook) as case:
        sends = len(case.wire.sent)
        if failure == "before_permit":

            async def interrupt():
                raise SimulatedCrash

            case.wire.before_probe = interrupt
            with pytest.raises(SimulatedCrash):
                await run_confirmation(h, case)
            pending = await outbox(h, case.initial["id"])
            assert (pending["message_id"], pending["status"], pending["attempt_id"]) == (
                case.initial["message_id"],
                "PENDING",
                None,
            )
            assert len(case.wire.sent) == sends
            assert (
                await execute(
                    h,
                    "UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=:id AND status='RUNNING'",
                    id=case.initial["job_id"],
                )
                == 1
            )
        else:
            case.wire.lost_ack_texts.add(case.initial["text"])
            unknown = await run_confirmation(h, case)
            assert (unknown["status"], unknown["error_code"]) == (
                "UNKNOWN",
                "UNKNOWN_EXTERNAL_RESULT",
            )
            assert unknown["attempt_id"] is not None

        async with fresh_worker(case.wire, case.provider, via_factory=True) as restarted:
            recovered = await restarted.database.recover_expired()
            if failure == "before_permit":
                assert recovered >= 1
                assert (await run_confirmation(h, case, worker=restarted))["status"] == "SENT"
            else:
                assert await outbox(h, case.initial["id"]) == unknown
        assert await notify(webhook, case.payment["id"]) == 200
        assert len(await movements(h)) == 1 and len(case.wire.sent) == sends + 1
        final = await outbox(h, case.initial["id"])
        assert final["job_status"] == ("SUCCEEDED" if failure == "before_permit" else "DEAD")
        assert final["message_id"] == case.initial["message_id"]


async def test_populated_0060_upgrade_preserves_paid_confirmation(
    scheduling_pg, auth, payment_webhook
):
    h = scheduling_pg
    async with paid_confirmation(h, auth, payment_webhook[0]) as case:

        async def snapshot():
            return await movements(h), await job_and_outbox(h), await outbox(h, case.initial["id"])

        before = await snapshot()
        async with h.migrator.connect() as connection:
            full = await current_snapshot(connection)
        await _migrate("downgrade", "0060")
        try:
            async with h.migrator.connect() as connection:
                await assert_schema(connection, "0060", "telegram_cover_up_handoff_schema_profile")
            assert await snapshot() == before
        finally:
            await _migrate("upgrade", "0061")
        assert await snapshot() == before
        await h.runtime.check()
        async with h.migrator.connect() as connection:
            assert await current_snapshot(connection) == full
        assert (await run_confirmation(h, case))["status"] == "SENT"
