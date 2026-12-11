"""Chromium at both widths with live owner API backed by synthetic PostgreSQL."""

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    import test_tenancy_postgres as tenancy

    # Browser routes use RFC UUIDs. Map the shared TEST fixture subjects before
    # importing modules that bind them.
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
    from m9_3_reminder_route_fixtures import new_chat, pick_delivered, report
    from m9_owner_decision_wait_fixtures import process, ready_http
    from test_auth_postgres import LOGIN
    from test_m9_3_reminder_route_postgres import legacy_projection, unavailable
    from test_m9_appointment_reminder_postgres import approval_pg as approval_pg
    from test_m9_appointment_reminder_postgres import assessment_pg as assessment_pg
    from test_m9_appointment_reminder_postgres import auth as auth
    from test_m9_appointment_reminder_postgres import db as db
    from test_m9_appointment_reminder_postgres import facts, reach_due
    from test_m9_appointment_reminder_postgres import intake_pg as intake_pg
    from test_m9_appointment_reminder_postgres import portfolio_runtime_pg as portfolio_runtime_pg
    from test_m9_appointment_reminder_postgres import pricing_pg as pricing_pg
    from test_m9_appointment_reminder_postgres import scheduling_pg as scheduling_pg
    from test_m9_appointment_reminder_postgres import search_pg as search_pg
    from test_m9_appointment_reminder_postgres import seeded as seeded
    from test_m9_appointment_reminder_postgres import service_request_pg as service_request_pg

# The PostgreSQL-only CI lane requires every collected case to execute. The
# separate browser command owns Chromium, Vite and the listening API server.
__test__ = os.getenv("ASM_BROWSER_RUN_M9_REMINDER_ROUTE") == "1"
pytestmark = pytest.mark.integration


async def check_page(h, auth, scenario, booked, cause):
    from test_m3_1_native_context_postgres import scalar

    with TemporaryDirectory() as work:
        path = Path(work)
        password, fixture = path / "password", path / "visit.json"
        password.touch(mode=0o600)
        password.write_text(auth.password.get_secret_value(), encoding="utf-8")
        environment = os.environ | {
            "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
            "ASM_BROWSER_M9_REMINDER_ROUTE_FIXTURE": str(fixture),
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
        browser = (
            "node",
            "node_modules/@playwright/test/cli.js",
            "test",
            "m9-3-reminder-route",
            "--project",
            "chromium-desktop",
            "--project",
            "chromium-narrow",
        )
        conversation = scenario.work.selection
        confirmation = await scalar(
            h, "SELECT message_id FROM app.outbox_events WHERE id=:id", id=booked.confirmation
        )
        legacy = cause == "legacy"
        async with process(api, cwd=ROOT, log=path / "api.log") as app:
            await ready_http(app, "http://127.0.0.1:8000/health/ready")
            async with reach_due(h, booked.goal, ready=not legacy, freeze_telegram=False):
                task = (
                    booked.task if legacy else await unavailable(h, auth, scenario, booked, cause)
                )
                fixture.write_text(
                    json.dumps(
                        {
                            "workspace": conversation.workspace_id,
                            "business": conversation.business_id,
                            "login": LOGIN,
                            "task": task,
                            "cause": cause,
                            "confirmation": str(confirmation),
                            "confirmationText": booked.confirmation_text,
                        }
                    ),
                    encoding="utf-8",
                )
                async with process(vite, cwd=ROOT / "frontend", log=path / "vite.log") as web:
                    await ready_http(web, "http://127.0.0.1:8080/")
                    log = path / "playwright.log"
                    async with process(
                        browser, cwd=ROOT / "frontend", log=log, env=environment
                    ) as runner:
                        assert await asyncio.wait_for(runner.wait(), 70) == 0, log.read_text()
        assert await facts(h, booked.appointment) == booked.original
        assert scenario.wire.reminders == []
        report("chromium-" + cause, task=task, sends=0)


@pytest.mark.parametrize("cause", ["closed", "revoked", "legacy"])
async def test_m9_3_browser_task(scheduling_pg, auth, cause):
    from generic_pg_schema import retire_fixture_dispatches
    from test_m2_1_schema_postgres import _migrate

    h = scheduling_pg
    legacy = cause == "legacy"
    async with new_chat(h, auth, controlled=legacy) as scenario:
        if legacy:
            await retire_fixture_dispatches(
                h,
                scenario.work.identity.workspace_id,
                conversation_ids=(scenario.chat.conversation,),
            )
            await _migrate("downgrade", "0049")
            try:
                booked = await pick_delivered(h, scenario)
                booked.task = await legacy_projection(h, auth, scenario, booked)
            finally:
                await _migrate("upgrade", "0057")
        else:
            booked = await pick_delivered(h, scenario)
        await check_page(h, auth, scenario, booked, cause)
