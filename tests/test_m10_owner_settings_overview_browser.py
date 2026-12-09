"""Run U3 and the M10.1C usage regressions on PostgreSQL 18.6 and Chromium.

With TEST database/Storage settings and the Playwright browser installed:
    python tests/test_m10_owner_settings_overview_browser.py -q -s
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    import test_tenancy_postgres as tenancy

    # The browser wire validates RFC UUID variants. The SQL fixtures use fixed IDs.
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
    os.environ["ASM_BROWSER_RUN_M101C"] = "1"
    raise SystemExit(pytest.main([str(Path(__file__)), *sys.argv[1:]]))
else:
    from datetime import timedelta

    from m9_owner_decision_wait_fixtures import process, ready_http
    from m10_owner_settings_overview_fixtures import effects, prepare_settings, published_settings
    from sqlalchemy import text
    from test_auth_postgres import LOGIN
    from test_auth_postgres import auth as auth
    from test_m5_portfolio_runtime_postgres import db as db
    from test_m5_portfolio_runtime_postgres import portfolio_runtime_pg as portfolio_runtime_pg
    from test_m5_portfolio_runtime_postgres import search_pg as search_pg
    from test_m5_portfolio_runtime_postgres import seeded as seeded
    from test_tenancy_postgres import BA, BA2, UA, A

__test__ = os.getenv("ASM_BROWSER_RUN_M101C") == "1"
pytestmark = pytest.mark.integration


async def run_owner_settings_browser(fixture, auth, project, tmp_path, test_title):
    fixture_file, password = tmp_path / "settings.json", tmp_path / "password"
    fixture_file.write_text(json.dumps(fixture), encoding="utf-8")
    password.touch(mode=0o600)
    password.write_text(auth.password.get_secret_value(), encoding="utf-8")
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(p) for p in (ROOT / "backend/src", ROOT, ROOT / "tests")),
        "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
        "ASM_BROWSER_M101C_FIXTURE": str(fixture_file),
        "ASM_BROWSER_M101C_PYTHON": sys.executable,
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
    script = (
        "node",
        "node_modules/@playwright/test/cli.js",
        "test",
        "m10-owner-settings-overview",
        "--project",
        project,
        "--grep",
        test_title,
    )
    log = tmp_path / "playwright.log"
    async with process(api, cwd=ROOT, log=tmp_path / "api.log", env=env) as app:
        await ready_http(app, "http://127.0.0.1:8000/health/ready")
        async with process(vite, cwd=ROOT / "frontend", log=tmp_path / "vite.log", env=env) as web:
            await ready_http(web, "http://127.0.0.1:8080/")
            async with process(script, cwd=ROOT / "frontend", log=log, env=env) as browser:
                assert await asyncio.wait_for(browser.wait(), 80) == 0, log.read_text()
    print(log.read_text(), flush=True)


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_u3_browser(portfolio_runtime_pg, auth, project, tmp_path):
    h = portfolio_runtime_pg
    baseline = os.getenv("ASM_BROWSER_M101C_BASELINE") == "1"
    fixture = await prepare_settings(h)
    initial = {"a": await published_settings(h, BA), "b": await published_settings(h, BA2)}
    assert (initial["a"]["minutes"], initial["b"]["minutes"]) == (45, 90)
    fixture["initial"] = initial
    if not baseline:
        from test_m10_owner_ai_usage_postgres import (
            PERIOD_FROM,
            PERIOD_TO,
            seed_dialogue_ai_usage,
            seed_owner_ai_usage,
        )

        async with h.migrator.begin() as c:
            await seed_owner_ai_usage(
                c, workspace=A, business=BA, actor=UA, start=PERIOD_FROM, end=PERIOD_TO
            )
        await seed_dialogue_ai_usage(h, at=PERIOD_FROM + timedelta(seconds=1))
        fixture["period"] = {"from": PERIOD_FROM.isoformat(), "to": PERIOD_TO.isoformat()}
    before = await effects(h)
    try:
        await run_owner_settings_browser(fixture, auth, project, tmp_path, "U3 keeps")
    finally:
        if not baseline:
            async with h.migrator.begin() as c:
                await c.execute(
                    text("""
                    UPDATE platform.workspace_memberships SET status='ACTIVE'
                    WHERE workspace_id=:ws AND user_account_id=:actor
                """),
                    {"ws": A, "actor": UA},
                )
    final = {"a": await published_settings(h, BA), "b": await published_settings(h, BA2)}
    assert final["a"]["minutes"] == 60 and final["a"]["release"] != initial["a"]["release"]
    assert int(final["a"]["version"]) == int(initial["a"]["version"]) + 1
    assert final["b"] == initial["b"]
    after = await effects(h)
    delta = {key: after[key] - before[key] for key in before}
    assert delta == dict.fromkeys(before, 0) | {"releases": 1, "edits": 1, "portfolioPublishes": 1}
    print(
        "U3 PostgreSQL",
        json.dumps(
            {
                "project": project,
                "baseline": baseline,
                "initial": initial,
                "final": final,
                "before": before,
                "after": after,
                "delta": delta,
            }
        ),
        flush=True,
    )


async def check_recorded_usage_browser(h, auth, project, tmp_path, cases, revision):
    from test_m10_owner_ai_usage_postgres import ledger

    fixture = {
        "workspace": str(A),
        "a": str(BA),
        "b": cases["control_business"],
        "login": LOGIN,
        "period": cases["period"],
    }
    before = await effects(h)
    facts_before = (await ledger(h))[:3]
    provider_before = cases["provider_calls"].copy()
    try:
        await run_owner_settings_browser(fixture, auth, project, tmp_path, f"{revision} counts")
    finally:
        after = await effects(h)
        provider_after = cases["provider_calls"]
        assert after == before
        assert (await ledger(h))[:3] == facts_before
        assert provider_after == provider_before
        print(
            f"{revision} PostgreSQL",
            json.dumps(
                {
                    "project": project,
                    "facts": cases["facts"],
                    "before": before,
                    "after": after,
                    "providerBefore": provider_before,
                    "providerAfter": provider_after,
                }
            ),
            flush=True,
        )


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_r1_browser(portfolio_runtime_pg, auth, project, tmp_path):
    if os.getenv("ASM_BROWSER_M101C_BASELINE") == "1":
        pytest.skip("R1 uses the existing 0052 OWNER route")
    from test_m10_owner_ai_usage_postgres import record_owner_usage_response_cases

    h = portfolio_runtime_pg
    await check_recorded_usage_browser(
        h, auth, project, tmp_path, await record_owner_usage_response_cases(h), "R1"
    )


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_r2_browser(portfolio_runtime_pg, auth, project, tmp_path):
    if os.getenv("ASM_BROWSER_M101C_BASELINE") == "1":
        pytest.skip("R2 uses the existing 0052 OWNER route")
    from test_m10_owner_ai_usage_postgres import record_owner_usage_detail_cases

    h = portfolio_runtime_pg
    await check_recorded_usage_browser(
        h, auth, project, tmp_path, await record_owner_usage_detail_cases(h), "R2"
    )
