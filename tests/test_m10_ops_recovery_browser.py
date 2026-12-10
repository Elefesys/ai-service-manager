"""Chromium U6/U7 on real PostgreSQL with controlled Telegram and TEST shop.

ASM_BROWSER_RUN_M102C=1 pytest -m integration -q -s tests/test_m10_ops_recovery_browser.py
"""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path

import pytest
from asm.foundation import Settings, create_app
from asm.messaging.worker import Worker
from fastapi import Request
from m9_owner_decision_wait_fixtures import process, ready_http
from m10_ops_recovery_fixtures import (
    LOCK_OPERATOR_ROLE,
    NEIGHBOR_LABEL,
    PRIVATE_MARKER,
    WORKSPACE_LABEL,
    crowd_queue,
    delivery_job,
    domain_counts,
    queue_case,
    request_waiting_for_expiry,
    workspace_path,
)
from test_m2_1_postgres import messaging as messaging
from test_m2_1_postgres import query
from test_m2_3_db_postgres import telegram as telegram
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import inbox, movements
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m10_ops_recovery_payment_postgres import resync_setup as resync_setup
from test_tenancy_postgres import A, B
from test_tenancy_postgres import db as db
from test_tenancy_postgres import seeded as seeded
from uvicorn import Config, Server

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8080"
PROXY_ORIGINS = (ORIGIN, "http://127.0.0.1:8000")
PROJECTS = ("chromium-desktop", "chromium-narrow")
__test__ = os.getenv("ASM_BROWSER_RUN_M102C") == "1"
pytestmark = pytest.mark.integration


@asynccontextmanager
async def serve(app):
    server = Server(Config(app, host="127.0.0.1", port=8000, log_level="error", access_log=False))
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(15):
            while not server.started:
                if task.done():
                    task.result()
                    pytest.fail("U6/U7 application stopped during startup")
                await asyncio.sleep(0.05)
        yield
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 8)


async def chromium(app, project, tmp_path, data, operator, *, run_worker=None):
    fixture, password = tmp_path / "u67.json", tmp_path / "operator-password"
    password.touch(mode=0o600)
    password.write_text(operator.password, encoding="utf-8")
    fixture.write_text(json.dumps(data | {"login": operator.login}), encoding="utf-8")
    env = os.environ | {
        "ASM_BROWSER_BASE_URL": ORIGIN,
        "ASM_BROWSER_U67_FIXTURE": str(fixture),
        "ASM_BROWSER_U67_PASSWORD_FILE": str(password),
    }
    vite = ("node", "node_modules/vite/bin/vite.js")
    browser = (
        "node",
        "node_modules/@playwright/test/cli.js",
        "test",
        "m10-ops-recovery",
        "--project",
        project,
        "--grep",
        f"@narrow {data['kind']}",
    )
    log = tmp_path / "playwright.log"
    async with (
        serve(app),
        process(vite, cwd=ROOT / "frontend", log=tmp_path / "vite.log", env=env) as web,
    ):
        await ready_http(web, ORIGIN + "/")
        worker = asyncio.create_task(run_worker()) if run_worker is not None else None
        try:
            async with process(browser, cwd=ROOT / "frontend", log=log, env=env) as run:
                assert await asyncio.wait_for(run.wait(), 60) == 0, log.read_text()
            if worker is not None:
                await worker
        finally:
            if worker is not None and not worker.done():
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
    output = log.read_text()
    assert all(marker not in output for marker in data["markers"])
    print(output, flush=True)


@pytest.mark.parametrize("project", PROJECTS)
async def test_u67_queue_chromium(telegram, project, tmp_path):
    h = telegram
    async with queue_case(h) as case:
        data = {
            "kind": "queue",
            "workspace": str(A),
            "label": WORKSPACE_LABEL,
            "neighbor": NEIGHBOR_LABEL,
            "retry": str(case.retry["id"]),
            "unknown": str(case.unknown["id"]),
            "outbox": str(case.retry["outbox_id"]),
            "inbox": str(case.inbox_id),
            "message": str(case.message_id),
            "markers": [PRIVATE_MARKER],
        }

        async def continue_original():
            async with asyncio.timeout(35):
                while not await query(
                    h,
                    """SELECT id FROM platform.ops_recovery_receipts
                       WHERE workspace_id=:ws AND target_id=:target AND status='ACCEPTED'""",
                    ws=A,
                    target=case.retry["id"],
                ):
                    await asyncio.sleep(0.05)
            assert await Worker(h.kernel, h.adapter, telegram=case.client).run_once()

        await chromium(
            create_app(Settings(auth_origins=PROXY_ORIGINS, auth_peer_limit=400)),
            project,
            tmp_path,
            data,
            case.operator,
            run_worker=continue_original,
        )
        assert case.wire.sends == 2
        assert (await delivery_job(h, case.retry["outbox_id"]))["delivery_status"] == "SENT"
        assert await delivery_job(h, case.unknown["outbox_id"]) == case.unknown


