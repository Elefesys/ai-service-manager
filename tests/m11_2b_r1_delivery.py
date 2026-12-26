"""M11.2B-R1: recover the original paid confirmation after a Telegram rights race."""

import asyncio
import json
from contextlib import aclosing

import pytest
from asm.messaging.database import MessagingDatabase
from asm.messaging.http_service import OwnerMessagingService
from asm.telegram.adapter import TelegramRefresher
from m7_scheduling_fixtures import ZONE
from m9_3_reminder_route_fixtures import shop
from m11_2b_d2_fixtures import confirmation_context
from test_auth_postgres import cookie
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import claim_job
from test_m4_reply_rights_postgres import telegram
from test_m6_quote_acceptance_postgres import new_reply
from test_m8_paid_hold_postgres import job_and_outbox
from test_m9_3_reminder_route_r2_postgres import outbox
from test_m9_appointment_reminder_postgres import drain, fresh_worker
from test_m11_paid_confirmation_context_postgres import COVERAGE, paid_confirmation
from test_m11_paid_confirmation_context_postgres import approval_pg as approval_pg
from test_m11_paid_confirmation_context_postgres import assessment_pg as assessment_pg
from test_m11_paid_confirmation_context_postgres import auth as auth
from test_m11_paid_confirmation_context_postgres import db as db
from test_m11_paid_confirmation_context_postgres import intake_pg as intake_pg
from test_m11_paid_confirmation_context_postgres import payment_webhook as payment_webhook
from test_m11_paid_confirmation_context_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m11_paid_confirmation_context_postgres import pricing_pg as pricing_pg
from test_m11_paid_confirmation_context_postgres import scheduling_pg as scheduling_pg
from test_m11_paid_confirmation_context_postgres import search_pg as search_pg
from test_m11_paid_confirmation_context_postgres import seeded as seeded
from test_m11_paid_confirmation_context_postgres import service_request_pg as service_request_pg
from test_tenancy_postgres import A

pytestmark = pytest.mark.integration
OTHER_CHAT = "7020061"
OTHER_TEXT = "Проверка ответа во втором тестовом чате."
IDENTITY = ("id", "message_id", "job_id", "provider_chat_id", "text")


def report(stage, **fields):
    print("M11.2B-R1 C3", json.dumps({"stage": stage, **fields}, default=str), flush=True)


def assert_delivery(sent, chat, expected_text):
    [request] = sent
    matches = str(request["chat_id"]) == chat and request["text"] == expected_text
    assert matches, "Unexpected Telegram recipient or text"


async def chat_state(h, chat):
    [row] = await query(
        h,
        """SELECT c.id,c.client_id,c.connection_id,c.provider_chat_id,c.control_generation,
                  c.control_mode,c.last_client_inbound_at,
                  ARRAY(SELECT m.id FROM app.messages m WHERE (m.workspace_id,m.conversation_id)
                      =(c.workspace_id,c.id) ORDER BY m.created_at,m.id) AS messages
             FROM app.conversations c WHERE (c.workspace_id,c.provider_chat_id)=(:w,:chat)""",
        w=A,
        chat=chat,
    )
    return dict(row)


async def rights(h, connection):
    [row] = await query(
        h,
        """SELECT generation,observation_version,observed_generation,is_enabled,can_reply
             FROM platform.telegram_connection_state WHERE (workspace_id,connection_id)=(:w,:id)""",
        w=A,
        id=connection,
    )
    return dict(row)


async def queue_state(h, job):
    [row] = await query(
        h,
        """SELECT available_at,clock_timestamp() AS db_now,error_code,last_provider_message_id,
                  worker_id,lease_until
             FROM platform.messaging_jobs WHERE (workspace_id,id)=(:w,:id)""",
        w=A,
        id=job,
    )
    return dict(row)


async def business_state(h):
    # Each parameter uses a clean fixture. Count all movements and visits to detect duplicates.
    [movement] = await query(
        h,
        "SELECT id,provider_id,attempt_id,kind,amount_minor,currency,credited FROM app.payment_movements",
    )
    [visit] = await query(
        h,
        "SELECT id,hold_id,allocation_id,status,visit_start,visit_end FROM app.appointments",
    )
    return dict(movement), dict(visit)


async def prepare_other_send(h, auth, wire):
    await new_reply(h, "Сообщение второго тестового клиента.", chat=OTHER_CHAT)
    other = await chat_state(h, OTHER_CHAT)
    async with aclosing(telegram(wire.request)) as transport:
        service = OwnerMessagingService(auth.service, "TEST", TelegramRefresher(transport))
        receipt = await service.send(cookie(auth), A, other["id"], OTHER_TEXT, "c3-rights-refresh")
    assert receipt.code == "ACCEPTED"
    return other, await outbox(h, receipt.outbox_id)


