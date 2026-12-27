"""Read-only evidence and the Chromium boundary for F2."""

import asyncio
import json
import os
import re
import socket
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import uvicorn
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m8_fiscal_postgres import receipt_view
from test_m8_manual_payment_api_postgres import activity_url
from test_tenancy_postgres import A


def record(stage, **facts):
    print("F2", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


async def clocks(h, stage):
    postgres = await scalar(h, "SELECT clock_timestamp()")
    python = datetime.now(UTC)
    assert abs((python - postgres).total_seconds()) < 2
    record(
        "clock",
        phase=stage,
        postgres=postgres,
        python=python,
        offset_seconds=int(Path(os.environ["ASM_M11_A1_CLOCK_FILE"]).read_text()),
    )
    return postgres


async def payment_view(s, run):
    hold = SimpleNamespace(hold_id=run.checkout["hold_id"])
    return {
        "obligation": (await owner_get(s.owner, run.payment_path))["obligation"],
        "activity": await owner_get(s.owner, activity_url(run.work, hold.hold_id)),
        "fiscal": (await receipt_view(s.owner, run.work, hold))["items"],
    }


async def refund_intent(h):
    [row] = await query(
        h,
        """SELECT id,workspace_id,business_id,payment_movement_id,actor_id,amount_minor,reason,
                  command_key,recorded_at,status,provider_id,first_request_at,available_at,attempts,
                  lease_token IS NOT NULL AS leased,first_dispatch_lease IS NOT NULL AS authorized
             FROM platform.payment_refund_intents WHERE workspace_id=:w""",
        w=A,
    )
    return dict(row)


def wire_counts(s):
    return {
        "checkout_posts": sum(
            method == "POST" and path == "/v3/payments" for method, path, *_ in s.shop.requests
        ),
        "shop_checks": sum(
            method == "GET" and path == "/v3/payments" for method, path, *_ in s.shop.requests
        ),
        "payment_gets": sum(category == "payments" for category, _ in s.shop.verified_gets),
        "refund_list_gets": s.shop.refund_lists,
        "refund_gets": sum(category == "refunds" for category, _ in s.shop.verified_gets),
        "refund_posts": len(s.shop.refund_posts),
        "accepted": len(s.wire.accepted),
        "confirmations": sum(
            body["text"].startswith("Запись подтверждена") for body, _ in s.wire.accepted
        ),
        "reminders": len(s.wire.reminders),
    }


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
                str(frontend / "e2e/m11-2f-f2.mjs"),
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
                if phase != "original":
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