@pytest.mark.parametrize("project", PROJECTS)
async def test_u67_payment_chromium(resync_setup, project, tmp_path):
    h, seed, operator = resync_setup
    label = "u67-payment"
    await query(
        h,
        "UPDATE platform.workspaces SET ops_label=:label WHERE id=:ws RETURNING id",
        label=label,
        ws=seed.workspace_id,
    )
    before = list(seed.wire.verified_gets), seed.wire.posts, await inbox(h, seed.peer_provider_id)
    app = create_app(
        Settings(auth_origins=PROXY_ORIGINS, auth_peer_limit=400),
        recovery_payments=seed.observation(),
    )
    await chromium(
        app,
        project,
        tmp_path,
        {
            "kind": "payment",
            "workspace": str(seed.workspace_id),
            "label": label,
            "payment": str(seed.target_id),
            "markers": [seed.provider_id, seed.peer_provider_id, "https://yoomoney.ru/checkout/"],
        },
        operator,
    )
    gets, posts, peer = before
    assert seed.wire.verified_gets == gets + [("payments", seed.provider_id)]
    assert seed.wire.posts == posts
    assert await inbox(h, seed.peer_provider_id) == peer
    assert (await inbox(h, seed.provider_id))["status"] == "DONE"
    assert len(await movements(h)) == 1


@pytest.mark.parametrize("project", PROJECTS)
async def test_r1_crowded_queue_chromium(telegram, project, tmp_path):
    h = telegram
    async with queue_case(h) as case:
        await crowd_queue(case)
        await chromium(
            create_app(Settings(auth_origins=PROXY_ORIGINS, auth_peer_limit=400)),
            project,
            tmp_path,
            {
                "kind": "crowded",
                "workspace": str(A),
                "label": WORKSPACE_LABEL,
                "neighbor": NEIGHBOR_LABEL,
                "neighborWorkspace": str(B),
                "unknown": str(case.unknown["id"]),
                "unknownCorrelation": str(case.unknown["correlation_id"]),
                "unknownStartedAt": case.unknown["dispatch_started_at"]
                .astimezone(UTC)
                .isoformat()
                .replace("+00:00", "Z"),
                "markers": [PRIVATE_MARKER],
            },
            case.operator,
        )
        assert case.wire.sends == 1
        assert await delivery_job(h, case.unknown["outbox_id"]) == case.unknown


@pytest.mark.parametrize("project", PROJECTS)
@pytest.mark.parametrize("view", ["job", "snapshot"])
async def test_r2_expired_diagnostics_closes_open_workspace_chromium(
    telegram, project, view, tmp_path
):
    h = telegram
    async with queue_case(h) as case:
        if view == "job":
            await crowd_queue(case)
        before = await domain_counts(h)
        responses = []
        marked_reads = asyncio.Lock()
        app = create_app(Settings(auth_origins=PROXY_ORIGINS, auth_peer_limit=400))

        @app.middleware("http")
        async def age_diagnostic_session(request: Request, call_next):
            if request.headers.get("x-u67-test-expiry") != "1":
                return await call_next(request)
            assert request.method == "GET" and request.url.path == workspace_path() + "/diagnostics"
            assert request.query_params.get("job_id") == (
                str(case.unknown["id"]) if view == "job" else None
            )
            # Dev StrictMode can remount the detail before its first fetch completes.
            async with marked_reads:
                if responses:
                    response = await call_next(request)
                else:
                    response = await request_waiting_for_expiry(
                        h.migrator,
                        request,
                        LOCK_OPERATOR_ROLE,
                        case.operator.id,
                        lambda: call_next(request),
                    )
                responses.append(response.status_code)
                return response

        await chromium(
            app,
            project,
            tmp_path,
            {
                "kind": "expires",
                "expiredRead": view,
                "workspace": str(A),
                "label": WORKSPACE_LABEL,
                "unknown": str(case.unknown["id"]),
                "markers": [PRIVATE_MARKER],
            },
            case.operator,
        )
        assert responses and set(responses) == {401}
        assert case.wire.sends == 1
        assert await domain_counts(h) == before
        assert await delivery_job(h, case.unknown["outbox_id"]) == case.unknown
        print(
            f"R2 {project} {view} job={case.unknown['id']} confirmed 401 at database expiry, "
            "additional_sends=0 all domain counts retained",
            flush=True,
        )
