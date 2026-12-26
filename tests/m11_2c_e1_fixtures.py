"""Read-only evidence and the browser boundary for E1."""

import asyncio
import json
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from m7_scheduling_fixtures import Work
from m8_payment_obligation_fixtures import get_path
from m11_2a_d1 import deliveries
from m11_2b_d2 import allocations
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_owner_day_postgres import conflicts_route, day_route
from test_tenancy_postgres import A


def record(stage, **fields):
    print("E1", json.dumps({"stage": stage, **fields}, default=str, ensure_ascii=False), flush=True)


async def exact_expiry(h, checkout):
    [result] = await query(
        h,
        """SELECT clock_timestamp() AS db_now,h.expires_at,l.released_at,
                   platform.scheduling_paid_hold_problem(t,h,o,h.resource_id,h.expires_at) AS issue
             FROM app.payment_checkout_attempts t
             JOIN app.reservation_holds h
               ON (h.workspace_id,h.business_id,h.id)=(t.workspace_id,t.business_id,t.hold_id)
             JOIN app.availability_options o
               ON (o.workspace_id,o.business_id,o.id)=(h.workspace_id,h.business_id,h.option_id)
             JOIN app.resource_allocations l
               ON (l.workspace_id,l.business_id,l.id)=(h.workspace_id,h.business_id,h.allocation_id)
            WHERE (t.workspace_id,t.id)=(:w,:t)""",
        w=A,
        t=checkout["attempt_id"],
    )
    record("exact_expiry", hold=checkout["hold_id"], **dict(result))
    assert result["db_now"] < result["expires_at"] == checkout["expires_at"]
    assert (result["released_at"], result["issue"]) == (None, "HOLD_EXPIRED")


async def state(h):
    async def rows(sql):
        return [dict(row) for row in await query(h, sql, w=A)]

    return {
        "movements": await rows("""
            SELECT m.id,m.attempt_id,m.provider_id,m.kind,m.amount_minor,m.currency,m.credited,
                   m.verified_at,t.hold_id,t.obligation_id,t.client_id,t.conversation_id,o.order_id,
                   t.session_id
            FROM app.payment_movements m JOIN app.payment_checkout_attempts t
              ON (t.workspace_id,t.business_id,t.id)=(m.workspace_id,m.business_id,m.attempt_id)
            JOIN app.payment_obligations o
              ON (o.workspace_id,o.business_id,o.id)=(t.workspace_id,t.business_id,t.obligation_id)
            WHERE m.workspace_id=:w ORDER BY m.id"""),
        "appointments": await rows("""
            SELECT id,hold_id,session_id,allocation_id,status,visit_start,visit_end,timezone,confirmed_at
            FROM app.appointments WHERE workspace_id=:w ORDER BY id"""),
        "allocations": await allocations(h),
        "applications": await rows("""
            SELECT id,hold_id,obligation_id,attempt_id,appointment_id,message_id,outbox_id,issue,credited_minor
            FROM platform.paid_hold_results WHERE workspace_id=:w ORDER BY id"""),
        "fiscal": await rows("""
            SELECT id,provider_movement_id,profile_version_id,kind,amount_minor,status,source_at,due_at
            FROM platform.fiscal_receipt_obligations WHERE workspace_id=:w ORDER BY id"""),
        "reminders": await rows("""
            SELECT r.id,r.appointment_id,r.allocation_id,r.session_id,r.client_id,r.conversation_id,
                   r.due_at,r.expires_at,r.message_id,r.skip_reason,j.status,j.attempt_count
            FROM platform.appointment_reminders r JOIN platform.messaging_jobs j
              ON (j.workspace_id,j.id)=(r.workspace_id,r.id)
            WHERE r.workspace_id=:w ORDER BY r.id"""),
        "jobs": await rows("""
            SELECT id,kind,step,status,attempt_count,error_code,correlation_id,outbox_id
            FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY id"""),
        "deliveries": [dict(row) for row in await deliveries(h)],
        "refunds": await rows(
            "SELECT id FROM platform.payment_refund_intents WHERE workspace_id=:w"
        ),
    }


