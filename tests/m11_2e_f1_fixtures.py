"""Synthetic morning intent, read-only evidence and the Chromium boundary for F1."""

import asyncio
import json
import os
import re
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from asm.ai.contracts import (
    AdapterResponse,
    SchedulingIntentGatewayConfig,
    validate_conversation_result,
)
from m5_knowledge_search_fixtures import owner_unit
from m11_2a_d1 import deliveries
from m11_2a_d1_fixtures import Model
from m11_2b_d2_fixtures import setup_d2
from m11_a1 import ZONE
from sqlalchemy import event
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_tenancy_postgres import BA, A

MORNING = "На завтра утром"


def record(stage, **facts):
    print("F1", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


class MorningModel(Model):
    async def complete(self, request):
        if isinstance(request.config, SchedulingIntentGatewayConfig):
            intake = next(
                value
                for message in request.request.messages
                if message.role == "context"
                if (value := json.loads(message.text)).get("revision") == "conversation_intake_v1"
            )
            source = intake["sources"][-1]
            if source["text"] == MORNING:
                self.trace.append(("MODEL", request.config.prompt_revision))
                result = {
                    "kind": "no_reply",
                    "text": None,
                    "reason": "SCHEDULING",
                    "scheduling": {
                        "name": "list_availability",
                        "period": "MORNING",
                        "source": {key: source[key] for key in ("message_id", "source_version")},
                    },
                }
                self.requests.append(request)
                self.answer = validate_conversation_result(request.config, result)
                record("morning_intent", input=MORNING, intent=result["scheduling"])
                return AdapterResponse(kind="OUTPUT", output_json=json.dumps(result))
        return await super().complete(request)


async def setup_morning(h, embeddings, bundle, *, paid):
    published = await setup_d2(h, embeddings, bundle, paid=paid)
    async with owner_unit(h) as owner:
        initial = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "schedule",
            {
                "expected_version": initial["schedule_version"],
                "timezone": ZONE.key,
                "week": [
                    {"weekday": day, "start_minute": 585, "end_minute": 780} for day in range(7)
                ],
            },
        )
        current = await owner.scheduling_owner_read(BA, "consultation", None)
    [reminder] = await query(
        h,
        """SELECT lead_minutes,late_minutes,policy_timezone
           FROM platform.appointment_reminder_policies WHERE (workspace_id,business_id)=(:w,:b)""",
        w=A,
        b=BA,
    )
    assert (reminder["lead_minutes"], reminder["policy_timezone"]) == (30, ZONE.key)
    record(
        "morning_policy",
        version=current["schedule_version"],
        day="09:45–13:00",
        reminder=dict(reminder),
    )
    return published


