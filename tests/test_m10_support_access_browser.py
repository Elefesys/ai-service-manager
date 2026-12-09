"""Chromium U5 with the server clock and isolated PostgreSQL 18.6.

ASM_BROWSER_RUN_M102B=1 pytest -m integration -q -s tests/test_m10_support_access_browser.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from m9_owner_decision_wait_fixtures import process, ready_http
from m10_platform_ops_fixtures import OPS_LOGIN, OWNER_LOGIN
from m10_support_access_fixtures import (
    BUSINESS_NAME,
    MARKERS,
    REASON,
    audit,
    prepared_support,
    snapshot,
)
from test_tenancy_postgres import db as db

ROOT = Path(__file__).resolve().parents[1]
__test__ = os.getenv("ASM_BROWSER_RUN_M102B") == "1"
pytestmark = pytest.mark.integration


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_u5_chromium(db, project, tmp_path):
    async with prepared_support(db) as pilot:
        fixture = tmp_path / "u5.json"
        fixture.write_text(
            json.dumps(
                {
                    "workspace": str(pilot.platform.workspace),
                    "operator": str(pilot.operator),
                    "workspaceLabel": pilot.platform.label,
                    "neighborLabel": pilot.platform.neighbor_label,
                    "businessName": BUSINESS_NAME,
                    "ownerLogin": OWNER_LOGIN,
                    "operatorLogin": OPS_LOGIN,
                    "request": str(pilot.a.request),
                    "otherRequest": str(pilot.b.request),
                    "conversation": str(pilot.a.conversation),
                    "ownerURL": pilot.a.owner_url,
                    "otherOwnerURL": pilot.b.owner_url,
                    "markers": MARKERS,
                    "reason": REASON,
                }
            ),
            encoding="utf-8",
        )
        owner_secret, ops_secret = tmp_path / "owner-password", tmp_path / "ops-password"
        for file in (owner_secret, ops_secret):
            file.touch(mode=0o600)
            file.write_text(pilot.platform.password, encoding="utf-8")

        env = os.environ | {
            "PYTHONPATH": os.pathsep.join(
                str(p) for p in (ROOT / "backend/src", ROOT, ROOT / "tests")
            ),
            "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
            "ASM_BROWSER_U5_FIXTURE": str(fixture),
            "ASM_BROWSER_U5_PYTHON": sys.executable,
            "ASM_BROWSER_U5_OWNER_PASSWORD_FILE": str(owner_secret),
            "ASM_BROWSER_U5_OPS_PASSWORD_FILE": str(ops_secret),
            "ASM_AUTH_PEER_LIMIT": "400",
        }
        cmd = (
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
            "m10-support-access",
            "--project",
            project,
        )
        before = await snapshot(pilot)
        log = tmp_path / "playwright.log"
        async with process(cmd, cwd=ROOT, log=tmp_path / "api.log", env=env) as app:
            await ready_http(app, "http://127.0.0.1:8000/health/ready")
            async with process(
                vite, cwd=ROOT / "frontend", log=tmp_path / "vite.log", env=env
            ) as web:
                await ready_http(web, "http://127.0.0.1:8080/")
                async with process(browser, cwd=ROOT / "frontend", log=log, env=env) as run:
                    assert await asyncio.wait_for(run.wait(), 115) == 0, log.read_text()
        assert await snapshot(pilot) == before
        rows = await audit(pilot)
        revoked = [row for row in rows if row["action"] == "REVOKED"]
        expired = [row for row in rows if row["reason_code"] == "GRANT_EXPIRED"]
        role_denials = [row for row in rows if row["reason_code"] == "ROLE_REQUIRED"]
        assert len(revoked) == 1 and len(expired) >= 2
        assert {row["actor_id"] for row in role_denials} == {pilot.operator}
        assert all(row["grant_id"] != revoked[0]["grant_id"] for row in expired)
        assert {row["actor_id"] for row in expired} == {pilot.operator}
        for marker in MARKERS:
            assert marker not in str(rows) and marker not in log.read_text()
        print(log.read_text(), flush=True)
