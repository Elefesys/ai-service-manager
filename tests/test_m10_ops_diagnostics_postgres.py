"""Read the safe U6 link to a real controlled AI run and its delivery job."""

import json
from datetime import datetime
from decimal import Decimal
from uuid import UUID

import pytest
from asm.ai.contracts import AdapterResponse, Cost, KnowledgeGatewayConfig, ToolCall, Usage
from asm.ai.fake import FakeAdapter
from asm.auth.crypto import new_token
from asm.foundation import Settings
from asm.messaging.errors import Code
from m5_knowledge_search_fixtures import db as db
from m5_knowledge_search_fixtures import search_pg as search_pg
from m5_knowledge_search_fixtures import seeded as seeded
from m10_ops_recovery_fixtures import LOCK_OPERATOR_ROLE, request_waiting_for_expiry
from m10_platform_ops_fixtures import OPS_LOGIN, OPS_PREFIX, OWNER_LOGIN, browser_session, effects
from m10_support_access_fixtures import support as support
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import claim_job
from test_m4_agent import config
from test_m4_delivery_postgres import application, run_turn, source_turn
from test_m10_platform_ops_postgres import ORIGIN, denied, login
from test_m10_support_access_postgres import command, issue, sign_in
from test_tenancy_postgres import A, B

from scripts.provision_local_ops import provision

pytestmark = pytest.mark.integration

PROMPT_MARKER = "U6-PRIVATE-PROMPT-44F7"
TOOL_MARKER = "u6-private-tool-key-412a"
OUTPUT_MARKER = "U6-PRIVATE-OUTPUT-A614"


@pytest.mark.parametrize(
    "view",
    ["session", "workspaces", "health", "diagnostics", "job", "grants", "revision"],
)
async def test_ops_reads_require_live_session_after_waiting_for_role(support, view):
    f, subject = support.platform, support.a
    settings = Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)
    async with browser_session(settings) as owner, browser_session(settings) as ops:
        headers = await sign_in(owner, OWNER_LOGIN, f.password)
        grant = await issue(owner, subject, headers, "r2-ops-read-grant", command(support.operator))
        await sign_in(ops, OPS_LOGIN, f.password, ops=True)
        scope = f"{OPS_PREFIX}/workspaces/{f.workspace}"
        diagnostics = f"{scope}/diagnostics"
        path = {
            "session": f"{OPS_PREFIX}/auth/session",
            "workspaces": f"{OPS_PREFIX}/workspaces",
            "health": f.health(),
            "diagnostics": diagnostics,
            "job": f"{diagnostics}?job_id={f.dead_job}",
            "grants": f"{scope}/support-access",
            "revision": subject.ops_url(grant["id"]),
        }[view]
        before = await effects(support.migrator, f)
        active = await ops.get(path)
        assert active.status_code == 200
        if view == "job":
            assert [row["id"] for row in active.json()["items"]] == [str(f.dead_job)]
        elif view == "grants":
            assert [row["id"] for row in active.json()["items"]] == [grant["id"]]
        elif view == "revision":
            assert active.json()["revision"] == "2"

        expired = await request_waiting_for_expiry(
            support.migrator, ops, LOCK_OPERATOR_ROLE, support.operator, lambda: ops.get(path)
        )
        denied(expired, 401, "SESSION_REQUIRED")
        denied(await ops.get(path), 401, "SESSION_REQUIRED")

        await sign_in(ops, OPS_LOGIN, f.password, ops=True)
        assert (await ops.get(path)).status_code == 200
        async with support.migrator.begin() as conn:
            await conn.execute(
                text("""
                  UPDATE platform.platform_role_assignments SET revoked_at=clock_timestamp()
                  WHERE user_account_id=:operator AND role='PLATFORM_OPERATOR' AND revoked_at IS NULL
                """),
                {"operator": support.operator},
            )
        denied(await ops.get(path), 403, "ACCESS_DENIED")
        assert await effects(support.migrator, f) == before
        print(f"R2 {view} active=200 expired_after_role_wait=401 fresh=200 revoked=403", flush=True)


