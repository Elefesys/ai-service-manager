"""U4 Chromium against PostgreSQL 18.6 and the normal API.

With isolated TEST PostgreSQL/Storage settings and the Playwright browser:
    ASM_BROWSER_RUN_M102A=1 pytest -m integration -q -s tests/test_m10_platform_ops_browser.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import pytest
from m9_owner_decision_wait_fixtures import process, ready_http
from m10_platform_ops_fixtures import (
    MARKERS,
    OPS_LOGIN,
    OWNER_LOGIN,
    SUCCESSOR_LOGIN,
    WORKER_MARKER,
    Pilot,
    effects,
    prepared_pilot,
)
from test_tenancy_postgres import db as db

ROOT = Path(__file__).resolve().parents[1]
__test__ = os.getenv("ASM_BROWSER_RUN_M102A") == "1"
pytestmark = pytest.mark.integration


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_u4_chromium(db, project, tmp_path):
    line17 = (UUID("56875226-d45b-43f9-a499-940000000017"), "line-17")
    line23 = (UUID("56875226-d45b-43f9-a499-940000000023"), "line-23")
    incident, empty = (line23, line17) if project == "chromium-desktop" else (line17, line23)
    scenario = Pilot(
        workspace=incident[0], label=incident[1], neighbor=empty[0], neighbor_label=empty[1]
    )
    async with prepared_pilot(db, scenario) as prepared:
        await run_chromium(prepared, project, tmp_path)


async def run_chromium(prepared, project, tmp_path):
    f, (operator, _), _, migrator, _, _ = prepared
    evidence = tmp_path / "u4.json"
    password = tmp_path / "password"
    successor_password = tmp_path / "successor-password"
    evidence.write_text(
        json.dumps(
            {
                "workspace": str(f.workspace),
                "neighbor": str(f.neighbor),
                "operator": str(operator),
                "ownerLogin": OWNER_LOGIN,
                "operatorLogin": OPS_LOGIN,
                "successorLogin": SUCCESSOR_LOGIN,
                "workspaceLabel": f.label,
                "neighborLabel": f.neighbor_label,
                "markers": [*MARKERS.values(), WORKER_MARKER],
            }
        ),
        encoding="utf-8",
    )
    for file, value in ((password, f.password), (successor_password, f.successor_password)):
        file.touch(mode=0o600)
        file.write_text(value, encoding="utf-8")
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(p) for p in (ROOT / "backend/src", ROOT, ROOT / "tests")),
        "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
        "ASM_BROWSER_U4_FIXTURE": str(evidence),
        "ASM_BROWSER_U4_PASSWORD_FILE": str(password),
        "ASM_BROWSER_U4_PYTHON": sys.executable,
        "ASM_BROWSER_U4_SUCCESSOR_PASSWORD_FILE": str(successor_password),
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
        "m10-platform-ops-health",
        "--project",
        project,
    )
    log = tmp_path / "playwright.log"
    before = await effects(migrator, f)
    async with process(api, cwd=ROOT, log=tmp_path / "api.log", env=env) as app:
        await ready_http(app, "http://127.0.0.1:8000/health/ready")
        async with process(vite, cwd=ROOT / "frontend", log=tmp_path / "vite.log", env=env) as web:
            await ready_http(web, "http://127.0.0.1:8080/")
            async with process(script, cwd=ROOT / "frontend", log=log, env=env) as run:
                assert await asyncio.wait_for(run.wait(), 70) == 0, log.read_text()
    assert await effects(migrator, f) == before
    for marker in (*MARKERS.values(), WORKER_MARKER):
        assert marker not in log.read_text()
    print(log.read_text(), flush=True)
