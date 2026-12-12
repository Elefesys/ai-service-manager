"""Read the A1 workflow and transport results without supplying intermediate state."""

import asyncio
import json
import os
import re
import socket
import sys
from contextlib import aclosing, asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from inspect import isfunction, unwrap
from math import ceil
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import pytest_asyncio
import test_tenancy_postgres as tenancy_fixture
import uvicorn
from asm.client_payments.yookassa import TestShop
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_m3_1_provenance_postgres import raw
from test_m6_owner_decisions_postgres import owner_get
from test_m8_payment_reconciliation_postgres import inbox
from test_tenancy_postgres import A

TABLES = (
    "app.clients",
    "app.conversations",
    "app.messages",
    "app.file_objects",
    "platform.vision_analyses",
    "platform.ai_runs",
    "app.service_requests",
    "app.service_assessments",
    "app.price_calculations",
    "app.quotes",
    "app.quote_acceptances",
    "app.service_orders",
    "app.service_sessions",
    "app.reservation_holds",
    "app.payment_obligations",
    "app.payment_checkout_attempts",
    "app.payment_movements",
    "app.appointments",
    "platform.appointment_reminders",
    "platform.fiscal_receipt_obligations",
)


@pytest_asyncio.fixture
async def seeded(db, monkeypatch):
    # The inherited API fixtures use unversioned UUIDs. The console's auth and
    # business readers require UUID v4/v7. Use valid IDs from initial seeding.
    names = (
        "A",
        "B",
        "UA",
        "UB",
        "PROVIDER",
        "BA",
        "BB",
        "BA2",
        "MEMBER_A",
        "MEMBER_B",
        "LA",
        "LB",
    )
    mapping = {
        value: UUID(int=value.int, version=4)
        for value in (getattr(tenancy_fixture, name) for name in names)
    }

    def fixture_id(value):
        return mapping.get(value, value) if isinstance(value, UUID) else value

    tests = Path(__file__).resolve().parent
    for module in list(sys.modules.values()):
        filename = getattr(module, "__file__", None)
        if not filename or Path(filename).resolve().parent != tests:
            continue
        for name, value in list(vars(module).items()):
            if isinstance(value, UUID) and value in mapping:
                monkeypatch.setattr(module, name, mapping[value])
            elif isinstance(value, TestShop) and value.workspace_id in mapping:
                monkeypatch.setattr(
                    module,
                    name,
                    replace(
                        value,
                        workspace_id=fixture_id(value.workspace_id),
                        business_id=fixture_id(value.business_id),
                    ),
                )
            elif isfunction(value) and value.__module__ == module.__name__:
                original = unwrap(value)
                if not isfunction(original):
                    continue
                if original.__defaults__:
                    defaults = tuple(fixture_id(item) for item in original.__defaults__)
                    if defaults != original.__defaults__:
                        monkeypatch.setattr(original, "__defaults__", defaults)
                if original.__kwdefaults__:
                    defaults = {k: fixture_id(item) for k, item in original.__kwdefaults__.items()}
                    if defaults != original.__kwdefaults__:
                        monkeypatch.setattr(original, "__kwdefaults__", defaults)

    async with aclosing(tenancy_fixture.seeded.__wrapped__(db)) as seed:
        yield await anext(seed)


def log(event, **fields):
    print(
        "M11.1A",
        json.dumps({"event": event, **fields}, default=str, ensure_ascii=False),
        flush=True,
    )


def reply(update_id, message_id, text):
    event = raw(update_id, message_id, value=text)
    event["business_message"]["date"] = int(datetime.now(UTC).timestamp())
    return event


async def counts(h):
    projections = ",".join(
        f"(SELECT count(*) FROM {t} WHERE workspace_id=:w) AS {t.split('.')[1]}" for t in TABLES
    )
    return dict((await query(h, "SELECT " + projections, w=A))[0])


async def drain(h, worker, *, before_reminder=False):
    # Let PostgreSQL's real debounce deadline elapse. No forced claims or clock changes.
    async with asyncio.timeout(20):
        while True:
            worked = await worker.run_once()
            if worker.ai is not None:
                worked = await worker.run_once(ai_only=True) or worked
            if worked:
                continue
            jobs = await query(
                h,
                """SELECT id,kind,step,status,attempt_count,error_code,turn_outcome,
                          available_at > clock_timestamp() AS future
                FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY created_at""",
                w=A,
            )
            if jobs and all(
                j["status"] in ("SUCCEEDED", "DEAD")
                or (
                    before_reminder
                    and j["kind"] == "SEND_APPOINTMENT_REMINDER"
                    and j["status"] == "READY"
                    and j["future"]
                )
                for j in jobs
            ):
                return jobs
            await asyncio.sleep(0.1)