async def test_ai_delivery_incident_exposes_only_correlated_metadata(search_pg, monkeypatch):
    h = search_pg
    cfg = KnowledgeGatewayConfig.model_validate(
        config(duration_seconds=120).model_dump() | {"prompt_revision": "conversation_v3"}
    )
    used = Usage(input_tokens=5000, output_tokens=100)
    cost = Cost(status="CONFIRMED", amount=Decimal("0.01"), currency="RUB")
    fake = FakeAdapter(
        cfg.route,
        (
            AdapterResponse(
                kind="TOOLS",
                tool_calls=(
                    ToolCall(
                        call_id=TOOL_MARKER,
                        name="read_context",
                        arguments_json='{"query":"current"}',
                    ),
                ),
                usage=used,
                cost=cost,
            ),
            AdapterResponse(
                kind="OUTPUT",
                output_json=json.dumps({"kind": "reply", "text": OUTPUT_MARKER, "reason": None}),
                usage=used,
                cost=cost,
            ),
        ),
    )
    _, source, _ = await source_turn(h, native=True, message_text=PROMPT_MARKER)
    worker, _ = application(h, cfg=cfg, fake=fake)
    _, delivery = await run_turn(h, worker, source)
    assert delivery["selected_kind"] == "reply" and len(fake.requests) == 2
    assert TOOL_MARKER == fake.requests[1].exchanges[0].calls[0].call_id

    job_id, outbox_id, run_id = (delivery[k] for k in ("send_job_id", "outbox_id", "run_id"))
    send = await claim_job(h, job_id)
    before_calls = h.adapter.calls
    await h.kernel.retry(send, Code.DEPENDENCY_UNAVAILABLE)
    assert h.adapter.calls == before_calls
    stored = (
        await query(
            h,
            """
              SELECT j.status,j.version,j.correlation_id,r.snapshot,r.selected_at,r.reads_used,
                c.completed_at,c.completion->>'kind' AS outcome,m.text
              FROM platform.messaging_jobs j
              JOIN platform.ai_deliveries d ON (d.workspace_id,d.send_job_id)=(j.workspace_id,j.id)
              JOIN platform.ai_runs r ON (r.workspace_id,r.id)=(d.workspace_id,d.run_id)
              JOIN platform.ai_provider_calls c ON (c.workspace_id,c.run_id)=(r.workspace_id,r.id)
              JOIN app.messages m ON (m.workspace_id,m.id)=(d.workspace_id,d.message_id)
              WHERE j.id=:job AND c.sequence=2
            """,
            job=job_id,
        )
    )[0]
    if (
        PROMPT_MARKER not in json.dumps(stored["snapshot"], ensure_ascii=False)
        or stored["text"] != OUTPUT_MARKER
    ):
        pytest.fail("U6 fixture lacks its private stored input or reply", pytrace=False)
    assert stored["status"] == "READY" and stored["reads_used"] == 1

    username, password = "u6.synthetic.ai.observer", new_token()
    operator = UUID(
        (await provision("TEST", h.migrator.url, username, password))["user_account_id"]
    )

    async def no_external_request(_transport, _request):
        pytest.fail("U6 reading AI metadata attempted an outbound request", pytrace=False)

    monkeypatch.setattr("httpx.AsyncHTTPTransport.handle_async_request", no_external_request)
    path = f"{OPS_PREFIX}/workspaces/{{}}/diagnostics"
    try:
        async with browser_session(Settings(auth_origins=(ORIGIN,))) as ops:
            result = await login(ops, f"{OPS_PREFIX}/auth", username, password)
            assert result.status_code == 200
            response = await ops.get(path.format(A))
            assert response.status_code == 200
            if any(value in response.text for value in (PROMPT_MARKER, TOOL_MARKER, OUTPUT_MARKER)):
                pytest.fail("U6 emitted private AI material", pytrace=False)
            document = response.json()
            assert document["permissions"] == []
            incident = next(item for item in document["items"] if item["id"] == str(job_id))
            assert (
                incident["kind"],
                incident["job_kind"],
                incident["state"],
                incident["reason_code"],
                incident["subject_id"],
                incident["correlation_id"],
                incident["version"],
                incident["delivery_status"],
                incident["external_started_at"],
            ) == (
                "job",
                "SEND_AI_TEXT",
                "READY",
                "DEPENDENCY_UNAVAILABLE",
                str(outbox_id),
                str(stored["correlation_id"]),
                str(stored["version"]),
                "PENDING",
                None,
            )
            ai = incident["ai"]
            assert set(ai) == {
                "run_id",
                "status",
                "selected_at",
                "provider_outcome",
                "provider_observed_at",
                "tool_reads",
            }
            assert (ai["run_id"], ai["status"], ai["provider_outcome"], ai["tool_reads"]) == (
                str(run_id),
                "SELECTED",
                stored["outcome"],
                stored["reads_used"],
            )
            assert datetime.fromisoformat(ai["selected_at"]) == stored["selected_at"]
            assert datetime.fromisoformat(ai["provider_observed_at"]) == stored["completed_at"]
            other = await ops.get(path.format(B))
            assert other.status_code == 200 and other.json()["items"] == []
        assert h.adapter.calls == before_calls
    finally:
        async with h.migrator.begin() as connection:
            for table in ("auth_sessions", "platform_role_assignments", "auth_credentials"):
                await connection.execute(
                    text(f"DELETE FROM platform.{table} WHERE user_account_id=:actor"),
                    {"actor": operator},
                )
            await connection.execute(
                text("DELETE FROM platform.user_accounts WHERE id=:actor"), {"actor": operator}
            )
