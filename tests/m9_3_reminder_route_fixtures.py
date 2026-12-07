"""Book through the real scheduling dialog and capture the exact test wire."""

import json
import re
from contextlib import AsyncExitStack, aclosing, asynccontextmanager
from datetime import datetime
from types import SimpleNamespace
from uuid import UUID

from m7_scheduling_fixtures import booking_contract
from m8_payment_checkout_fixtures import accept_telegram_agreement, checkout_worker, run_checkout
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m4_reply_rights_postgres import telegram
from test_m6_pricing_postgres import publish, sign_in
from test_m7_scheduling_intents_postgres import SchedulingChat, offered, scope_for
from test_m8_paid_hold_postgres import job_and_outbox
from test_m8_payment_checkout_postgres import attempts
from test_m8_payment_reconciliation_postgres import (
    ReconciliationWire,
    movements,
    notify,
    worker_for,
)
from test_m9_appointment_reminder_postgres import (
    ZONE,
    TelegramWire,
    configure_calendar,
    enable_policy,
    facts,
    reminder,
)

LIST_REQUEST = "На завтра после обеда"


def report(case, **data):
    print(
        "M9.3-R1", json.dumps({"case": case, **data}, ensure_ascii=False, default=str), flush=True
    )


def shop(provider):
    return {
        "shop_get": sum(m == "GET" and p == "/v3/payments" for m, p, *_ in provider.requests),
        "payment_get": len(provider.verified_gets),
        "post": sum(m == "POST" for m, *_ in provider.requests),
    }


@asynccontextmanager
async def new_chat(h, auth, *, paid=False, controlled=False, policy=True):
    token = await sign_in(auth)
    await publish(h, booking_contract("FIXED_DEPOSIT" if paid else "NONE"))
    if controlled:
        from m7_scheduling_fixtures import accept_work

        work = await accept_work(h, auth, token, "21 mm")
    else:
        work = await accept_telegram_agreement(h, auth, token)
    await configure_calendar(auth, token, work)
    if policy:
        await enable_policy(h, late=30)
    wire = TelegramWire()
    provider = ReconciliationWire()
    conversation = UUID(work.selection.conversation_id)
    scope = await scope_for(h, conversation)
    async with AsyncExitStack() as stack:
        transport = (
            None
            if controlled
            else await stack.enter_async_context(aclosing(telegram(wire.request)))
        )
        chat = SchedulingChat(h, conversation, scope, telegram=transport)
        worker, adapter = None, None
        if paid:
            worker, adapter = await checkout_worker(h, provider, telegram_client=transport)
            stack.push_async_callback(adapter.aclose)
        yield SimpleNamespace(
            token=token,
            work=work,
            chat=chat,
            wire=wire,
            provider=provider,
            transport=transport,
            worker=worker,
            adapter=adapter,
        )


async def pick_delivered(h, scenario, *, webhook=None):
    chat, wire = scenario.chat, scenario.wire
    _, _, listing = await chat.say(LIST_REQUEST)
    options = offered(listing, ZONE.key)["options"]
    actual_text = wire.sent[-1]["text"] if scenario.transport is not None else chat.wire.texts[-1]
    assert actual_text == listing["text"]
    code = re.search(r"S-[A-Z0-9]{6}", actual_text)[0]
    assert code == options[0]["code"]
    inbound, _, chosen = await chat.say(f"Выбираю {code}")
    result = chosen["result"]
    if webhook is None:
        assert result["outcome"] == "CONFIRMED" and chosen["delivery_status"] == "SENT"
        appointment, confirmation = UUID(result["appointment_id"]), chosen["outbox_id"]
    else:
        assert result["outcome"] == "HELD" and chosen["outbox_id"] is None
        (attempt,) = await attempts(h)
        assert (
            str(attempt["hold_id"]),
            str(attempt["allocation_id"]),
            attempt["amount_minor"],
        ) == (
            result["hold_id"],
            result["allocation_id"],
            50_000,
        )
        await run_checkout(h, scenario.worker, attempt)
        assert (await attempts(h))[0]["delivery"] == "SENT"
        payment = scenario.provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        reconciler = await worker_for(h, scenario.adapter)
        assert await reconciler.reconciliation.run_once()
        apply_job = await scalar(
            h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'"
        )
        await scenario.worker.execute(await claim_job(h, apply_job))
        appointment = await scalar(h, "SELECT id FROM app.appointments WHERE status='CONFIRMED'")
        (pending,) = await job_and_outbox(h)
        await scenario.worker.execute(await claim_job(h, pending["job_id"]))
        confirmation = pending["outbox_id"]
        (entry,) = await movements(h)
        assert (entry["amount_minor"], entry["currency"], entry["credited"]) == (
            50_000,
            "RUB",
            True,
        )
        assert (await job_and_outbox(h))[0]["status"] == "SENT"
    original = await facts(h, appointment, paid=webhook is not None)
    assert original["visit_start"].astimezone(ZONE).strftime("%H:%M") == "16:00"
    if webhook is not None:
        assert str(original["hold_id"]) == result["hold_id"]
        assert original["hold_expires_at"] == datetime.fromisoformat(result["expires_at"])
    goal = dict(await reminder(h, appointment))
    confirmation_text = (
        wire.sent[-1]["text"] if scenario.transport is not None else chat.wire.texts[-1]
    )
    return SimpleNamespace(
        appointment=appointment,
        goal=goal,
        original=original,
        listing=listing,
        confirmation=confirmation,
        confirmation_text=confirmation_text,
        code=code,
        inbound=inbound,
    )
