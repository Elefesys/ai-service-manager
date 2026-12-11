"""U5 through the normal session cookies, HTTP commands and PostgreSQL runtime role."""

import asyncio
import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from asm.auth.crypto import token_verifier
from asm.foundation import Settings
from asm.ops.auth import ops_verifier
from generic_pg_schema import assert_current_schema, assert_schema
from m10_platform_ops_fixtures import (
    OPS_LOGIN,
    OWNER_LOGIN,
    SUCCESSOR_LOGIN,
    browser_session,
    revoke,
)
from m10_support_access_fixtures import API, MARKERS, OPS, REASON, audit, snapshot
from m10_support_access_fixtures import support as support
from sqlalchemy import text
from test_m2_1_schema_postgres import _migrate
from test_m10_platform_ops_postgres import ORIGIN, denied, login
from test_tenancy_postgres import db as db

pytestmark = pytest.mark.integration


async def sign_in(client, login_name, password, *, ops=False):
    prefix = f"{OPS}/auth" if ops else f"{API}/auth"
    response = await login(client, prefix, login_name, password)
    assert response.status_code == 200, response.json()
    return {"Origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]}


def command(operator, minutes=15):
    return {
        "operator_id": str(operator),
        "scope": "REQUEST_REVISION_READ",
        "reason": REASON,
        "ttl_minutes": minutes,
    }


async def post_grant(owner, subject, headers, key, body):
    return await owner.post(
        subject.owner_url, headers=headers | {"Idempotency-Key": key}, json=body
    )


async def issue(owner, subject, headers, key, body):
    response = await post_grant(owner, subject, headers, key, body)
    assert response.status_code == 200, response.json()
    grant = response.json()
    assert datetime.fromisoformat(grant["expires_at"]) - datetime.fromisoformat(
        grant["issued_at"]
    ) == timedelta(minutes=body["ttl_minutes"])
    return grant


@pytest.mark.asyncio
async def test_owner_grants_one_subject_and_audits_each_support_outcome(support, monkeypatch):
    from httpx import AsyncHTTPTransport

    async def external_request(_transport, _request):
        raise AssertionError("Unexpected outbound HTTP during U5")

    monkeypatch.setattr(AsyncHTTPTransport, "handle_async_request", external_request)
    f, a, b = support.platform, support.a, support.b
    before = await snapshot(support)
    async with support.migrator.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO platform.platform_role_assignments(user_account_id,role) VALUES(:owner,'PLATFORM_OPERATOR')"
            ),
            {"owner": f.owner},
        )
    settings = Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)
    async with (
        browser_session(settings) as owner,
        browser_session(settings) as ops,
        browser_session(settings) as other,
    ):
        assert (await ops.get("/health/ready")).status_code == 200
        denied(await ops.get(a.ops_url(uuid4())), 401, "SESSION_REQUIRED")
        owner_headers = await sign_in(owner, OWNER_LOGIN, f.password)
        ops_headers = await sign_in(ops, OPS_LOGIN, f.password, ops=True)
        await sign_in(other, SUCCESSOR_LOGIN, f.successor_password, ops=True)
        directory = f"{OPS}/workspaces/{f.workspace}/support-access"
        assert (await ops.get(f.health())).json()["outbox"]["depth"] == 2
        assert (await ops.get(directory)).json() == {"items": []}
        denied(await ops.get(a.ops_url(uuid4())), 403, "ACCESS_DENIED")
        denied(await owner.get(a.ops_url(uuid4())), 403, "ACCESS_DENIED")
        denied(await owner.get(support.foreign.owner_url), 403, "ACCESS_DENIED")
        denied(await ops.get(a.owner_url), 401, "SESSION_REQUIRED")
        denied(
            await post_grant(ops, a, ops_headers, "ops-issue", command(support.other_operator)),
            401,
            "SESSION_REQUIRED",
        )
        staff = await owner.get(a.owner_url + "/staff", params={"login": OPS_LOGIN})
        assert staff.json() == {"id": str(support.operator), "login": OPS_LOGIN}
        assert (
            await owner.get(a.owner_url + "/staff", params={"login": OWNER_LOGIN})
        ).json() is None
        denied(
            await post_grant(owner, a, owner_headers, "self", command(f.owner)),
            403,
            "ACCESS_DENIED",
        )

        body = command(support.operator)
        first, replay = await asyncio.gather(
            issue(owner, a, owner_headers, "original-confirmation", body),
            issue(owner, a, owner_headers, "original-confirmation", body),
        )
        assert first == replay
        changed = await post_grant(
            owner, a, owner_headers, "original-confirmation", body | {"ttl_minutes": 14}
        )
        denied(changed, 409, "INVALID_REQUEST")
        grant_id = first["id"]
        assert first["scope"] == "REQUEST_REVISION_READ" and first["status"] == "ACTIVE"
        assert first["operator_login"] == OPS_LOGIN and first["reason"] == REASON
        assert (await owner.get(a.owner_url)).json() == {"items": [first]}
        assert (await owner.get(b.owner_url)).json() == {"items": []}
        assert (await other.get(directory)).json() == {"items": []}
        assert (await ops.get(f"{OPS}/workspaces/{f.neighbor}/support-access")).json() == {
            "items": []
        }
        listed = await ops.get(directory)
        assert listed.json() == {
            "items": [
                {
                    "id": grant_id,
                    "request_id": str(a.request),
                    "business_id": str(a.business),
                    "expires_at": first["expires_at"],
                }
            ]
        }
        allowed = await ops.get(a.ops_url(grant_id))
        assert allowed.status_code == 200 and allowed.headers["cache-control"] == "no-store"
        assert allowed.json() == {"request_id": str(a.request), "state": "DRAFT", "revision": "2"}
        revision_url = (
            f"{API}/workspaces/{a.workspace}/businesses/{a.business}/intake"
            f"/conversations/{a.conversation}/service-requests/{a.request}"
        )
        denied(
            await ops.patch(
                revision_url, headers=ops_headers | {"Idempotency-Key": "ops-revise"}, json={}
            ),
            401,
            "SESSION_REQUIRED",
        )
        for client, path in (
            (ops, b.ops_url(grant_id)),
            (other, a.ops_url(grant_id)),
            (ops, support.foreign.ops_url(grant_id)),
            (owner, a.ops_url(grant_id)),
            (ops, a.ops_url(grant_id).replace(str(a.business), str(uuid4()))),
        ):
            denied(await client.get(path), 403, "ACCESS_DENIED")

        revoke_url = a.owner_url + f"/{grant_id}/revoke"
        result = await owner.post(revoke_url, headers=owner_headers, json={})
        assert result.status_code == 200 and result.json()["status"] == "REVOKED"
        assert (
            await owner.post(revoke_url, headers=owner_headers, json={})
        ).json() == result.json()
        denied(await ops.get(a.ops_url(grant_id)), 403, "ACCESS_DENIED")
        assert (await ops.get(directory)).json() == {"items": []}

        expires = await issue(owner, a, owner_headers, "expiry", command(support.operator, 1))
        assert (await ops.get(a.ops_url(expires["id"]))).status_code == 200
        async with support.migrator.begin() as connection:
            await connection.execute(
                text("""
                  UPDATE platform.support_access_grants SET expires_at=clock_timestamp()
                  WHERE id=CAST(:id AS uuid) AND revoked_at IS NULL
                """),
                {"id": expires["id"]},
            )
        denied(await ops.get(a.ops_url(expires["id"])), 403, "ACCESS_DENIED")
        assert (await owner.get(a.owner_url)).json()["items"][0]["status"] == "EXPIRED"
        assert (await ops.get(directory)).json() == {"items": []}

        roles = await issue(owner, a, owner_headers, "role-revocation", body)
        assert roles["status"] == "ACTIVE" and roles["revoked_at"] is None
        await revoke(support.migrator, support.operator)
        denied(await ops.get(a.ops_url(roles["id"])), 403, "ACCESS_DENIED")
        denied(await ops.get(directory), 403, "ACCESS_DENIED")
        reloaded = await owner.get(a.owner_url)
        assert reloaded.status_code == 200
        grants = {item["id"]: item for item in reloaded.json()["items"]}
        assert grants[roles["id"]] == roles | {"status": "ROLE_INACTIVE"}
        assert grants[grant_id]["status"] == "REVOKED"
        assert grants[expires["id"]]["status"] == "EXPIRED"
        print(
            "U5 R1 role revocation",
            json.dumps(
                {
                    "id": roles["id"],
                    "expires_at": roles["expires_at"],
                    "owner": grants[roles["id"]]["status"],
                    "ops": 403,
                }
            ),
            flush=True,
        )
        assert (await other.get(f.health())).status_code == 200

    rows = await audit(support)
    assert len({row["correlation_id"] for row in rows}) == len(rows)
    assert all(row["occurred_at"].tzinfo is not None for row in rows)
    owner_events = [row for row in rows if row["actor_kind"] == "OWNER"]
    assert [row["action"] for row in owner_events] == ["ISSUED", "REVOKED", "ISSUED", "ISSUED"]
    assert all(row["actor_id"] == f.owner and row["outcome"] == "ALLOWED" for row in owner_events)
    allowed_reads = [row for row in rows if row["action"] == "READ" and row["outcome"] == "ALLOWED"]
    assert {str(row["grant_id"]) for row in allowed_reads} == {grant_id, expires["id"]}
    assert all(
        row["actor_kind"] == "PLATFORM_SUPPORT"
        and row["actor_id"] == support.operator
        and row["reason_code"] == "ACTIVE_GRANT"
        and (row["workspace_id"], row["business_id"], row["request_id"])
        == (a.workspace, a.business, a.request)
        for row in allowed_reads
    )
    reads_denied = [row for row in rows if row["action"] == "READ" and row["outcome"] == "DENIED"]
    assert {"GRANT_REQUIRED", "GRANT_REVOKED", "GRANT_EXPIRED", "ROLE_REQUIRED"} == {
        row["reason_code"] for row in reads_denied
    }
    assert any(
        row["actor_id"] == support.other_operator and row["request_id"] == a.request
        for row in reads_denied
    )
    assert any(
        row["workspace_id"] == support.foreign.workspace
        and row["request_id"] == support.foreign.request
        for row in reads_denied
    )
    for marker in MARKERS:
        assert marker not in listed.text and marker not in allowed.text and marker not in str(rows)
    assert await snapshot(support) == before
    assert before["revisions"] == {a.request: 2, b.request: 1, support.foreign.request: 1}
    print(
        "U5 API",
        json.dumps(
            {
                "read": allowed.json(),
                "denied": {"error": {"code": "ACCESS_DENIED"}},
                "audit": [
                    {
                        key: str(row[key])
                        for key in (
                            "actor_kind",
                            "workspace_id",
                            "request_id",
                            "grant_id",
                            "action",
                            "outcome",
                            "reason_code",
                            "occurred_at",
                            "correlation_id",
                        )
                    }
                    | {
                        "actor": "OWNER-1"
                        if row["actor_id"] == f.owner
                        else "OPS-1"
                        if row["actor_id"] == support.operator
                        else "OPS-2"
                    }
                    for row in rows
                ],
                "effects": before | {"revisions": [2, 1, 1]},
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


@pytest.mark.parametrize("with_grant", [True, False], ids=["grant-and-audit", "audit-only"])
@pytest.mark.asyncio
async def test_0054_refuses_downgrade_with_support_access_history(support, with_grant):
    f, a = support.platform, support.a
    settings = Settings(auth_origins=(ORIGIN,))
    async with browser_session(settings) as ops:
        await sign_in(ops, OPS_LOGIN, f.password, ops=True)
        if with_grant:
            async with browser_session(settings) as owner:
                headers = await sign_in(owner, OWNER_LOGIN, f.password)
                grant = await issue(
                    owner, a, headers, "downgrade-protection", command(support.operator)
                )
            assert (await ops.get(a.ops_url(grant["id"]))).status_code == 200
        else:
            denied(await ops.get(a.ops_url(uuid4())), 403, "ACCESS_DENIED")

    history = text("""
      SELECT version_num,
        (SELECT COALESCE(jsonb_agg(to_jsonb(g) ORDER BY g.id), '[]'::jsonb)
         FROM platform.support_access_grants g) AS grants,
        (SELECT COALESCE(jsonb_agg(to_jsonb(a) ORDER BY a.occurred_at,a.correlation_id), '[]'::jsonb)
         FROM platform.support_access_audit a) AS audit
      FROM platform.alembic_version
    """)
    async with support.migrator.connect() as connection:
        before = (await connection.execute(history)).mappings().one()
    assert before["version_num"] == "0056"
    if with_grant:
        saved = before["grants"][0]
        assert len(before["grants"]) == 1 and saved["id"] == grant["id"]
        assert datetime.fromisoformat(saved["expires_at"]) == datetime.fromisoformat(
            grant["expires_at"]
        )
        assert [row["reason_code"] for row in before["audit"]] == [
            "OWNER_CONFIRMED",
            "ACTIVE_GRANT",
        ]
    else:
        assert before["grants"] == []
        assert [row["reason_code"] for row in before["audit"]] == ["GRANT_REQUIRED"]

    with pytest.raises(AssertionError, match="SUPPORT_ACCESS_DURABLE_DATA"):
        await _migrate("downgrade", "0053")

    async with support.migrator.connect() as connection:
        after = (await connection.execute(history)).mappings().one()
    assert after == before
    print(
        "U5 R1 downgrade refused",
        json.dumps(
            {
                "revision": after["version_num"],
                "grants": [
                    {"id": row["id"], "expires_at": row["expires_at"]} for row in after["grants"]
                ],
                "audit": [
                    {"correlation_id": row["correlation_id"], "reason": row["reason_code"]}
                    for row in after["audit"]
                ],
            }
        ),
        flush=True,
    )


@pytest.mark.asyncio
async def test_upgrade_populated_0053_preserves_sessions_requests_and_u4(support):
    f = support.platform
    settings = Settings(auth_origins=(ORIGIN,))
    async with browser_session(settings) as owner, browser_session(settings) as ops:
        await sign_in(owner, OWNER_LOGIN, f.password)
        await sign_in(ops, OPS_LOGIN, f.password, ops=True)
        business_hash = token_verifier(owner.cookies.get(settings.auth_cookie_name))
        ops_hash = ops_verifier(ops.cookies.get("asm_ops_session_local"))
        before = await snapshot(support)
        counts = text("""
          SELECT (SELECT count(*) FROM platform.support_access_grants),
                 (SELECT count(*) FROM platform.support_access_audit)
        """)
        async with support.migrator.connect() as connection:
            assert (await connection.execute(counts)).one() == (0, 0)
        await support.runtime.engine.dispose()
        await _migrate("downgrade", "0053")
        try:
            async with support.migrator.connect() as connection:
                await assert_schema(connection, "0053", "platform_ops_health_schema_profile")
                assert (
                    await connection.execute(
                        text("""
                      SELECT (SELECT user_account_id FROM platform.auth_session(:business_hash)),
                        (platform.ops_require_session(:ops_hash)).user_account_id
                    """),
                        {"business_hash": business_hash, "ops_hash": ops_hash},
                    )
                ).one() == (f.owner, support.operator)
                old_health = (
                    await connection.execute(
                        text("SELECT platform.ops_workspace_health(:ops_hash,:id)"),
                        {"ops_hash": ops_hash, "id": f.workspace},
                    )
                ).scalar_one()
        finally:
            await _migrate("upgrade", "0056")

        await support.runtime.check()
        async with support.migrator.connect() as connection:
            await assert_current_schema(connection)
            assert (await connection.execute(counts)).one() == (0, 0)
        assert (await owner.get(f"{API}/auth/session")).json()["user_account_id"] == str(f.owner)
        assert (await owner.get(support.a.owner_url)).json() == {"items": []}
        assert (await ops.get(f"{OPS}/auth/session")).status_code == 200
        assert (await ops.get(f"{OPS}/workspaces/{f.workspace}/support-access")).json() == {
            "items": []
        }
        health = (await ops.get(f.health())).json()
        assert health["outbox"]["depth"] == old_health["outbox"]["depth"] == 2
        after_dead, before_dead = health["jobs"]["dead"], old_health["jobs"]["dead"]
        assert after_dead["count"] == before_dead["count"] == 1
        after_job, before_job = after_dead["items"][0], before_dead["items"][0]
        assert datetime.fromisoformat(after_job["occurred_at"]) == datetime.fromisoformat(
            before_job["occurred_at"]
        )
        assert after_job | {"occurred_at": before_job["occurred_at"]} == before_job
        assert await snapshot(support) == before
        print(
            "U5 empty history 0056 → 0053 → 0056: both tables empty, sessions, role, requests and U4 facts retained",
            flush=True,
        )
