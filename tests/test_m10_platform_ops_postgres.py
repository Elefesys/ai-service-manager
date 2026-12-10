"""U4 on the real PostgreSQL runtime role, with the synthetic operator login."""

import json
from datetime import datetime
from uuid import uuid4

import pytest
from asm.auth.crypto import new_token, token_verifier
from asm.foundation import Settings
from generic_pg_schema import assert_current_schema, assert_schema
from m5_configuration_fixtures import configuration_bundle
from m10_platform_ops_fixtures import (
    DEAD_REASON,
    MARKERS,
    OPS_LOGIN,
    OPS_PREFIX,
    OWNER_LOGIN,
    SUCCESSOR_LOGIN,
    WORKER_MARKER,
    Pilot,
    browser_session,
    cleanup,
    effects,
    revoke,
    seed_owner,
)
from m10_platform_ops_fixtures import pilot as pilot
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_m2_1_schema_postgres import _migrate
from test_tenancy_postgres import db as db

pytestmark = pytest.mark.integration
ORIGIN = "http://127.0.0.1:8000"


async def bootstrap(client, prefix):
    response = await client.post(
        f"{prefix}/bootstrap", headers={"Origin": ORIGIN, "X-CSRF-Bootstrap": "1"}, json={}
    )
    assert response.status_code == 200
    return response.json()


async def login(client, prefix, login_name, password):
    challenge = await bootstrap(client, prefix)
    if prefix == f"{OPS_PREFIX}/auth":
        assert challenge["authenticated"] is False
    return await client.post(
        f"{prefix}/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": challenge["csrf_token"]},
        json={"login": login_name, "password": password},
    )


