"""Synthetic U3 setup and saved facts for the real owner console."""

import asyncio
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from m5_intake_fixtures import intake_bundle
from m5_knowledge_search_fixtures import owner_unit, publication
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from test_auth_postgres import LOGIN
from test_m2_3_db_postgres import BOT, OWNER, observed
from test_m3_1_native_context_postgres import scalar
from test_m5_portfolio_runtime_postgres import publish_portfolio
from test_tenancy_postgres import BA, BA2, BB, UA, A, B


def consultation(minutes):
    bundle = intake_bundle()
    service = bundle["services"][0]
    service["name"] = "Консультация"
    service["duration"]["minutes"] = minutes
    return bundle


async def prepare_settings(h):
    _, _, embeddings = await publication(
        h, ["Подтверждённая памятка о консультации."], bundle=consultation(45)
    )
    portfolio = await publish_portfolio(h, embeddings)
    async with owner_unit(h) as u:
        await u.configuration_command(
            BA2,
            "EDIT",
            str(uuid4()),
            {
                "expected_draft_version": "0",
                "bundle": consultation(90),
            },
        )
        await u.configuration_command(
            BA2,
            "PUBLISH",
            str(uuid4()),
            {
                "expected_draft_version": "1",
                "expected_activation_version": "0",
            },
        )
    async with h.migrator.begin() as c:
        await c.execute(text("UPDATE app.businesses SET name='Студия А' WHERE id=:id"), {"id": BA})
        await c.execute(text("UPDATE app.businesses SET name='Студия Б' WHERE id=:id"), {"id": BA2})
        external = "u3-unverified-test"
        other = (
            await c.execute(
                text("""
            SELECT platform.initialize_telegram_connection(:ws,:business,:bot,:external,:owner,CAST(:obs AS jsonb))
        """),
                {
                    "ws": A,
                    "business": BA2,
                    "bot": BOT,
                    "external": external,
                    "owner": OWNER,
                    "obs": json.dumps(observed(external_connection_id=external)),
                },
            )
        ).scalar_one()
        await c.execute(
            text("""
            UPDATE platform.telegram_connection_state
            SET observed_at=NULL, observed_generation=NULL, observation_xid=NULL, is_enabled=NULL, can_reply=NULL
            WHERE connection_id=CAST(:id AS uuid)
        """),
            {"id": other["connection_id"]},
        )
        last_check = (datetime.now(UTC) - timedelta(days=4)).replace(microsecond=0)
        await c.execute(
            text("""
            UPDATE platform.telegram_connection_state SET can_reply=false, observed_at=:last_check
            WHERE connection_id=:id
        """),
            {"id": h.telegram_connection, "last_check": last_check},
        )
    return {
        "workspace": str(A),
        "actor": str(UA),
        "a": str(BA),
        "b": str(BA2),
        "foreignWorkspace": str(B),
        "foreignBusiness": str(BB),
        "login": LOGIN,
        "lastCheck": last_check.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "telegramConnection": str(h.telegram_connection),
        "knowledgeBuild": portfolio["active_knowledge_build_id"],
        "portfolioBuild": portfolio["active_portfolio_build_id"],
    }


async def published_settings(h, business):
    async with owner_unit(h) as u:
        row = await u.configuration_active_read(business)
    return {
        "release": row["release_id"],
        "version": row["activation_version"],
        "publishedAt": row["published_at"],
        "minutes": row["bundle"]["services"][0]["duration"]["minutes"],
    }


async def effects(h):
    return await scalar(
        h,
        """
        SELECT jsonb_build_object(
            'releases', (SELECT count(*) FROM platform.business_configuration_releases),
            'edits', (SELECT count(*) FROM platform.business_configuration_receipts WHERE operation='EDIT'),
            'portfolioPublishes', (SELECT count(*) FROM platform.portfolio_release_builds),
            'dialogueCalls', (SELECT count(*) FROM platform.ai_provider_calls),
            'visionCalls', (SELECT count(*) FROM platform.vision_analyses),
            'embeddingCalls', (SELECT count(*) FROM platform.knowledge_embedding_calls),
            'outbox', (SELECT count(*) FROM app.outbox_events),
            'sent', (SELECT count(*) FROM app.outbox_events WHERE status='SENT'),
            'checkout', (SELECT count(*) FROM app.payment_checkout_attempts),
            'movements', (SELECT count(*) FROM app.payment_movements)
        )
    """,
    ) | {"controlledCalls": h.adapter.calls, "controlledSends": h.adapter.effects}


async def browser_evidence(operation, fixture_path):
    """Read the assessment consumer or change only the prepared synthetic fixture."""
    fixture = json.loads(Path(fixture_path).read_text(encoding="utf-8"))
    url = os.environ["ASM_MIGRATION_DATABASE_URL"]
    assert os.environ["ASM_ENVIRONMENT"] == "TEST" and make_url(url).database == "asm_test"
    engine = create_async_engine(url, hide_parameters=True)
    try:
        async with engine.begin() as c:
            if operation == "consumer":
                result = []
                for business in (fixture["a"], fixture["b"]):
                    row = (
                        await c.execute(
                            text("""
                        SELECT platform.service_assessment_material(jsonb_populate_record(
                          NULL::app.service_requests, jsonb_build_object(
                            'workspace_id', CAST(:ws AS uuid), 'business_id', CAST(:business AS uuid),
                            'service_id', 'consultation', 'template_revision', 'tattoo_intake_v1',
                            'revision', 1, 'facts', '[]'::jsonb)))
                    """),
                            {"ws": fixture["workspace"], "business": business},
                        )
                    ).scalar_one()
                    result.append(
                        {
                            "release": row["release_id"],
                            "minutes": row["service"]["duration"]["minutes"],
                        }
                    )
                print(json.dumps(result), flush=True)
                return
            if operation == "observe":
                result = await c.execute(
                    text("""
                        UPDATE platform.telegram_connection_state SET observed_at=clock_timestamp()
                        WHERE workspace_id=CAST(:workspace AS uuid) AND connection_id=CAST(:connection AS uuid)
                        AND can_reply=false AND owner_user_id=:owner AND bot_identity=:bot
                        RETURNING to_char(observed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"')
                    """),
                    {
                        "workspace": fixture["workspace"],
                        "connection": fixture["telegramConnection"],
                        "owner": OWNER,
                        "bot": BOT,
                    },
                )
                print(result.scalar_one(), flush=True)
                return
            assert operation == "revoke"
            updated = await c.execute(
                text("""
                UPDATE platform.workspace_memberships SET status='REVOKED'
                WHERE workspace_id=CAST(:workspace AS uuid) AND user_account_id=CAST(:actor AS uuid)
                AND role='OWNER' AND user_account_id IN (
                    SELECT user_account_id FROM platform.auth_credentials WHERE login=:login
                )
            """),
                {"workspace": fixture["workspace"], "actor": fixture["actor"], "login": LOGIN},
            )
            assert updated.rowcount == 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    assert len(sys.argv) == 3
    asyncio.run(browser_evidence(*sys.argv[1:]))