def assert_b_preserved(before, later):
    for key in ("appointments", "allocations", "deliveries", "reminders", "refunds"):
        assert later[key] == before[key], key
    for key in ("movements", "applications", "fiscal", "jobs"):
        previous = {row["id"]: row for row in before[key]}
        assert {row["id"]: row for row in later[key] if row["id"] in previous} == previous, key


def external(s):
    return {
        "telegram_calls": list(s.wire.calls),
        "accepted": list(s.wire.accepted),
        "shop_calls": list(s.shop.requests),
        "verified_gets": list(s.shop.verified_gets),
        "refunds": list(s.shop.refunds),
        "ai_calls": list(s.wire.trace),
        "embedding_calls": len(s.embeddings.requests),
    }


def evidence(stage, snapshot, effects, **details):
    deliveries_safe = [
        {key: value for key, value in row.items() if key not in ("text", "external_connection_id")}
        for row in snapshot["deliveries"]
    ]
    facts = {key: values for key, values in snapshot.items() if key != "jobs"}
    facts["deliveries"] = deliveries_safe
    record(
        stage,
        **facts,
        job_counts={
            status: sum(row["status"] == status for row in snapshot["jobs"])
            for status in ("READY", "SUCCEEDED", "DEAD")
        },
        apply_jobs=[job for job in snapshot["jobs"] if job["kind"] == "APPLY_PAID_HOLD"],
        accepted=len(effects["accepted"]),
        shop_posts=sum(call[0] == "POST" for call in effects["shop_calls"]),
        telegram_calls=len(effects["telegram_calls"]),
        provider_gets=effects["verified_gets"],
        **details,
    )


async def owner_view(s, a, b, a_hold, b_hold, day):
    work_a, work_b = Work(a.url, a.agreement), Work(b.url, b.agreement)
    root = (
        f"/api/v1/workspaces/{a.selection['workspace_id']}/businesses/{a.selection['business_id']}"
    )
    a_payment = get_path(work_a, str(a_hold["hold_id"]))
    b_payment = get_path(work_b, str(b_hold["hold_id"]))
    return {
        "reviews": await owner_get(s.owner, root + "/payment-reconciliation-reviews"),
        "review_work": await owner_get(s.owner, conflicts_route(hold_id=a_hold["hold_id"])),
        "booking_a": (await owner_get(s.owner, work_a.booking_url()))["booking"],
        "booking_b": (await owner_get(s.owner, work_b.booking_url()))["booking"],
        "payment_a": await owner_get(s.owner, a_payment),
        "payment_b": await owner_get(s.owner, b_payment),
        "activity_a": await owner_get(
            s.owner, a_payment.replace("/payment-obligation?", "/payment-activity?")
        ),
        "activity_b": await owner_get(
            s.owner, b_payment.replace("/payment-obligation?", "/payment-activity?")
        ),
        "calendar": await owner_get(s.owner, day_route(day)),
    }


async def browser(app, auth, facts):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist/index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(
        facts | {"origin": origin, "login": LOGIN, "password": password}, default=str
    )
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
                str(frontend / "e2e/m11-2c-e1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(90):
                    stdout, stderr = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        finally:
            server.should_exit = True
            await serving
    reports = [json.loads(line) for line in stdout.splitlines()]
    for row in reports:
        record("chromium", **row)
    output = stderr.decode(errors="replace").replace(password, "[redacted]")
    assert process.returncode == 0, re.sub(r"https?://[^\s'\"<>]+", "[url]", output)
    assert len(reports) == 4
    assert {(row["width"], row["height"], row["phase"]) for row in reports} == {
        (w, height, phase)
        for w, height in ((1280, 720), (393, 727))
        for phase in ("initial", "reload")
    }