async def state(h):
    async def rows(sql):
        return [dict(row) for row in await query(h, sql, w=A)]

    return {
        "appointments": await rows("""
            SELECT id,hold_id,previous_appointment_id,reschedule_option_id,session_id,resource_id,
                   allocation_id,status,visit_start,visit_end,timezone,confirmed_at,cancelled_at,
                   cancel_reason,xmin::text AS xid
              FROM app.appointments WHERE workspace_id=:w ORDER BY id"""),
        "allocations": await rows("""
            SELECT id,resource_id,session_id,kind,lower(occupied) AS busy_start,upper(occupied) AS busy_end,
                   created_at,released_at,release_reason,xmin::text AS xid
              FROM app.resource_allocations WHERE workspace_id=:w ORDER BY id"""),
        "reminders": await rows("""
            SELECT r.id,r.appointment_id,r.allocation_id,r.session_id,r.conversation_id,r.client_id,r.chat_id,
                   r.due_at,r.expires_at,r.policy_revision,r.message_id,r.skip_reason,j.id AS job_id,
                   j.status AS job_status,j.available_at,j.attempt_count,j.error_code,
                   b.id AS outbox_id,b.status AS delivery,b.provider_message_id,m.text,m.provider_chat_id
              FROM platform.appointment_reminders r JOIN platform.messaging_jobs j
                   ON (j.workspace_id,j.id)=(r.workspace_id,r.id)
              LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
              LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(r.workspace_id,r.message_id)
              WHERE r.workspace_id=:w ORDER BY r.due_at,r.id"""),
        "money": {
            "movements": await rows("""
                SELECT id,attempt_id,provider_id,kind,amount_minor,currency,credited,verified_at
                  FROM app.payment_movements WHERE workspace_id=:w ORDER BY id"""),
            "fiscal": await rows("""
                SELECT id,kind,status,amount_minor,provider_movement_id,profile_version_id,due_at
                  FROM platform.fiscal_receipt_obligations WHERE workspace_id=:w ORDER BY id"""),
            "obligations": await rows("""
                SELECT id,order_id,session_id,mode,amount_minor,currency
                  FROM app.payment_obligations WHERE workspace_id=:w ORDER BY id"""),
            "checkouts": await rows("""
                SELECT id,hold_id,obligation_id,provider_id,provider_status,amount_minor,currency
                  FROM app.payment_checkout_attempts WHERE workspace_id=:w ORDER BY id"""),
            "refunds": await rows(
                "SELECT id FROM platform.payment_refund_intents WHERE workspace_id=:w"
            ),
        },
        "conversation": await rows("""
            SELECT c.id,c.last_client_inbound_at,c.control_generation,c.control_mode,
                   t.generation AS rights_generation,t.is_enabled,t.can_reply
              FROM app.conversations c JOIN platform.telegram_connection_state t
                   ON (t.workspace_id,t.connection_id)=(c.workspace_id,c.connection_id)
              WHERE c.workspace_id=:w ORDER BY c.id"""),
        "deliveries": [
            {
                key: value
                for key, value in row.items()
                if key not in ("text", "external_connection_id")
            }
            for row in await deliveries(h)
        ],
    }


async def command_receipt(h, key):
    [row] = await query(
        h,
        """SELECT action,resource_id,recorded_at,result,xmin::text AS xid
            FROM platform.scheduling_command_receipts WHERE (workspace_id,command_key)=(:w,:key)""",
        w=A,
        key=key,
    )
    return dict(row)


def transport(s):
    return {
        "accepted": list(s.wire.accepted),
        "telegram_calls": list(s.wire.calls),
        "verified_gets": list(s.shop.verified_gets),
        "shop_calls": list(s.shop.requests),
        "refunds": list(s.shop.refunds),
    }


async def process_due_goal(worker):
    """Observe the normal database calls for one due job without changing its execution."""
    calls = []
    engine = worker.database._engine.sync_engine

    def observe(_connection, _cursor, statement, params, _context, _many):
        for action in ("appointment_reminder_probe", "appointment_reminder_begin"):
            if f"platform.{action}(" in statement:
                calls.append({"action": action, "job": str(params["job"])})

    event.listen(engine, "before_cursor_execute", observe)
    try:
        assert await worker.run_once()
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    return calls


@asynccontextmanager
async def console(app, auth, facts):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist/index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_config=None, access_log=False))
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", urlsplit(origin).port))
        listener.listen()
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    await asyncio.sleep(0.02)
            process = await asyncio.create_subprocess_exec(
                "node",
                str(frontend / "e2e/m11-2e-f1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={key: value for key, value in os.environ.items() if key != "LD_PRELOAD"},
            )
            errors = asyncio.create_task(process.stderr.read())

            async def send(value):
                process.stdin.write((json.dumps(value, default=str) + "\n").encode())
                await process.stdin.drain()

            async def diagnostics():
                output = (await errors).decode(errors="replace").replace(password, "[redacted]")
                return re.sub(r"https?://[^\s'\"<>]+", "[url]", output)

            async def checkpoint(phase, **data):
                if phase != "proposal":
                    await send({"phase": phase, **data})
                async with asyncio.timeout(55):
                    while True:
                        line = await process.stdout.readline()
                        assert line, await diagnostics()
                        row = json.loads(line)
                        if "checkpoint" in row:
                            assert row["checkpoint"] == phase
                            return row["result"]
                        record("chromium", **row)

            try:
                await send(facts | {"origin": origin, "login": LOGIN, "password": password})
                yield checkpoint
                async with asyncio.timeout(10):
                    assert await process.wait() == 0, await diagnostics()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                await errors
        finally:
            server.should_exit = True
            await serving
