"""0055 upgrade over an active synthetic U5 grant and live session pair."""

import pytest
from asm.foundation import Settings
from generic_pg_schema import assert_current_schema, assert_schema
from m10_platform_ops_fixtures import OPS_LOGIN, OWNER_LOGIN, browser_session
from m10_support_access_fixtures import API
from m10_support_access_fixtures import support as support
from sqlalchemy import text
from test_m2_1_schema_postgres import _migrate
from test_m10_platform_ops_postgres import ORIGIN
from test_m10_support_access_postgres import command, issue, sign_in
from test_tenancy_postgres import db as db

pytestmark = pytest.mark.integration

PRESERVED = (
    "platform.workspaces",
    "platform.workspace_memberships",
    "platform.platform_role_assignments",
    "platform.auth_sessions",
    "platform.support_access_grants",
    "platform.support_access_audit",
    "app.service_requests",
    "app.outbox_events",
    "platform.messaging_jobs",
)


async def preserved_fingerprints(connection):
    fingerprints = {}
    for table in PRESERVED:
        fingerprints[table] = (
            await connection.execute(
                text(f"""
                  SELECT count(*), encode(sha256(convert_to(coalesce(
                    string_agg(saved, E'\n' ORDER BY saved),''), 'UTF8')), 'hex')
                  FROM (
                    SELECT (data - array_remove(ARRAY[
                      CASE WHEN data->'accepted_quote_claim_hash' = 'null'::jsonb
                        THEN 'accepted_quote_claim_hash' END,
                      CASE WHEN data->'client_withdrawal_claim_hash' = 'null'::jsonb
                        THEN 'client_withdrawal_claim_hash' END
                    ], NULL))::text AS saved
                    FROM (SELECT to_jsonb(t) - 'dispatch_started_at' AS data FROM {table} t) projection
                  ) rows
                """)
            )
        ).one()
    return fingerprints


async def test_0055_preserves_live_u5_grant_and_prior_state(support):
    subject, pilot = support.a, support.platform
    settings = Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)
    async with browser_session(settings) as owner, browser_session(settings) as ops:
        owner_headers = await sign_in(owner, OWNER_LOGIN, pilot.password)
        await sign_in(ops, OPS_LOGIN, pilot.password, ops=True)
        grant = await issue(
            owner, subject, owner_headers, "recovery-upgrade-grant", command(support.operator)
        )
        allowed = await ops.get(subject.ops_url(grant["id"]))
        known_subject = {"request_id": str(subject.request), "state": "DRAFT", "revision": "2"}
        assert allowed.status_code == 200
        assert allowed.json() == known_subject

        async with support.migrator.connect() as connection:
            await assert_current_schema(connection)
            before = await preserved_fingerprints(connection)
            assert before["platform.support_access_grants"][0] == 1
            assert before["platform.support_access_audit"][0] == 2

        await support.runtime.engine.dispose()
        await _migrate("downgrade", "0054")
        try:
            async with support.migrator.connect() as connection:
                await assert_schema(connection, "0054", "support_access_schema_profile")
                populated_0054 = await preserved_fingerprints(connection)
                assert populated_0054 == before
        finally:
            await _migrate("upgrade", "0055")
            try:
                async with support.migrator.connect() as connection:
                    await assert_schema(connection, "0055", "ops_recovery_schema_profile")
            finally:
                await _migrate("upgrade", "0061")
        await support.runtime.engine.dispose()
        await support.runtime.check()

        async with support.migrator.connect() as connection:
            await assert_current_schema(connection)
            assert await preserved_fingerprints(connection) == populated_0054
            assert (
                await connection.execute(
                    text("""
                      SELECT (SELECT count(*) FROM platform.ops_recovery_permissions),
                             (SELECT count(*) FROM platform.ops_recovery_receipts),
                             (SELECT count(*) FROM platform.ops_recovery_audit)
                    """)
                )
            ).one() == (0, 0, 0)

        assert (await owner.get(f"{API}/auth/session")).json()["user_account_id"] == str(
            pilot.owner
        )
        visible = await owner.get(subject.owner_url)
        assert visible.status_code == 200 and visible.json() == {"items": [grant]}
        allowed_again = await ops.get(subject.ops_url(grant["id"]))
        assert allowed_again.status_code == 200 and allowed_again.json() == known_subject
        print(
            "0054 → 0055: U5 preserved 1 grant, its expiry, 2 audit rows, both sessions, "
            "role and domain fingerprints; same Request revision 2 reads successfully",
            flush=True,
        )