def denied(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["cache-control"] == "no-store"


async def test_u4_metadata_scope_and_separate_session_authority(pilot, monkeypatch):
    from httpx import AsyncHTTPTransport

    f, (operator, _), runtime, migration, oldest, oldest_inbox = pilot
    outbound_requests = 0

    async def external_request(_transport, _request):
        nonlocal outbound_requests
        outbound_requests += 1
        raise AssertionError("Unexpected outbound HTTP from U4")

    monkeypatch.setattr(AsyncHTTPTransport, "handle_async_request", external_request)
    settings = Settings(auth_origins=(ORIGIN,))
    async with browser_session(settings) as owner, browser_session(settings) as ops:
        ready = await ops.get("/health/ready")
        assert ready.status_code == 200 and ready.json() == {
            "component": "database",
            "status": "ok",
        }
        directory = f"{OPS_PREFIX}/workspaces"
        endpoints = (directory, f.health(), f.health(f.neighbor))
        for path in endpoints:
            denied(await ops.get(path), 401, "SESSION_REQUIRED")

        owner_login = await login(owner, "/api/v1/auth", OWNER_LOGIN, f.password)
        assert owner_login.status_code == 200
        assert owner_login.json()["memberships"][0]["role"] == "OWNER"
        body = {"expected_draft_version": "0", "bundle": configuration_bundle()}
        owner_headers = {
            "Origin": ORIGIN,
            "X-CSRF-Token": owner_login.json()["csrf_token"],
            "Idempotency-Key": "u4-owner-seed",
        }
        assert (await owner.put(f.draft_path, headers=owner_headers, json=body)).status_code == 200
        original_draft = (await owner.get(f.draft_path)).json()
        assert original_draft["draft_version"] == "1"
        for path in endpoints:
            denied(await owner.get(path), 403, "ACCESS_DENIED")

        denied(
            await login(ops, f"{OPS_PREFIX}/auth", OWNER_LOGIN, f.password), 403, "ACCESS_DENIED"
        )
        ops_login = await login(ops, f"{OPS_PREFIX}/auth", OPS_LOGIN, f.password)
        assert ops_login.status_code == 200
        assert ops.cookies.get(settings.auth_cookie_name) is None
        assert "HttpOnly" in ops_login.headers["set-cookie"]
        before = await effects(migration, f)
        blocked = await ops.put(
            f.draft_path,
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": ops_login.json()["csrf_token"],
                "Idempotency-Key": "u4-operator",
            },
            json=body | {"expected_draft_version": "1"},
        )
        denied(blocked, 401, "SESSION_REQUIRED")

        # The token's purpose also holds when presented in the other cookie namespace.
        ops_token = ops.cookies.get("asm_ops_session_local")
        business_token = owner.cookies.get(settings.auth_cookie_name)
        async with browser_session(settings) as separate:
            separate.cookies.set(settings.auth_cookie_name, ops_token)
            denied(await separate.get("/api/v1/auth/session"), 401, "SESSION_REQUIRED")
            separate.cookies.clear()
            separate.cookies.set("asm_ops_session_local", business_token)
            denied(await separate.get(f.health()), 401, "SESSION_REQUIRED")

        rows = (await ops.get(directory, params={"q": "PILOT"})).json()
        assert {row["label"]: row for row in rows["items"]} == {
            "pilot-a": {
                "id": str(f.workspace),
                "label": "pilot-a",
                "status": "ACTIVE",
                "has_dead_jobs": True,
            },
            "pilot-b": {
                "id": str(f.neighbor),
                "label": "pilot-b",
                "status": "ACTIVE",
                "has_dead_jobs": False,
            },
        }
        assert rows["next_after"] is None
        assert (await ops.get(directory, params={"q": "pilot-b"})).json()["items"][0]["id"] == str(
            f.neighbor
        )
        details = await ops.get(f.health())
        assert details.status_code == 200 and details.headers["cache-control"] == "no-store"
        a = details.json()
        assert a["workspace"]["id"] == str(f.workspace)
        assert a["service_mode"] == "GRACE"
        assert a["outbox"]["depth"] == 2 and a["inbox"]["depth"] == 1
        for queue, moment in ((a["outbox"], oldest), (a["inbox"], oldest_inbox)):
            assert datetime.fromisoformat(queue["oldest_pending_at"]) == moment
            assert queue["oldest_age_seconds"] == int(
                (datetime.fromisoformat(a["as_of"]) - moment).total_seconds()
            )
        assert 1200 <= a["outbox"]["oldest_age_seconds"] < 1250
        telegram = {row["connection_id"]: row for row in a["telegram"]}
        assert telegram[str(f.unknown_connection)]["state"] == "UNOBSERVED"
        assert telegram[str(f.unknown_connection)]["observed_at"] is None
        assert telegram[str(f.stale_connection)]["state"] == "STALE"
        assert telegram[str(f.stale_connection)]["observed_at"] is not None
        assert telegram[str(f.unavailable_connection)]["state"] == "UNAVAILABLE"
        assert telegram[str(f.unavailable_connection)]["reason_code"] == DEAD_REASON
        dead, leases = a["jobs"]["dead"], a["jobs"]["expired_leases"]
        assert dead["count"] == leases["count"] == 1
        assert (dead["items"][0]["id"], dead["items"][0]["reason_code"]) == (
            str(f.dead_job),
            DEAD_REASON,
        )
        assert (leases["items"][0]["id"], leases["items"][0]["reason_code"]) == (
            str(f.expired_job),
            "LEASE_EXPIRED",
        )
        b = (await ops.get(f.health(f.neighbor))).json()
        assert b["workspace"]["id"] == str(f.neighbor)
        assert b["service_mode"] is None and b["telegram"] == []
        for queue in (b["inbox"], b["outbox"]):
            assert (queue["depth"], queue["oldest_pending_at"], queue["oldest_age_seconds"]) == (
                0,
                None,
                None,
            )
        assert b["jobs"]["dead"] == b["jobs"]["expired_leases"] == {"count": 0, "items": []}
        assert not any(
            marker in details.text
            for marker in (
                *MARKERS.values(),
                WORKER_MARKER,
                "9988774455",
                "9988773322",
                "u4-telegram-",
                "u4-private-chat",
            )
        )
        denied(await ops.get(f.health(uuid4())), 404, "NOT_FOUND")
        async with migration.begin() as connection:
            await connection.execute(text("LOCK TABLE app.outbox_events IN ACCESS EXCLUSIVE MODE"))
            denied(await ops.get(f.health()), 503, "UNAVAILABLE")
        assert (await ops.get(f.health())).json()["outbox"]["depth"] == 2
        assert (await owner.get(f.draft_path)).json() == original_draft
        assert before == await effects(migration, f)

        async with runtime.engine.begin() as connection:
            with pytest.raises(DBAPIError) as rejected:
                await connection.execute(
                    text("SELECT platform.ops_workspace_health(:hash,:ws)"),
                    {"hash": token_verifier(business_token), "ws": f.workspace},
                )
            assert rejected.value.orig.diag.message_primary == "ACCESS_DENIED"

        # Grant an existing OWNER and leave the original business session in use.
        async with migration.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO platform.platform_role_assignments(user_account_id,role) VALUES (:id,'PLATFORM_OPERATOR')"
                ),
                {"id": f.owner},
            )
        denied(await owner.get(directory), 403, "ACCESS_DENIED")
        owner_ops = await login(owner, f"{OPS_PREFIX}/auth", OWNER_LOGIN, f.password)
        assert owner_ops.status_code == 200
        assert (await owner.get(directory)).status_code == 200
        assert (await owner.get("/api/v1/auth/session")).json()[
            "memberships"
        ] == owner_login.json()["memberships"]
        async with browser_session(settings) as dual_ops_only:
            dual_ops_only.cookies.set(
                "asm_ops_session_local", owner.cookies.get("asm_ops_session_local")
            )
            denied(
                await dual_ops_only.put(
                    f.draft_path,
                    headers={
                        "Origin": ORIGIN,
                        "X-CSRF-Token": owner_ops.json()["csrf_token"],
                        "Idempotency-Key": "u4-dual-account-ops-purpose",
                    },
                    json=body | {"expected_draft_version": "1"},
                ),
                401,
                "SESSION_REQUIRED",
            )
        assert (await owner.get(f.draft_path)).json() == original_draft
        assert (
            await owner.post(
                f"{OPS_PREFIX}/auth/logout",
                headers={"Origin": ORIGIN, "X-CSRF-Token": owner_ops.json()["csrf_token"]},
                json={},
            )
        ).status_code == 204
        denied(await owner.get(directory), 403, "ACCESS_DENIED")

        await revoke(migration, operator)
        for path in (*endpoints, f"{OPS_PREFIX}/auth/session"):
            denied(await ops.get(path), 403, "ACCESS_DENIED")
        previous_challenge = await bootstrap(ops, f"{OPS_PREFIX}/auth")
        assert previous_challenge == ops_login.json() | {"authenticated": True}
        assert (
            await ops.post(
                f"{OPS_PREFIX}/auth/logout",
                headers={"Origin": ORIGIN, "X-CSRF-Token": previous_challenge["csrf_token"]},
                json={},
            )
        ).status_code == 204
        successor_login = await login(
            ops, f"{OPS_PREFIX}/auth", SUCCESSOR_LOGIN, f.successor_password
        )
        assert successor_login.status_code == 200
        assert (await ops.get(directory, params={"q": "PILOT"})).json() == rows
        async with browser_session(settings) as previous:
            previous.cookies.set("asm_ops_session_local", ops_token)
            for path in endpoints:
                denied(await previous.get(path), 401, "SESSION_REQUIRED")
        after = await effects(migration, f)
        assert before == after and outbound_requests == 0
        print(
            "U4",
            json.dumps(
                {
                    "ready": ready.json(),
                    "a": a,
                    "b": b,
                    "anonymous": 401,
                    "owner": 403,
                    "revoked": 403,
                    "ended": 401,
                    "successor_login": 200,
                    "unavailable_source": 503,
                    "outbound_http_requests": outbound_requests,
                    "draft": original_draft["draft_version"],
                    "before": before,
                    "after": after,
                },
                ensure_ascii=False,
            ),
        )


