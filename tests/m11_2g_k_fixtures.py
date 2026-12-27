"""Synthetic K1/K2 inputs and read-only observations."""

import asyncio
import json
import os
import re
import socket
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import m11_1b_fixtures
import m11_a1
import uvicorn
from m8_fiscal_fixtures import seed_fiscal_profile
from m8_payment_obligation_fixtures import endpoint, fixed_price, terms
from m8_refund_fixtures import RefundWire
from m11_1b_fixtures import journey
from m11_2a_d1 import PRICE
from m11_2a_d1_fixtures import Wire
from m11_2b_d2 import DEPOSIT
from m11_2e_f1 import owner_view, paid_work
from m11_2e_f1_fixtures import MorningModel, setup_morning
from m11_2f_f2 import CANCEL_REASON, REFUND_REASON
from m11_2f_f2_fixtures import clocks, payment_view
from m11_a1 import ZONE
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_tenancy_postgres import BA, UA, A

MINUTES = {"PREPAYMENT": 2, "REFUND": 3}


def record(stage, **facts):
    print("K", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


class LostAnswerWire(RefundWire):
    def record_refund(self, *args, **kwargs):
        created = super().record_refund(*args, **kwargs)
        # This is shop object metadata, not trusted evidence of the execution instant.
        created["created_at"] = datetime.now(UTC).isoformat()
        return created


@asynccontextmanager
async def paid_chain(h, auth, monkeypatch, *, lost=False):
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(
        m11_1b_fixtures, "ReconciliationWire", LostAnswerWire if lost else RefundWire
    )
    monkeypatch.setattr(m11_1b_fixtures, "setup", setup_morning)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: MorningModel(route, wire.trace))
    profiles = []

    async def profile(harness):
        value = await seed_fiscal_profile(
            harness,
            prepayment_minutes=MINUTES["PREPAYMENT"],
            refund_minutes=MINUTES["REFUND"],
            requires_delivery=True,
        )
        profiles.append(value)
        return value

    monkeypatch.setattr(m11_1b_fixtures, "seed_fiscal_profile", profile)
    async with journey(
        h,
        auth,
        monkeypatch,
        terms("FIXED_DEPOSIT", fixed_price(PRICE), amount=DEPOSIT),
        paid=True,
    ) as s:
        await clocks(h, "late_start" if lost else "main_start")
        run = await paid_work(h, s, auth)
        await owner_view(s, run, run.original)
        [profile_id] = profiles
        [selected_profile] = await query(
            h,
            """SELECT id, route, status, responsible_id, prepayment_minutes, refund_minutes,
                      requires_delivery, effective_from
                 FROM platform.fiscal_receipt_profiles
                WHERE (workspace_id,business_id)=(:w,:b)""",
            w=A,
            b=BA,
        )
        assert dict(selected_profile) == {
            "id": profile_id,
            "route": "MANUAL_OWNER",
            "status": "ACTIVE",
            "responsible_id": UA,
            "prepayment_minutes": MINUTES["PREPAYMENT"],
            "refund_minutes": MINUTES["REFUND"],
            "requires_delivery": True,
            "effective_from": selected_profile["effective_from"],
        }
        record("profile", **selected_profile)
        initial = await payment_view(s, run)
        [prepayment] = initial["fiscal"]
        path, refs = endpoint(run.work, run.checkout["hold_id"])
        base = path.removesuffix("/payment-obligation")
        run.profile = profile_id
        run.fiscal_path = base + "/fiscal-receipts"
        run.refs = {name: str(value) for name, value in refs.items()}
        run.cancel_path = base + f"/booking/{run.original['id']}/cancel"
        run.refund_path = base + "/payment-refunds"
        browser_config = run.client.selection | {
            "workspace": A,
            "business": BA,
            "day": run.day.isoformat(),
            "timezone": ZONE.key,
            "appointment": str(run.original["id"]),
            "obligation": run.payment["id"],
            "payment": prepayment["source_movement_id"],
            "fiscal_path": run.fiscal_path,
            "cancel_path": run.cancel_path,
            "refund_path": run.refund_path,
            "cancel_reason": CANCEL_REASON,
            "refund_reason": REFUND_REASON,
        }
        yield s, run, prepayment, browser_config


async def fiscal_timing(h, receipt):
    [row] = await query(
        h,
        """SELECT r.id,r.kind,r.status,r.error_code,r.profile_version_id,r.source_at,r.due_at,
                  r.registered_by,r.registered_at,r.delivered_by,r.delivered_at,
                  m.id AS movement_id,m.payment_movement_id,m.provider_id,m.verified_at,
                  m.provider_captured_at,lower(m.refund_succeeded_during) AS earliest,
                  upper(m.refund_succeeded_during) AS latest,d.first_request_at
             FROM platform.fiscal_receipt_obligations r JOIN app.payment_movements m
               ON (m.workspace_id,m.business_id,m.id)=(r.workspace_id,r.business_id,r.provider_movement_id)
             LEFT JOIN platform.payment_refund_intents d
               ON (d.workspace_id,d.business_id,d.payment_movement_id,d.provider_id)
                  =(m.workspace_id,m.business_id,m.payment_movement_id,m.provider_id)
            WHERE (r.workspace_id,r.id)=(:w,:id)""",
        w=A,
        id=receipt,
    )
    return dict(row)


async def fiscal_commands(h, receipt):
    return [
        dict(row)
        for row in await query(
            h,
            """SELECT receipt_id,actor_id,action,result_id,recorded_at
               FROM platform.fiscal_receipt_commands
               WHERE (workspace_id,receipt_id)=(:w,:id) ORDER BY recorded_at,action""",
            w=A,
            id=receipt,
        )
    ]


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
                str(frontend / "e2e/m11-2g-k.mjs"),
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
                return re.sub(r"https?://[^\s'\"<>]+|test_[A-Za-z0-9_-]{20,}", "[redacted]", output)

            async def read_result():
                async with asyncio.timeout(65):
                    while True:
                        line = await process.stdout.readline()
                        assert line, await diagnostics()
                        value = json.loads(line)
                        if "result" in value:
                            return value["result"]
                        record("chromium", **value)

            async def check(phase, **data):
                await send({"phase": phase, **data})
                return await read_result()

            try:
                await send(facts | {"origin": origin, "login": LOGIN, "password": password})
                assert await read_result() == "ready"
                yield check
                assert await check("finish") == "finished"
                assert await process.wait() == 0, await diagnostics()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                await errors
        finally:
            server.should_exit = True
            await serving
