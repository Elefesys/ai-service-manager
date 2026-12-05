"""Run the M9.2B Chromium journeys against an isolated TEST PostgreSQL instance.

Run directly from the repository root with the usual PostgreSQL test settings,
the locked frontend dependencies and Chromium installed. Use local ports 8000
and 8080. This file is outside the default pytest collection.
"""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import httpx
import pytest
import test_tenancy_postgres as tenancy

ROOT = Path(__file__).resolve().parents[1]


def run_browser_fixtures():
    # Override only synthetic fixture identities before importing any of their
    # consumers. The console validates the UUID version and variant at login.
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
    for name in names:
        value = getattr(tenancy, name)
        setattr(tenancy, name, UUID(int=value.int | (4 << 76) | (8 << 60)))
    return pytest.main([str(Path(__file__)), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(run_browser_fixtures())
else:
    from test_auth_postgres import LOGIN
    from test_m9_owner_decision_wait_postgres import (
        NoDelivery,
        at,
        claim_job,
        effects,
        execute_m3_step,
        m3_job,
        prepare_answered_upgrade,
        prepare_revoked_upgrade,
        prepare_works,
        read_card,
        ready,
        replay_m3_after_restart,
        report,
        restarted,
        run_second_m3_mark_after_upgrade,
        scalar,
        serial_clock,
        time,
        wait,
    )
    from test_m9_owner_decision_wait_postgres import approval_pg as approval_pg
    from test_m9_owner_decision_wait_postgres import assessment_pg as assessment_pg
    from test_m9_owner_decision_wait_postgres import auth as auth
    from test_m9_owner_decision_wait_postgres import db as db
    from test_m9_owner_decision_wait_postgres import intake_pg as intake_pg
    from test_m9_owner_decision_wait_postgres import portfolio_runtime_pg as portfolio_runtime_pg
    from test_m9_owner_decision_wait_postgres import pricing_pg as pricing_pg
    from test_m9_owner_decision_wait_postgres import search_pg as search_pg
    from test_m9_owner_decision_wait_postgres import seeded as seeded
    from test_m9_owner_decision_wait_postgres import service_request_pg as service_request_pg


@asynccontextmanager
async def process(command, *, cwd, log, env=None):
    with log.open("wb") as out:
        child = await asyncio.create_subprocess_exec(
            *command, cwd=cwd, env=env, stdout=out, stderr=out
        )
        try:
            yield child
        finally:
            if child.returncode is None:
                child.terminate()
                try:
                    await asyncio.wait_for(child.wait(), 3)
                except TimeoutError:
                    child.kill()
                    await child.wait()


async def ready_http(child, url):
    async with httpx.AsyncClient(trust_env=False) as client, asyncio.timeout(12):
        while child.returncode is None:
            try:
                if (await client.get(url)).status_code == 200:
                    return
            except httpx.ConnectError:
                pass
            await asyncio.sleep(0.2)
    pytest.fail(f"Server stopped before responding at {url}")


async def run_console(auth, fixture, *projects):
    with TemporaryDirectory() as directory:
        path = Path(directory)
        data = path / "fixture.json"
        data.write_text(json.dumps({"login": LOGIN, **fixture}), encoding="utf-8")
        password = path / "password"
        password.touch(mode=0o600)
        password.write_text(auth.password.get_secret_value(), encoding="utf-8")
        env = os.environ | {
            "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
            "ASM_BROWSER_M9_OWNER_FIXTURE_FILE": str(data),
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
            "m9-owner-decision-wait",
            *(arg for project in projects for arg in ("--project", project)),
            "--workers=1",
        )
        async with process(api, cwd=ROOT, log=path / "api.log") as app:
            await ready_http(app, "http://127.0.0.1:8000/health/ready")
            async with process(vite, cwd=ROOT / "frontend", log=path / "vite.log") as web:
                await ready_http(web, "http://127.0.0.1:8080/")
                log = path / "playwright.log"
                async with process(e2e, cwd=ROOT / "frontend", log=log, env=env) as browser:
                    assert await asyncio.wait_for(browser.wait(), 40) == 0, log.read_text()


@pytest.mark.parametrize("linked", [False, True], ids=["m6", "m3"])
@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_real_browser(project, linked, approval_pg, auth):
    h = approval_pg
    _, _, flower, bird, *_ = await prepare_works(h, auth, linked=linked)
    a = await wait(h, flower)
    assert flower["wait_reminders"] == bird["wait_reminders"] == []
    baseline = await effects(h)
    adapter = NoDelivery()
    async with restarted(adapter) as worker:
        if linked:
            escalation = a["escalation_id"]
            due = await scalar(h, "SELECT due_at FROM app.escalations WHERE id=:id", id=escalation)
            async with serial_clock(h) as (_, set_clock):
                await set_clock(due.astimezone(UTC))
                await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_1"))
        else:
            await ready(h, a["job_id"])
            async with at(h, a["due_at"]):
                await worker.execute(await claim_job(h, a["job_id"]))
    flower = await read_card(auth, flower)
    assert len(flower["wait_reminders"]) == 1
    assert await effects(h) == baseline and adapter.calls == 0

    await run_console(auth, {"flower": flower, "bird": bird}, project)

    after = await read_card(auth, flower)
    assert after["status"] == ("REVOKED" if linked else "APPROVED")
    assert after["wait_reminders"] == flower["wait_reminders"]
    assert await read_card(auth, bird) == bird
    # The existing console flow prepares the quote only after the explicit M6
    # decision. Match its pending message separately from the timer above.
    final = await effects(h)
    (quote,) = [
        row for row in final["app.outbox_events"] if row not in baseline["app.outbox_events"]
    ]
    (message,) = [row for row in final["app.messages"] if row not in baseline["app.messages"]]
    assert (quote["kind"], quote["status"], quote["message_id"]) == (
        "SEND_QUOTE_TEXT",
        "PENDING",
        message["id"],
    )
    assert message["conversation_id"] == flower["conversation_id"]
    final["app.messages"].remove(message)
    final["app.outbox_events"].remove(quote)
    assert final == baseline and adapter.calls == 0
    report(
        "browser",
        project=project,
        approval=flower["approval_id"],
        bird=bird["approval_id"],
        linked=linked,
        timer_messages=0,
        timer_outbox=0,
        decision_quote_outbox=quote["id"],
        client_calls=adapter.calls,
    )


async def test_real_browser_after_revocation_on_0047(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    _, _, revoked, bird, legacy, _ = await prepare_revoked_upgrade(h, auth, adapter)
    escalation = legacy["id"]
    before = await effects(h)
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        await set_clock(time(legacy["due_at"]))
        claim = await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_1"))
    await replay_m3_after_restart(adapter, claim)
    await run_console(
        auth,
        {"flower": revoked, "bird": bird, "legacyEscalation": escalation},
        "chromium-desktop",
        "chromium-narrow",
    )
    assert await read_card(auth, revoked) == revoked and await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
    report(
        "R2-browser-upgrade",
        approval=revoked["approval_id"],
        escalation=escalation,
        bird=bird["approval_id"],
        bird_expiry=bird["expires_at"],
        timer_messages=0,
        timer_outbox=0,
        client_calls=0,
    )


async def test_real_browser_after_answer_on_0047(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    _, decided, bird, legacy, _ = await prepare_answered_upgrade(h, auth, adapter)
    before = await effects(h)
    _, (restored, _) = await run_second_m3_mark_after_upgrade(h, auth, adapter, decided, legacy)
    assert await effects(h) == before and not adapter.calls
    await run_console(
        auth,
        {
            "flower": restored,
            "bird": bird,
            "legacyEscalation": legacy["id"],
            "answeredUpgrade": True,
        },
        "chromium-desktop",
        "chromium-narrow",
    )
    assert await read_card(auth, decided) == restored and await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
