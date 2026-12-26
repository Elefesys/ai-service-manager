"""E2 evidence and synchronization with the two live Chromium pages."""

import asyncio
import json
import re
import socket
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from m11_2b_d2_fixtures import restart
from m11_2c_e1_fixtures import external, state
from m11_a1_fixtures import drain
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m8_payment_reconciliation_postgres import inbox, notify


def record(stage, **facts):
    print("E2", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


async def counts_all(h):
    [row] = await query(
        h,
        """SELECT (SELECT count(*) FROM app.payment_movements) AS movements,
                  (SELECT count(*) FROM app.payment_checkout_attempts) AS checkouts,
                  (SELECT count(*) FROM platform.manual_payment_movements) AS manual,
                  (SELECT count(*) FROM platform.payment_reconciliation_inbox
                      WHERE reason='UNBOUND_PAYMENT') AS unbound""",
    )
    return dict(row)


def snapshot(stage, data, effects, totals, **facts):
    confirmation = [
        {key: value for key, value in row.items() if key not in ("text", "external_connection_id")}
        for row in data["deliveries"]
        if row["kind"] == "SEND_PAID_HOLD_CONFIRMATION"
    ]
    record(
        stage,
        totals=totals,
        movements=data["movements"],
        fiscal=data["fiscal"],
        appointments=data["appointments"],
        allocations=data["allocations"],
        applications=data["applications"],
        apply_jobs=[job for job in data["jobs"] if job["kind"] == "APPLY_PAID_HOLD"],
        reminders=data["reminders"],
        confirmation=confirmation,
        refunds=len(data["refunds"]),
        accepted=len(effects["accepted"]),
        shop_posts=sum(call[:2] == ("POST", "/v3/payments") for call in effects["shop_calls"]),
        provider_gets=effects["verified_gets"],
        dead=sum(job["status"] == "DEAD" for job in data["jobs"]),
        **facts,
    )


def owner_data(view):
    return view | {
        "calendar": {key: value for key, value in view["calendar"].items() if key != "now"}
    }


async def replay(h, s, webhook, a, b, provider_ids, label):
    original_inbox = [dict(await inbox(h, key)) for key in provider_ids]
    original_state, effects, totals = await state(h), external(s), await counts_all(h)
    async with AsyncExitStack() as stack:
        after_restart = [
            restart(h, s, client.worker, stack, f"e2-{label}-{side}")
            for side, client in (("a", a), ("b", b))
        ]
        for key in provider_ids:
            assert await notify(webhook, key) == 200
        for worker, model in after_restart:
            assert await worker.database.recover_expired() == 0
            await drain(h, worker, before_reminder=True)
            assert not model.requests
    current_inbox = [dict(await inbox(h, key)) for key in provider_ids]
    current_state, current_effects, current_totals = (
        await state(h),
        external(s),
        await counts_all(h),
    )
    snapshot(
        label,
        current_state,
        current_effects,
        current_totals,
        provider_ids=provider_ids,
        inbox=current_inbox,
        workers=[worker.worker_id for worker, _ in after_restart],
    )
    assert current_inbox == original_inbox
    assert current_state == original_state and current_totals == totals
    same_transport = current_effects == effects
    assert same_transport, "A replay changed the calls or the delivered messages"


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
                str(frontend / "e2e/m11-2d-e2.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            errors = asyncio.create_task(process.stderr.read())

            async def send(value):
                process.stdin.write((json.dumps(value, default=str) + "\n").encode())
                await process.stdin.drain()

            async def diagnostics():
                output = (await errors).decode(errors="replace").replace(password, "[redacted]")
                return re.sub(r"https?://[^\s'\"<>]+", "[url]", output)

            async def checkpoint(phase, **data):
                if phase != "initial":
                    await send({"phase": phase, **data})
                rows = []
                async with asyncio.timeout(45):
                    while True:
                        line = await process.stdout.readline()
                        assert line, await diagnostics()
                        row = json.loads(line)
                        if "checkpoint" in row:
                            assert row["checkpoint"] == phase
                            break
                        record("chromium", **row)
                        rows.append(row)
                assert len(rows) == 2 and all(row["phase"] == phase for row in rows)
                assert {(row["width"], row["height"]) for row in rows} == {(1280, 720), (393, 727)}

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
