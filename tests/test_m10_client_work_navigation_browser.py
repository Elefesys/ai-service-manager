"""Run U2 in Chromium with the locked frontend and an isolated PostgreSQL 18.6 asm_test.

Run directly from the repository root with TEST database settings:
    python tests/test_m10_client_work_navigation_browser.py -q -s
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

    # Use RFC UUID variant and version for the existing synthetic identities.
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
    os.environ["ASM_BROWSER_RUN_M101B"] = "1"
    raise SystemExit(pytest.main([str(Path(__file__)), *sys.argv[1:]]))
else:
    from m9_owner_decision_wait_fixtures import process, ready_http
    from m10_client_work_navigation_fixtures import client_work, counters
    from test_m3_1_native_context_postgres import scalar
    from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
    from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
    from test_m8_payment_reconciliation_postgres import auth as auth
    from test_m8_payment_reconciliation_postgres import db as db
    from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
    from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
    from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
    from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
    from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
    from test_m8_payment_reconciliation_postgres import search_pg as search_pg
    from test_m8_payment_reconciliation_postgres import seeded as seeded
    from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg

__test__ = os.getenv("ASM_BROWSER_RUN_M101B") == "1"
pytestmark = pytest.mark.integration


async def chromium(path, project, journey, env):
    browser = (
        "node",
        "node_modules/@playwright/test/cli.js",
        "test",
        "m10-client-work-navigation",
        "--project",
        project,
        "--grep",
        journey,
    )
    log = path / (journey.split()[0] + ".log")
    async with process(browser, cwd=ROOT / "frontend", log=log, env=env) as runner:
        assert await asyncio.wait_for(runner.wait(), 135) == 0, log.read_text()
    print(log.read_text(), flush=True)


@pytest.mark.parametrize("project", ["chromium-desktop", "chromium-narrow"])
async def test_u2_browser(scheduling_pg, auth, payment_webhook, project, tmp_path):
    async with client_work(scheduling_pg, auth, payment_webhook) as scenario:
        fixture_path, password = tmp_path / "work.json", tmp_path / "password"
        fixture_path.write_text(json.dumps(scenario.fixture), encoding="utf-8")
        password.touch(mode=0o600)
        password.write_text(auth.password.get_secret_value(), encoding="utf-8")
        environment = os.environ | {
            "PYTHONPATH": os.pathsep.join(
                str(path) for path in (ROOT / "backend/src", ROOT / "scripts", ROOT)
            ),
            "ASM_BROWSER_BASE_URL": "http://127.0.0.1:8080",
            "ASM_BROWSER_M101B_FIXTURE": str(fixture_path),
            "ASM_BROWSER_M101B_PYTHON": sys.executable,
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
        before = await counters(scheduling_pg, scenario.provider, scenario.worker)
        async with process(api, cwd=ROOT, log=tmp_path / "api.log") as app:
            await ready_http(app, "http://127.0.0.1:8000/health/ready")
            async with process(vite, cwd=ROOT / "frontend", log=tmp_path / "vite.log") as web:
                await ready_http(web, "http://127.0.0.1:8080/")
                await chromium(tmp_path, project, "reads the original", environment)
                assert await counters(scheduling_pg, scenario.provider, scenario.worker) == before
                await chromium(tmp_path, project, "requires an explicit", environment)
                reviewed = await counters(scheduling_pg, scenario.provider, scenario.worker)
                assert reviewed == before
                print(
                    "R1/R2 PostgreSQL",
                    json.dumps(
                        {
                            "project": project,
                            "navigationEffects": {
                                key: reviewed[key] - before[key] for key in before
                            },
                        }
                    ),
                    flush=True,
                )
                await chromium(tmp_path, project, "decides once", environment)

        approval = UUID(scenario.fixture["approval"]["approval_id"])
        expired = UUID(scenario.fixture["expiring"]["approval_id"])
        decision = await scalar(
            scheduling_pg,
            "SELECT id FROM app.owner_decisions WHERE approval_id=:id AND operation='APPROVE'",
            id=approval,
        )
        assert decision is not None
        assert (
            await scalar(
                scheduling_pg,
                "SELECT count(*) FROM app.owner_decisions WHERE approval_id=:id",
                id=expired,
            )
            == 0
        )
        final = await counters(scheduling_pg, scenario.provider, scenario.worker)
        assert final == reviewed | {"outbox": reviewed["outbox"] + 1}
        outbox = await scalar(
            scheduling_pg,
            """SELECT jsonb_build_object('id',o.id,'kind',o.kind,'status',o.status)
               FROM app.quotes q
               JOIN platform.quote_delivery_intents i
                 ON (i.workspace_id,i.quote_id)=(q.workspace_id,q.id)
               JOIN app.outbox_events o ON (o.workspace_id,o.id)=(i.workspace_id,i.outbox_id)
               WHERE q.request_id=:request AND q.material->>'duration_reference_id'=:decision""",
            request=UUID(scenario.fixture["approval"]["request_id"]),
            decision=str(decision),
        )
        assert outbox and (outbox["kind"], outbox["status"]) == ("SEND_QUOTE_TEXT", "PENDING")
        print(
            "U2 PostgreSQL",
            json.dumps(
                {
                    "project": project,
                    "decision": str(decision),
                    "decisions": 1,
                    "disallowedDecisions": 0,
                    "queuedQuote": outbox["id"],
                    "navigationEffects": {key: reviewed[key] - before[key] for key in before},
                    "decisionEffects": {key: final[key] - reviewed[key] for key in reviewed},
                }
            ),
            flush=True,
        )