@asynccontextmanager
async def reminder_clock(h, target):
    path = Path(os.environ["ASM_M11_A1_CLOCK_FILE"])
    assert path.is_absolute() and path == Path(os.environ["FAKETIME_TIMESTAMP_FILE"])
    original = path.read_text()
    before = await scalar(h, "SELECT clock_timestamp()")
    seconds = ceil((target - before).total_seconds())
    assert seconds > 0
    updated = path.with_suffix(".next")
    try:
        updated.write_text(f"{int(original) + seconds:+d}\n")
        updated.replace(path)
        after = await scalar(h, "SELECT clock_timestamp()")
        assert target <= after < target + timedelta(seconds=5)
        assert abs(datetime.now(UTC) - after) < timedelta(seconds=2)
        log("test_clock", before=before, after=after, advanced_seconds=seconds)
        yield
    finally:
        path.write_text(original)


async def owner_chromium(app, auth, evidence):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist" / "index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True), name="a1-console")
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(evidence | {"origin": origin, "login": LOGIN, "password": password})
    host, port = "127.0.0.1", urlsplit(origin).port
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_config=None, access_log=False))

    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((host, port))
        listener.listen()
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    await asyncio.sleep(0.02)
            env = {key: value for key, value in os.environ.items() if key != "LD_PRELOAD"}
            process = await asyncio.create_subprocess_exec(
                "node",
                str(frontend / "e2e" / "m11-a1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            try:
                async with asyncio.timeout(120):
                    stdout, stderr = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            output = (stdout + stderr).decode(errors="replace").replace(password, "[redacted]")
            output = re.sub(
                r"https://(?:yoomoney|yookassa)\.ru/[^\s'\"<>]+", "[checkout-url]", output
            )
            assert process.returncode == 0, output
            reports = [json.loads(line) for line in stdout.splitlines()]
            for record in reports:
                log("chromium", **record)
            assert {(r["profile"], r["phase"]) for r in reports if "appointment" in r} == {
                ("desktop", "initial"),
                ("desktop", "reload"),
                ("narrow", "initial"),
                ("narrow", "reload"),
            }
        finally:
            server.should_exit = True
            await serving


async def verify_agreement(h, owner, quote_url, quote, phrase):
    view = await owner_get(owner, quote_url)
    totals = await counts(h)
    replies = await query(
        h,
        """SELECT r.kind,r.outcome,r.message_id,r.conversation_id,r.client_id,r.inbox_id
           FROM platform.quote_reply_events r JOIN platform.inbox_events i
             ON (i.workspace_id,i.id)=(r.workspace_id,r.inbox_id)
           WHERE (r.workspace_id,r.quote_id)=(:w,:quote) ORDER BY i.received_at""",
        w=A,
        quote=UUID(quote["quote_id"]),
    )
    counters = {
        key: totals[key] for key in ("quote_acceptances", "service_orders", "service_sessions")
    }
    log(
        "quote_reply",
        phrase=phrase,
        notice=view.get("reply_notice"),
        replies=list(map(dict, replies)),
        counts=counters,
    )
    agreement = view.get("agreement")
    assert agreement, "A1: the delivered quote received explicit consent without an agreement"
    assert counters == dict.fromkeys(counters, 1)
    assert replies and all(row["outcome"] == "ACCEPTED" for row in replies)
    assert (agreement["status"], agreement["scheduled_at"]) == ("PLANNED", None)
    assert agreement["quote"] == quote
    assert agreement["source"]["status"] == "AVAILABLE" and agreement["source"]["text"] == phrase
    [binding] = await query(
        h,
        """SELECT a.id AS acceptance_id,o.id AS order_id,s.id AS session_id,
                  a.message_id,a.source_version,q.client_id,q.conversation_id,q.request_id,
                  q.request_revision,q.id AS quote_id
           FROM app.quote_acceptances a JOIN app.quotes q
             ON (q.workspace_id,q.id,q.request_id,q.conversation_id)=
                (a.workspace_id,a.quote_id,a.request_id,a.conversation_id)
           JOIN app.service_orders o ON (o.workspace_id,o.acceptance_id)=(a.workspace_id,a.id)
           JOIN app.service_sessions s ON (s.workspace_id,s.order_id)=(o.workspace_id,o.id)
           WHERE (a.workspace_id,a.quote_id)=(:w,:quote)""",
        w=A,
        quote=UUID(quote["quote_id"]),
    )
    for key in ("acceptance_id", "order_id", "session_id"):
        assert str(binding[key]) == agreement[key]
    for key in ("message_id", "source_version"):
        assert str(binding[key]) == agreement["source"][key]
    assert binding["message_id"] == replies[0]["message_id"]
    assert (binding["client_id"], binding["conversation_id"]) == (
        replies[0]["client_id"],
        replies[0]["conversation_id"],
    )
    log("agreement", **binding)
    return agreement


async def scheduling_action(h, cid, text, jobs):
    rows = await query(
        h,
        """SELECT a.run_id,a.intent,a.phase,a.source_message_id,a.source_version,a.selection,
                  a.option_id,a.result,a.outbox_id,d.send_job_id,b.status AS delivery_status,
                  outgoing.text
           FROM platform.scheduling_turn_actions a
           JOIN app.messages m ON (m.workspace_id,m.id)=(a.workspace_id,a.source_message_id)
           JOIN platform.ai_deliveries d ON (d.workspace_id,d.run_id)=(a.workspace_id,a.run_id)
           LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(a.workspace_id,a.outbox_id)
           LEFT JOIN app.messages outgoing ON (outgoing.workspace_id,outgoing.id)=(b.workspace_id,b.message_id)
           WHERE (a.workspace_id,a.conversation_id,m.text)=(:w,:cid,:text)""",
        w=A,
        cid=cid,
        text=text,
    )
    log(
        "scheduling",
        text=text,
        actions=[
            {
                key: row[key]
                for key in (
                    "run_id",
                    "intent",
                    "phase",
                    "source_message_id",
                    "option_id",
                    "outbox_id",
                    "delivery_status",
                )
            }
            | {"outcome": (row["result"] or {}).get("outcome")}
            for row in rows
        ],
        jobs=list(map(dict, jobs)),
    )
    assert len(rows) == 1, "A1: the conversation produced no unique scheduling action"
    [action] = rows
    assert action["phase"] == "DONE"
    return action


async def verify_checkout(h, wire, shop, agreement, choice, option):
    result = choice["result"]
    assert result["outcome"] == "HELD"
    assert str(choice["option_id"]) == option["option_id"]
    assert choice["selection"] == {
        key: agreement["quote"]["material"][key]
        for key in ("workspace_id", "business_id", "client_id", "conversation_id", "request_id")
    } | {
        "quote_id": agreement["quote"]["quote_id"],
        "order_id": agreement["order_id"],
        "session_id": agreement["session_id"],
    }
    totals = await counts(h)
    rows = await query(
        h,
        """SELECT p.id AS obligation_id,p.acceptance_id,p.quote_id,p.price_minor,p.amount_minor,
                  p.order_id,p.session_id,p.currency,a.id AS attempt_id,a.provider_id,a.status,
                  a.provider_status,a.outbox_id,a.send_job_id,a.conversation_id,a.client_id,
                  b.status AS delivery,j.status AS job_status,h.id AS hold_id,h.option_id,
                  h.allocation_id,h.expires_at
           FROM app.reservation_holds h
           JOIN app.payment_obligations p ON (p.workspace_id,p.session_id)=(h.workspace_id,h.session_id)
           LEFT JOIN app.payment_checkout_attempts a
             ON (a.workspace_id,a.obligation_id,a.hold_id)=(p.workspace_id,p.id,h.id)
           LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(a.workspace_id,a.outbox_id)
           LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(a.workspace_id,a.send_job_id)
           WHERE (h.workspace_id,h.id)=(:w,:hold)""",
        w=A,
        hold=UUID(result["hold_id"]),
    )
    log(
        "checkout",
        rows=list(map(dict, rows)),
        counts=totals,
        shop_methods=[m for m, *_ in shop.requests],
    )
    [checkout] = rows
    assert all(
        totals[key] == 1
        for key in ("reservation_holds", "payment_obligations", "payment_checkout_attempts")
    )
    assert all(
        totals[key] == 0
        for key in ("payment_movements", "appointments", "fiscal_receipt_obligations")
    )
    for key in ("acceptance_id", "order_id", "session_id"):
        assert str(checkout[key]) == agreement[key]
    for key in ("hold_id", "allocation_id"):
        assert str(checkout[key]) == result[key]
    assert (str(checkout["option_id"]), str(checkout["quote_id"])) == (
        option["option_id"],
        agreement["quote"]["quote_id"],
    )
    assert (str(checkout["client_id"]), str(checkout["conversation_id"])) == (
        choice["selection"]["client_id"],
        choice["selection"]["conversation_id"],
    )
    assert checkout["expires_at"] == datetime.fromisoformat(result["expires_at"])
    assert await scalar(h, "SELECT clock_timestamp()") < checkout["expires_at"]
    assert (checkout["price_minor"], checkout["amount_minor"], checkout["currency"]) == (
        400_000,
        50_000,
        "RUB",
    )
    assert (
        checkout["status"],
        checkout["provider_status"],
        checkout["delivery"],
        checkout["job_status"],
    ) == ("READY", "pending", "SENT", "SUCCEEDED")
    [provider] = shop.objects.values()
    assert provider["id"] == checkout["provider_id"] and provider["amount"] == {
        "value": "500.00",
        "currency": "RUB",
    }
    link = shop.payment_view(provider)["confirmation"]["confirmation_url"]
    assert sum(link in message["text"] for message in wire.sent) == 1
    assert not any("Запись подтверждена" in message["text"] for message in wire.sent)
    assert [(method, path) for method, path, *_ in shop.requests] == [
        ("GET", "/v3/payments"),
        ("POST", "/v3/payments"),
    ]
    return checkout


async def verified_payment(h, provider_id):
    rows = await query(
        h,
        """SELECT id,kind,provider_id,attempt_id,amount_minor,currency,credited,verified_at
           FROM app.payment_movements WHERE (workspace_id,provider_id)=(:w,:provider)""",
        w=A,
        provider=provider_id,
    )
    receipt = await inbox(h, provider_id)
    log("reconciliation", inbox=dict(receipt), movements=list(map(dict, rows)))
    assert (receipt["status"], receipt["attempts"], receipt["reason"]) == ("DONE", 1, None)
    [movement] = rows
    assert (
        movement["kind"],
        movement["amount_minor"],
        movement["currency"],
        movement["credited"],
    ) == ("PAYMENT", 50_000, "RUB", True)
    return movement


async def paid_visit(h, wire, checkout, movement, option, jobs):
    rows = await query(
        h,
        """SELECT r.id AS apply_result_id,r.issue,r.credited_minor,r.appointment_id,
                  r.hold_id,r.obligation_id,r.attempt_id,r.message_id,r.outbox_id,
                  a.status,a.session_id,a.allocation_id,a.visit_start,a.visit_end,
                  m.text AS confirmation,b.status AS delivery,j.id AS send_job_id,j.status AS job_status
           FROM platform.paid_hold_results r
           LEFT JOIN app.appointments a ON (a.workspace_id,a.id)=(r.workspace_id,r.appointment_id)
           LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(r.workspace_id,r.outbox_id)
           LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(r.workspace_id,r.message_id)
           LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.outbox_id)=(b.workspace_id,b.id)
           WHERE (r.workspace_id,r.hold_id)=(:w,:hold)""",
        w=A,
        hold=checkout["hold_id"],
    )
    receipts = await query(
        h,
        """SELECT id,provider_movement_id,profile_version_id,kind,amount_minor,status,due_at
           FROM platform.fiscal_receipt_obligations WHERE (workspace_id,provider_movement_id)=(:w,:movement)""",
        w=A,
        movement=movement["id"],
    )
    totals = await counts(h)
    log(
        "paid_hold",
        rows=list(map(dict, rows)),
        receipts=list(map(dict, receipts)),
        counts=totals,
        jobs=list(map(dict, jobs)),
    )
    [visit] = rows
    assert (visit["status"], visit["issue"], visit["credited_minor"]) == ("CONFIRMED", None, 50_000)
    for key in ("hold_id", "obligation_id", "attempt_id", "session_id", "allocation_id"):
        assert visit[key] == checkout[key]
    for key in ("visit_start", "visit_end"):
        assert visit[key] == datetime.fromisoformat(option[key])
    assert (visit["delivery"], visit["job_status"]) == ("SENT", "SUCCEEDED")
    [confirmation] = [
        message for message in wire.sent if message["text"].startswith("Запись подтверждена")
    ]
    assert confirmation["text"] == visit["confirmation"]
    [receipt] = receipts
    assert (receipt["kind"], receipt["amount_minor"], receipt["status"]) == (
        "PREPAYMENT",
        50_000,
        "REQUIRED",
    )
    assert all(
        totals[key] == 1
        for key in ("payment_movements", "appointments", "fiscal_receipt_obligations")
    )
    return visit, receipt