async def test_upgrade_populated_0052_keeps_existing_business_session_and_queue_facts(db):
    runtime, migration = db
    f = Pilot()
    token = new_token()
    await runtime.engine.dispose()
    await _migrate("downgrade", "0052")
    try:
        async with migration.begin() as connection:
            await assert_schema(connection, "0052", "owner_ai_usage_schema_profile")
            await seed_owner(connection, f, "0052")
            from m10_platform_ops_fixtures import seed_queues

            await seed_queues(connection, f)
            await connection.execute(
                text("""
              INSERT INTO platform.auth_sessions(token_hash,user_account_id,credential_version,account_version,expires_at)
              VALUES (:hash,:id,1,1,clock_timestamp()+interval '1 hour')
            """),
                {"hash": token_verifier(token), "id": f.owner},
            )
        before = await effects(migration, f)
    finally:
        await _migrate("upgrade", "0054")

    try:
        await runtime.check()
        async with migration.connect() as connection:
            await assert_current_schema(connection)
            assert (
                await connection.execute(
                    text("SELECT purpose FROM platform.auth_sessions WHERE token_hash=:hash"),
                    {"hash": token_verifier(token)},
                )
            ).scalar_one() == "BUSINESS"
        settings = Settings(auth_origins=(ORIGIN,))
        async with browser_session(settings) as client:
            client.cookies.set(settings.auth_cookie_name, token)
            session = await client.get("/api/v1/auth/session")
            assert session.status_code == 200 and session.json()["user_account_id"] == str(f.owner)
            denied(await client.get(f.health()), 403, "ACCESS_DENIED")
        assert before == await effects(migration, f)
        print("U4 populated 0052 → 0054: session, Workspace memberships and queue facts preserved")
    finally:
        await cleanup(migration, f)