def trace_admission(monkeypatch, job):
    probe_paid = MessagingDatabase.paid_hold_send_probe
    begin_paid = MessagingDatabase.begin_paid_hold_send
    steps = []

    async def probe(db, claim):
        result = await probe_paid(db, claim)
        assert claim.job_id == job
        step = ("probe", result.generation, result.observation_version) if result else ("probe",)
        steps.append(step)
        report("probe", result=step[1:])
        return result

    async def begin(db, claim, probe, observation):
        result = await begin_paid(db, claim, probe, observation)
        assert claim.job_id == job
        step = ("begin", result.code, observation.get("can_reply") if observation else None)
        steps.append(step)
        report("begin", result=step[1:])
        return result

    monkeypatch.setattr(MessagingDatabase, "paid_hold_send_probe", probe)
    monkeypatch.setattr(MessagingDatabase, "begin_paid_hold_send", begin)
    return steps


@pytest.mark.parametrize("can_reply", [True, False], ids=["reply-kept", "reply-revoked"])
async def test_original_paid_confirmation_after_rights_refresh(
    scheduling_pg, auth, payment_webhook, monkeypatch, can_reply
):
    h = scheduling_pg
    async with paid_confirmation(h, auth, payment_webhook[0], previous=16) as case:
        initial, wire = case.initial, case.wire
        chat, job = initial["provider_chat_id"], initial["job_id"]
        original_chat = await chat_state(h, chat)
        assert original_chat["id"] == case.conversation
        context = await confirmation_context(h, case.conversation)
        assert (context["messages"], context["latest_message"], context["blockers"]) == (
            17,
            initial["message_id"],
            [COVERAGE],
        )
        assert (context["policy"], context["coverage"], context["disposition"]) == (
            "ON",
            "CANONICAL_TRUNCATED",
            "CANONICAL_SUFFICIENT",
        )
        assert initial["text"] == f"Запись подтверждена на {case.day:%d.%m.%Y} 16:00 ({ZONE})."
        # R1 has already checked that the checkout link reached this chat.
        assert len(wire.sent) == 1 and str(wire.sent[0]["chat_id"]) == chat
        assert wire.sent[0]["text"] != initial["text"]
        movement, visit = await business_state(h)
        assert (movement["provider_id"], movement["amount_minor"], movement["currency"]) == (
            case.payment["id"],
            50_000,
            "RUB",
        )
        assert movement["kind"] == "PAYMENT" and movement["credited"]
        assert (str(visit["id"]), visit["status"]) == (case.booking.appointment_id, "CONFIRMED")
        shop_before = shop(case.provider)
        assert (shop_before["post"], shop_before["payment_get"]) == (1, 1)

        other, other_send = await prepare_other_send(h, auth, wire)
        connection = original_chat["connection_id"]
        assert (
            other["connection_id"] == connection
            and other["client_id"] != original_chat["client_id"]
        )
        assert await chat_state(h, chat) == original_chat
        assert (len(wire.sent), other_send["status"], other_send["job_status"]) == (
            1,
            "PENDING",
            "READY",
        )
        before = await rights(h, connection)
        generation, version = before["generation"], before["observation_version"]
        assert before["can_reply"] is before["is_enabled"] is True
        first_due = (await queue_state(h, job))["available_at"]
        report(
            "pending",
            retry_can_reply=can_reply,
            connection=connection,
            chat=chat,
            peer=OTHER_CHAT,
            conversation=case.conversation,
            message=initial["message_id"],
            outbox=initial["id"],
            job=job,
            context=context,
            rights=before,
            movement=movement,
            visit=visit,
            shop=shop_before,
            rights_reads=wire.probes,
            checkout_sends=1,
            confirmation_sends=0,
            peer_sends=0,
        )

        steps = trace_admission(monkeypatch, job)
        probes_before = wire.probes
        async with (
            fresh_worker(wire, case.provider) as first,
            fresh_worker(wire, case.provider) as peer,
        ):

            async def refresh_from_other_chat():
                # The transport handler has entered A's getBusinessConnection after probe.
                assert steps == [("probe", generation, version)]
                assert await rights(h, connection) == before
                pending = await outbox(h, initial["id"])
                assert (pending["status"], pending["job_status"], pending["attempt_id"]) == (
                    "PENDING",
                    "RUNNING",
                    None,
                )
                await peer.execute(await claim_job(h, other_send["job_id"]))
                refreshed = await rights(h, connection)
                same_chat = await chat_state(h, chat) == original_chat
                report("peer_refresh", rights=refreshed, same_chat=same_chat)
                assert refreshed == before | {"observation_version": version + 1}
                assert same_chat and await confirmation_context(h, case.conversation) == context

            wire.before_probe = refresh_from_other_chat
            await first.execute(await claim_job(h, job))

        deferred = await outbox(h, initial["id"])
        queue = await queue_state(h, job)
        wait_seconds = max(0, (queue["available_at"] - queue["db_now"]).total_seconds())
        report(
            "deferred",
            outbox=deferred["status"],
            job_status=deferred["job_status"],
            attempt_id=deferred["attempt_id"],
            error=queue["error_code"],
            due=queue["available_at"],
            db_now=queue["db_now"],
            rights_reads=wire.probes - probes_before,
            sends=len(wire.sent) - 1,
        )
        assert steps == [("probe", generation, version), ("begin", "UNAVAILABLE", True)]
        assert (deferred["status"], deferred["job_status"], deferred["attempt_id"]) == (
            "PENDING",
            "READY",
            None,
        )
        assert all(deferred[key] == initial[key] for key in IDENTITY)
        assert (
            queue["worker_id"] is queue["lease_until"] is queue["last_provider_message_id"] is None
        )
        assert queue["error_code"] == "DEPENDENCY_UNAVAILABLE"
        assert first_due < queue["available_at"] and wait_seconds < 60
        assert wire.probes - probes_before == 2  # A and the competing B send each read rights.
        assert_delivery(wire.sent[1:], OTHER_CHAT, OTHER_TEXT)
        assert (await outbox(h, other_send["id"]))["status"] == "SENT"
        assert await business_state(h) == (movement, visit) and shop(case.provider) == shop_before

        await asyncio.sleep(wait_seconds)
        wire.can_reply = can_reply
        restarted_at = (await queue_state(h, job))["db_now"]
        assert restarted_at >= queue["available_at"]
        async with fresh_worker(wire, case.provider) as restarted:
            await restarted.database.recover_expired()
            await drain(restarted)
            assert restarted.adapter.calls == 0

        final = await outbox(h, initial["id"])
        outcome = await queue_state(h, job)
        final_rights = await rights(h, connection)
        confirmation_sends = wire.sent[2:]
        report(
            "restarted",
            db_now=restarted_at,
            outbox=final["status"],
            job_status=final["job_status"],
            attempt_id=final["attempt_id"],
            telegram_message=outcome["last_provider_message_id"],
            error=outcome["error_code"],
            rights=final_rights,
            confirmation_sends=len(confirmation_sends),
            rights_reads=wire.probes - probes_before - 2,
        )
        assert steps[2:] == [
            ("probe", generation, version + 1),
            ("begin", "PERMITTED" if can_reply else "NOT_ALLOWED", can_reply),
        ]
        assert wire.probes - probes_before == 3
        assert final_rights == before | {"observation_version": version + 2, "can_reply": can_reply}
        assert all(final[key] == initial[key] for key in IDENTITY)
        if can_reply:
            assert_delivery(confirmation_sends, chat, initial["text"])
            assert (final["status"], final["job_status"], outcome["error_code"]) == (
                "SENT",
                "SUCCEEDED",
                None,
            )
            assert (
                final["attempt_id"] is not None and outcome["last_provider_message_id"] == "99003"
            )
        else:
            assert len(confirmation_sends) == 0
            assert (final["status"], final["job_status"], outcome["error_code"]) == (
                "FAILED",
                "DEAD",
                "NOT_ALLOWED",
            )
            assert final["attempt_id"] is outcome["last_provider_message_id"] is None
        assert await business_state(h) == (movement, visit) and shop(case.provider) == shop_before

        calls = (wire.probes, len(wire.sent))
        async with fresh_worker(wire, case.provider) as repeated:
            await repeated.database.recover_expired()
            await drain(repeated)
            assert repeated.adapter.calls == 0
        assert (wire.probes, len(wire.sent)) == calls
        assert await outbox(h, initial["id"]) == final
        assert await rights(h, connection) == final_rights
        [record] = await job_and_outbox(h)
        assert (record["job_id"], record["outbox_id"], record["message_id"]) == (
            job,
            initial["id"],
            initial["message_id"],
        )
        assert await business_state(h) == (movement, visit) and shop(case.provider) == shop_before
        report("repeated", extra_telegram_calls=0, extra_shop_calls=0, movements=1, visits=1)
