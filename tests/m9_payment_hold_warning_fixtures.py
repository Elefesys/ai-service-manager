"""Chromium at both widths against the real owner API and PostgreSQL TEST fixture."""

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import pytest
import test_tenancy_postgres as tenancy

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    # The console requires versioned UUIDs. Map the shared synthetic fixture IDs
    # before importing their consumers.
    for name in (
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
    ):
        value = getattr(tenancy, name)
        setattr(tenancy, name, UUID(int=value.int | (4 << 76) | (8 << 60)))
    raise SystemExit(pytest.main([str(Path(__file__)), *sys.argv[1:]]))

else:
    from m9_owner_decision_wait_fixtures import process, ready_http
    from test_auth_postgres import LOGIN
    from test_m9_payment_hold_warning_postgres import approval_pg as approval_pg
    from test_m9_payment_hold_warning_postgres import assessment_pg as assessment_pg
    from test_m9_payment_hold_warning_postgres import (
        at,
        checkout_case,
        closed_window_task,
        discover,
        domain,
        enable,
        goal,
        report,
        scalar,
        shop,
    )
    from test_m9_payment_hold_warning_postgres import auth as auth
    from test_m9_payment_hold_warning_postgres import db as db
    from test_m9_payment_hold_warning_postgres import intake_pg as intake_pg
    from test_m9_payment_hold_warning_postgres import portfolio_runtime_pg as portfolio_runtime_pg
    from test_m9_payment_hold_warning_postgres import pricing_pg as pricing_pg
    from test_m9_payment_hold_warning_postgres import scheduling_pg as scheduling_pg
    from test_m9_payment_hold_warning_postgres import search_pg as search_pg
    from test_m9_payment_hold_warning_postgres import seeded as seeded
    from test_m9_payment_hold_warning_postgres import service_request_pg as service_request_pg

pytestmark = pytest.mark.integration


async def test_real_console_closed_reply_window(scheduling_pg, auth):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        with TemporaryDirectory() as work:
            path = Path(work)
            password, fixture = path / "password", path / "checkout.json"
            password.touch(mode=0o600)
            password.write_text(auth.password.get_secret_value(), encoding="utf-8")
            environment = os.environ | {
                "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
                "ASM_BROWSER_M9_HOLD_WARNING_FIXTURE": str(fixture),
                "ASM_BROWSER_PASSWORD_FILE": str(password),
            }
            api = (
                sys.executable,
                "-m",
                "uvicorn",
                "asm.foundation:create_app",
                "--factory",
                "--port",
                "8000",
            )
            vite = ("node", "node_modules/vite/bin/vite.js")
            e2e = (
                "node",
                "node_modules/@playwright/test/cli.js",
                "test",
                "m9-payment-hold-warning",
                "--project",
                "chromium-desktop",
                "--project",
                "chromium-narrow",
                "--workers=1",
            )
            async with process(api, cwd=ROOT, log=path / "api.log") as app:
                await ready_http(app, "http://127.0.0.1:8000/health/ready")
                async with at(h, planned["due_at"]):
                    task = await closed_window_task(h, auth, case, planned)
                    before, before_shop = await domain(h), shop(case)
                    fixture.write_text(
                        json.dumps(
                            {
                                "workspace": case.work.selection.workspace_id,
                                "business": case.work.selection.business_id,
                                "login": LOGIN,
                                "task": task,
                                "linkMessage": str(
                                    await scalar(
                                        h,
                                        "SELECT message_id FROM app.outbox_events WHERE id=:id",
                                        id=case.attempt["outbox_id"],
                                    )
                                ),
                            }
                        ),
                        encoding="utf-8",
                    )
                    async with process(vite, cwd=ROOT / "frontend", log=path / "vite.log") as web:
                        await ready_http(web, "http://127.0.0.1:8080/")
                        log = path / "playwright.log"
                        async with process(
                            e2e, cwd=ROOT / "frontend", log=log, env=environment
                        ) as browser:
                            assert await asyncio.wait_for(browser.wait(), 45) == 0, log.read_text()
                    assert case.wire.sends() == {"link": 1, "warning": 0, "confirmation": 0}
                    assert await domain(h) == before and shop(case) == before_shop
        report("browser", case, await goal(h, case.hold.hold_id), task=task, console_sends=0)
