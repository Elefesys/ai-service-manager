"""Real PostgreSQL 18 tests. No SQLite, connection doubles or production data."""

import asyncio
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from asm.foundation import RuntimeDatabase, Settings
from asm.tenancy import (
    AuthenticatedAccount,
    Permission,
    TenancyError,
    current_workspace_context,
)
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.integration
TABLES = ("businesses", "business_members", "locations")
A, B, UA, UB, PROVIDER = (UUID(int=n) for n in range(1001, 1006))
BA, BB, BA2, MEMBER_A, MEMBER_B, LA, LB = (UUID(int=n) for n in range(2001, 2008))


@pytest_asyncio.fixture
async def db():
    settings = Settings()
    migration_url = os.environ["ASM_MIGRATION_DATABASE_URL"]
    assert settings.environment == "TEST"
    assert make_url(settings.database_url.get_secret_value()).database == "asm_test"
    assert make_url(migration_url).database == "asm_test"
    runtime = RuntimeDatabase(settings, pool_size=2)
    migrator = create_async_engine(migration_url, hide_parameters=True)
    await runtime.check()
    try:
        yield runtime, migrator
    finally:
        await runtime.close()
        await migrator.dispose()


@pytest_asyncio.fixture
async def seeded(db):
    runtime, migrator = db
    async with migrator.begin() as connection:
        await connection.execute(
            text("INSERT INTO platform.user_accounts (id) VALUES (:id)"),
            [{"id": value} for value in (UA, UB, PROVIDER)],
        )
        await connection.execute(
            text("INSERT INTO platform.workspaces (id) VALUES (:id)"),
            [{"id": value} for value in (A, B)],
        )
        await connection.execute(
            text(
                "INSERT INTO platform.workspace_memberships "
                "(workspace_id, user_account_id, role) VALUES (:ws, :user, :role)"
            ),
            [
                {"ws": A, "user": UA, "role": "OWNER"},
                {"ws": B, "user": UB, "role": "ADMIN"},
                {"ws": A, "user": PROVIDER, "role": "PROVIDER"},
            ],
        )
        await connection.execute(
            text("INSERT INTO app.businesses (workspace_id, id, name) VALUES (:ws, :id, :name)"),
            [
                {"ws": A, "id": BA, "name": "A"},
                {"ws": A, "id": BA2, "name": "A2"},
                {"ws": B, "id": BB, "name": "B"},
            ],
        )
        await connection.execute(
            text(
                "INSERT INTO app.business_members "
                "(workspace_id, id, business_id, user_account_id, name, role) "
                "VALUES (:ws, :id, :business, :user, :name, 'PROVIDER')"
            ),
            [
                {"ws": A, "id": MEMBER_A, "business": BA, "user": None, "name": "A"},
                {"ws": B, "id": MEMBER_B, "business": BB, "user": UB, "name": "B"},
            ],
        )
        await connection.execute(
            text(
                "INSERT INTO app.locations (workspace_id, id, business_id, name) "
                "VALUES (:ws, :id, :business, :name)"
            ),
            [
                {"ws": A, "id": LA, "business": BA, "name": "A"},
                {"ws": B, "id": LB, "business": BB, "name": "B"},
            ],
        )
    try:
        yield runtime, migrator
    finally:
        async with migrator.begin() as connection:
            for table in ("locations", "business_members", "businesses"):
                await connection.execute(
                    text(f"DELETE FROM app.{table} WHERE workspace_id IN (:a, :b)"),
                    {"a": A, "b": B},
                )
            await connection.execute(
                text("DELETE FROM platform.workspace_memberships WHERE workspace_id IN (:a, :b)"),
                {"a": A, "b": B},
            )
            await connection.execute(
                text("DELETE FROM platform.workspaces WHERE id IN (:a, :b)"), {"a": A, "b": B}
            )
            await connection.execute(
                text("DELETE FROM platform.user_accounts WHERE id IN (:a, :b, :p)"),
                {"a": UA, "b": UB, "p": PROVIDER},
            )


async def raw_context(connection, workspace=A, actor=UA):
    # Explicitly test DML at the actual runtime SQL boundary, independently of UoW queries.
    assert (await connection.execute(text("SELECT current_user"))).scalar_one() == "asm_runtime"
    await connection.execute(
        text("""
            SELECT set_config('asm.workspace_id', :workspace, true),
                   set_config('asm.actor_id', :actor, true),
                   set_config('asm.actor_kind', 'user_account', true),
                   set_config('asm.correlation_id', :correlation, true),
                   set_config('asm.context_xid', pg_current_xact_id()::text, true)
        """),
        {"workspace": str(workspace), "actor": str(actor), "correlation": str(uuid4())},
    )


def insert_statement(table):
    if table == "businesses":
        return "INSERT INTO app.businesses (workspace_id, id, name) VALUES (:ws, :id, 'new')"
    extra = ", role" if table == "business_members" else ""
    value = ", 'PROVIDER'" if table == "business_members" else ""
    return (
        f"INSERT INTO app.{table} (workspace_id, id, business_id, name{extra}) "
        f"VALUES (:ws, :id, :business, 'new'{value})"
    )


@pytest.mark.parametrize("table", TABLES)
async def test_raw_crud_positive_and_cross_workspace_denial(seeded, table):
    runtime, _ = seeded
    # Both directions, including unfiltered statements: RLS, not WHERE alone.
    for ws, actor, business in ((A, UA, BA), (B, UB, BB)):
        other = B if ws == A else A
        async with runtime.engine.begin() as connection:
            await raw_context(connection, ws, actor)
            rows = (
                (await connection.execute(text(f"SELECT workspace_id FROM app.{table}")))
                .scalars()
                .all()
            )
            assert rows and set(rows) == {ws}
            for verb in (f"UPDATE app.{table} SET name = 'forged'", f"DELETE FROM app.{table}"):
                result = await connection.execute(
                    text(verb + " WHERE workspace_id = :other"), {"other": other}
                )
                assert result.rowcount == 0
            identifier = uuid4()
            await connection.execute(
                text(insert_statement(table)), {"ws": ws, "id": identifier, "business": business}
            )
            result = await connection.execute(
                text(f"UPDATE app.{table} SET name = 'updated' WHERE id = :id RETURNING name"),
                {"id": identifier},
            )
            assert result.scalar_one() == "updated"
            result = await connection.execute(
                text(f"DELETE FROM app.{table} WHERE id = :id"), {"id": identifier}
            )
            assert result.rowcount == 1
        for sql, params in (
            (insert_statement(table), {"ws": other, "id": uuid4(), "business": business}),
            (f"UPDATE app.{table} SET workspace_id = :ws", {"ws": other}),
        ):
            with pytest.raises(DBAPIError) as caught:
                async with runtime.engine.begin() as connection:
                    await raw_context(connection, ws, actor)
                    await connection.execute(text(sql), params)
            assert caught.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize(
    "bad", [None, "workspace", "actor", "kind", "correlation", "xid", "outsider"]
)
async def test_missing_and_malformed_context_fail_closed(seeded, table, bad):
    runtime, _ = seeded
    async with runtime.engine.begin() as connection:
        if bad is not None:
            await raw_context(connection)
            key, value = {
                "workspace": ("asm.workspace_id", "invalid-uuid"),
                "actor": ("asm.actor_id", "invalid-uuid"),
                "kind": ("asm.actor_kind", "ai"),
                "correlation": ("asm.correlation_id", "invalid-uuid"),
                "xid": ("asm.context_xid", "0"),
                "outsider": ("asm.actor_id", str(UB)),
            }[bad]
            await connection.execute(
                text("SELECT set_config(:key, :value, true)"), {"key": key, "value": value}
            )
        assert (await connection.execute(text(f"SELECT * FROM app.{table}"))).all() == []
        assert (await connection.execute(text(f"UPDATE app.{table} SET name='bad'"))).rowcount == 0
        assert (await connection.execute(text(f"DELETE FROM app.{table}"))).rowcount == 0
        with pytest.raises(DBAPIError) as caught:
            async with connection.begin_nested():
                await connection.execute(
                    text(insert_statement(table)), {"ws": A, "id": uuid4(), "business": BA}
                )
        assert caught.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("table", ["business_members", "locations"])
async def test_composite_business_fk_blocks_cross_tenant_and_workspace_business_confusion(
    seeded, table
):
    runtime, _ = seeded
    for forged_business in (BB, A, uuid4()):
        with pytest.raises(DBAPIError) as caught:
            async with runtime.engine.begin() as connection:
                await raw_context(connection)
                await connection.execute(
                    text(insert_statement(table)),
                    {"ws": A, "id": uuid4(), "business": forged_business},
                )
        assert caught.value.orig.sqlstate == "23503"
    with pytest.raises(DBAPIError) as caught:
        async with runtime.engine.begin() as connection:
            await raw_context(connection)
            await connection.execute(
                text(f"UPDATE app.{table} SET business_id = :foreign"), {"foreign": BB}
            )
    assert caught.value.orig.sqlstate == "23503"


async def test_optional_account_requires_same_workspace_membership_and_unique_link(seeded):
    runtime, _ = seeded
    async with runtime.engine.begin() as connection:
        await raw_context(connection)
        assert (
            await connection.execute(text("SELECT user_account_id FROM app.business_members"))
        ).scalar_one() is None
        for account in (UB, uuid4()):
            with pytest.raises(DBAPIError) as caught:
                async with connection.begin_nested():
                    await connection.execute(
                        text("UPDATE app.business_members SET user_account_id = :account"),
                        {"account": account},
                    )
            assert caught.value.orig.sqlstate == "23503"
        await connection.execute(
            text("UPDATE app.business_members SET user_account_id = :account"), {"account": UA}
        )
        with pytest.raises(DBAPIError) as caught:
            async with connection.begin_nested():
                await connection.execute(
                    text(
                        "INSERT INTO app.business_members (workspace_id,business_id,user_account_id,name,role) "
                        "VALUES (:ws,:business,:account,'duplicate','OWNER')"
                    ),
                    {"ws": A, "business": BA, "account": UA},
                )
        assert caught.value.orig.sqlstate == "23505"


async def test_forged_ids_and_same_workspace_wrong_business_are_not_found(seeded):
    runtime, _ = seeded
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["workspace_id"] == A
        assert (await unit.get_business_member(BA, MEMBER_A))["user_account_id"] is None
        assert (await unit.get_location(BA, LA))["business_id"] == BA
        for call in (
            unit.get_business(BB),
            unit.get_business(A),
            unit.get_business(uuid4()),
            unit.get_location(BA, LB),
            unit.get_location(BA2, LA),
            unit.get_business_member(BA2, MEMBER_A),
            unit.get_business_member(BA, MEMBER_B),
            unit.rename_business(BB, "forged", 1),
        ):
            with pytest.raises(TenancyError, match="NOT_FOUND"):
                await call


async def test_membership_factory_rejects_forged_inactive_or_privileged_actor(seeded):
    runtime, migrator = seeded
    for actor, workspace in ((UA, B), (UB, A), (uuid4(), A), (UA, uuid4())):
        with pytest.raises(TenancyError, match="ACCESS_DENIED"):
            async with runtime.tenancy.transaction(AuthenticatedAccount(actor), workspace, uuid4()):
                pytest.fail("untrusted selector was accepted")
    with pytest.raises(TenancyError, match="CONTEXT_INVALID"):
        async with runtime.tenancy.transaction(
            {"kind": "ai", "permissions": ["OWNER"]}, A, uuid4()
        ):
            pytest.fail("AI cannot construct an Owner context")
    for table, column, value, status in (
        ("user_accounts", "id", UA, "DISABLED"),
        ("workspaces", "id", A, "ARCHIVED"),
        ("workspace_memberships", "user_account_id", UA, "REVOKED"),
    ):
        async with migrator.begin() as connection:
            await connection.execute(
                text(f"UPDATE platform.{table} SET status=:status WHERE {column}=:id"),
                {"status": status, "id": value},
            )
        with pytest.raises(TenancyError, match="ACCESS_DENIED"):
            async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()):
                pytest.fail("inactive identity was accepted")
        async with runtime.engine.begin() as connection:
            await raw_context(connection)
            assert (await connection.execute(text("SELECT * FROM app.businesses"))).all() == []
        async with migrator.begin() as connection:
            await connection.execute(
                text(f"UPDATE platform.{table} SET status='ACTIVE' WHERE {column}=:id"),
                {"id": value},
            )


async def test_permission_boundary_and_cas_are_not_replaced_by_rls(seeded):
    runtime, _ = seeded
    async with runtime.tenancy.transaction(AuthenticatedAccount(PROVIDER), A, uuid4()) as unit:
        assert unit.context.permissions == {Permission.READ}
        assert (await unit.get_business(BA))["name"] == "A"
        with pytest.raises(TenancyError, match="ACCESS_DENIED"):
            await unit.rename_business(BA, "forbidden", 1)
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        row = await unit.rename_business(BA, "renamed", 1)
        assert row["version"] == 2
        with pytest.raises(TenancyError, match="STALE_STATE"):
            await unit.rename_business(BA, "stale", 1)
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["name"] == "renamed"


async def test_commit_rollback_same_physical_connection_and_stale_session_fence(seeded):
    _, _ = seeded
    runtime = RuntimeDatabase(Settings(), pool_size=1)
    try:
        async with runtime.engine.begin() as connection:
            pid = (await connection.execute(text("SELECT pg_backend_pid()"))).scalar_one()
        for rollback in (False, True):
            try:
                async with runtime.tenancy.transaction(
                    AuthenticatedAccount(UA), A, uuid4()
                ) as unit:
                    assert current_workspace_context() == unit.context
                    await unit.rename_business(
                        BA, "rolled" if rollback else "committed", 2 if rollback else 1
                    )
                    if rollback:
                        raise RuntimeError("rollback")
            except RuntimeError as error:
                assert rollback and str(error) == "rollback"
            with pytest.raises(TenancyError, match="CONTEXT_REQUIRED"):
                current_workspace_context()
            with pytest.raises(TenancyError, match="TRANSACTION_STATE"):
                await unit.get_business(BA)
            async with runtime.engine.begin() as connection:
                assert (
                    await connection.execute(text("SELECT pg_backend_pid()"))
                ).scalar_one() == pid
                for name in (
                    "workspace_id",
                    "actor_id",
                    "actor_kind",
                    "correlation_id",
                    "context_xid",
                ):
                    assert (
                        await connection.execute(
                            text("SELECT NULLIF(current_setting(:key,true),'')"),
                            {"key": "asm." + name},
                        )
                    ).scalar_one() is None
                assert (await connection.execute(text("SELECT * FROM app.businesses"))).all() == []
        async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
            assert (await unit.get_business(BA))["name"] == "committed"
        async with runtime.tenancy.transaction(AuthenticatedAccount(UB), B, uuid4()) as unit:
            assert [row["id"] for row in await unit.list_businesses()] == [BB]
        # Deliberately pollute a session as an adversarial test, never as application setup.
        async with runtime.engine.begin() as connection:
            await raw_context(connection)
            for key in ("workspace_id", "actor_id", "actor_kind", "correlation_id", "context_xid"):
                name = "asm." + key
                await connection.execute(
                    text("SELECT set_config(:key,current_setting(:key),false)"), {"key": name}
                )
        async with runtime.engine.begin() as connection:
            assert (await connection.execute(text("SELECT pg_backend_pid()"))).scalar_one() == pid
            await connection.execute(text("SELECT pg_current_xact_id()"))
            assert (await connection.execute(text("SELECT * FROM app.businesses"))).all() == []
    finally:
        await runtime.close()


async def test_concurrent_async_contexts_and_reuse_are_task_safe(seeded):
    runtime, _ = seeded
    barrier = asyncio.Barrier(2)

    async def operation(ws, actor, expected):
        async with runtime.tenancy.transaction(AuthenticatedAccount(actor), ws, uuid4()) as unit:
            await asyncio.wait_for(barrier.wait(), 3)
            assert current_workspace_context().workspace_id == ws
            assert {row["id"] for row in await unit.list_businesses()} == expected
            with pytest.raises(TenancyError, match="TRANSACTION_STATE"):
                await asyncio.create_task(unit.get_business(next(iter(expected))))
            with pytest.raises(TenancyError, match="TRANSACTION_STATE"):
                async with runtime.tenancy.transaction(AuthenticatedAccount(actor), ws, uuid4()):
                    pytest.fail("nested context")
        with pytest.raises(TenancyError, match="CONTEXT_REQUIRED"):
            current_workspace_context()

    await asyncio.gather(operation(A, UA, {BA, BA2}), operation(B, UB, {BB}))


async def test_cancellation_rolls_back_and_releases_pooled_connection(seeded):
    runtime, _ = seeded
    started = asyncio.Event()

    async def operation():
        async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
            await unit.rename_business(BA, "cancelled", 1)
            started.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(operation())
    await asyncio.wait_for(started.wait(), 3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["name"] == "A"


async def test_runtime_roles_policies_functions_and_platform_surface(db):
    runtime, migrator = db
    async with migrator.connect() as connection:
        revision = (
            await connection.execute(text("SELECT version_num FROM platform.alembic_version"))
        ).scalar_one()
    async with runtime.engine.begin() as connection:
        role = (
            (await connection.execute(text("SELECT * FROM pg_roles WHERE rolname=current_user")))
            .mappings()
            .one()
        )
        assert role["rolname"] == "asm_runtime"
        assert not any(
            role[key]
            for key in (
                "rolsuper",
                "rolbypassrls",
                "rolcreatedb",
                "rolcreaterole",
                "rolreplication",
                "rolinherit",
            )
        )
        assert (
            await connection.execute(
                text(
                    "SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)"
                )
            )
        ).scalar_one() == 0
        tables = (
            (
                await connection.execute(
                    text(
                        "SELECT tablename, tableowner, rowsecurity FROM pg_tables WHERE schemaname='app'"
                    )
                )
            )
            .mappings()
            .all()
        )
        expected_tables = set(TABLES) | {
            "audit_events",
            "channel_connections",
            "clients",
            "client_identities",
            "conversations",
            "conversation_turns",
            "conversation_turn_messages",
            "file_objects",
            "escalations",
            "messages",
            "outbox_events",
        }
        if revision in {
            "0025",
            "0026",
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("service_requests")
        if revision in {
            "0026",
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("service_assessments")
        if revision in {
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("price_calculations")
        if revision in {
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.update(("approval_requests", "owner_decisions"))
        if revision in {
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("quotes")
        if revision in {
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.update(("quote_acceptances", "service_orders", "service_sessions"))
        if revision in {
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.update(
                (
                    "scheduling_resources",
                    "availability_rules",
                    "availability_overrides",
                    "scheduling_policy_revisions",
                    "scheduling_policy_activations",
                )
            )
        if revision in {
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.update(
                (
                    "availability_offers",
                    "availability_options",
                    "reservation_holds",
                    "resource_allocations",
                )
            )
        if revision in {
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("appointments")
        if revision in {
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("payment_obligations")
        if revision in {
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            expected_tables.add("payment_checkout_attempts")
        if revision >= "0040":
            expected_tables.add("payment_movements")
        assert {row["tablename"] for row in tables} == expected_tables
        assert all(row["tableowner"] == "asm_migrator" and row["rowsecurity"] for row in tables)
        for table in TABLES:
            assert (
                await connection.execute(
                    text(
                        "SELECT relforcerowsecurity FROM pg_class WHERE oid=CAST(:name AS regclass)"
                    ),
                    {"name": "app." + table},
                )
            ).scalar_one()
            policies = (
                (
                    await connection.execute(
                        text(
                            "SELECT roles, qual, with_check FROM pg_policies WHERE schemaname='app' AND tablename=:table"
                        ),
                        {"table": table},
                    )
                )
                .mappings()
                .all()
            )
            assert {tuple(row["roles"]) for row in policies} == {
                ("asm_runtime",),
                ("asm_migrator",),
            }
            assert all(row["qual"] and row["with_check"] for row in policies)
    denied = [
        "CREATE TABLE app.forbidden(id integer)",
        "CREATE TABLE platform.forbidden(id integer)",
        "CREATE TABLE public.forbidden(id integer)",
        "CREATE TEMP TABLE forbidden(id integer)",
        "CREATE SCHEMA forbidden",
        "CREATE ROLE forbidden",
        "ALTER ROLE asm_runtime BYPASSRLS",
        "ALTER TABLE app.businesses DISABLE ROW LEVEL SECURITY",
        "ALTER TABLE app.businesses OWNER TO asm_runtime",
        "TRUNCATE app.businesses",
        "DROP POLICY workspace_isolation ON app.businesses",
        "SET ROLE asm_migrator",
        "SET ROLE asm_admin",
        "SET SESSION AUTHORIZATION asm_admin",
        "GRANT asm_migrator TO asm_runtime",
        "CREATE OR REPLACE FUNCTION app.current_workspace_id() RETURNS uuid LANGUAGE sql AS 'SELECT NULL::uuid'",
    ]
    for table in ("user_accounts", "workspaces", "workspace_memberships"):
        denied += [
            f"SELECT * FROM platform.{table}",
            f"DELETE FROM platform.{table}",
            f"UPDATE platform.{table} SET status='ACTIVE'",
            f"INSERT INTO platform.{table} DEFAULT VALUES",
        ]
    for sql in denied:
        with pytest.raises(DBAPIError) as caught:
            async with runtime.engine.begin() as connection:
                await connection.execute(text(sql))
        assert caught.value.orig.sqlstate == "42501", sql
    async with migrator.begin() as connection:
        functions = (
            (
                await connection.execute(
                    text("""
            SELECT p.oid, p.proname, p.prosecdef, p.proconfig, r.rolname,
                   EXISTS(SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE') AS public_execute,
                   has_function_privilege('asm_runtime', p.oid, 'EXECUTE') AS runtime_execute
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            JOIN pg_roles r ON r.oid=p.proowner
            WHERE n.nspname IN ('app','platform')
        """)
                )
            )
            .mappings()
            .all()
        )
        legacy_functions = {
            "current_workspace_id",
            "resolve_workspace_membership",
            "auth_lock_session",
            "auth_password_lookup",
            "auth_bootstrap",
            "auth_session",
            "auth_memberships",
            "auth_login",
            "auth_rotate",
            "auth_logout",
        }
        m1_3_profiles = {
            "guard_plan_revision": (False, False),
            "guard_entitlement": (False, False),
            "initialize_local_billing": (True, False),
            "update_billing_contact": (True, True),
        }
        # M2.1 adds typed messaging capabilities; M1 guard profiles stay frozen.
        m2_profiles = {
            name: (True, True)
            for name in (
                "current_messaging_owner_workspace_id",
                "messaging_ingest",
                "messaging_claim",
                "messaging_admit",
                "messaging_process_inbox",
                "messaging_request_text",
                "messaging_begin_send",
                "messaging_finish_send",
                "messaging_retry",
                "messaging_recover_expired",
                "messaging_read_conversations",
                "messaging_read_messages",
                "messaging_read_delivery",
                "messaging_read_inbox",
                "files_begin_fetch",
                "files_prepare_upload",
                "files_finish_fetch",
                "files_claim_cleanup",
                "files_finish_cleanup",
                "files_read_manifest",
                "telegram_ingest",
                "messaging_prepare_text",
                "telegram_owner_observe",
                "telegram_worker_probe",
                "telegram_begin_send",
                "messaging_lock_billing",
                "messaging_read_connections",
            )
        }
        m2_profiles.update(
            {
                name: (False, False)
                for name in (
                    "messaging_valid_id",
                    "messaging_validate_event",
                    "messaging_fingerprint",
                    "messaging_immutable",
                    "messaging_job_json",
                    "files_manifest_valid",
                    "files_upload_json",
                    "files_immutable",
                    "telegram_numeric_id",
                    "telegram_validate_projection",
                    "telegram_fingerprint",
                    "telegram_validate_observation",
                    "telegram_probe_json",
                )
            }
        )
        m2_profiles.update(
            {
                name: (True, False)
                for name in (
                    "messaging_guard",
                    "messaging_reschedule",
                    "messaging_lock_owner",
                    "files_plan",
                    "telegram_save_observation",
                    "telegram_can_send",
                    "messaging_lock_billing_workspace",
                    "messaging_manual_send_allowed",
                    "initialize_telegram_connection",
                    "initialize_local_messaging_billing",
                )
            }
        )
        # Enumerate the exact M3 capabilities without broadening any M1/M2 grant.
        m3_profiles = {
            "turn_require_isolation": (False, False),
            "turn_immutable": (False, False),
            "turn_ingress": (True, False),
            "turn_member_check": (True, False),
            "turn_members_consistent": (True, False),
            "turn_enqueue": (True, False),
            "turn_seal": (True, False),
            "turn_group_message": (True, False),
            "turn_material": (True, False),
            "turn_preflight": (True, False),
            "turn_supersede": (True, False),
            "turn_snapshot": (True, False),
            "turn_execute": (True, True),
            "turn_consumer_finalize": (True, True),
            "turn_consumer_replay": (True, True),
            "conversation_control_read": (True, True),
            "conversation_control_prepare": (True, True),
            "conversation_control_execute": (True, True),
            "conversation_manual_prelock": (True, True),
            "conversation_control_fingerprint": (False, False),
            "conversation_control_locked": (True, False),
            "conversation_manual_takeover": (True, False),
            "conversation_turn_activation_matches": (True, False),
            "guard_turn_prepare": (True, True),
            "guard_turn_accept": (True, True),
            "guard_turn_replay": (True, True),
            "guard_send_begin": (True, True),
            "guard_require_current": (True, False),
            "guard_text_fingerprint": (False, False),
            "escalation_request_for_turn": (True, True),
            "escalation_request_replay": (True, True),
            "escalation_timer_execute": (True, True),
            "escalation_read": (True, True),
            "escalation_list": (True, True),
            "escalation_command": (True, True),
            "escalation_command_fingerprint": (False, False),
            "escalation_now": (False, False),
            "escalation_validity": (True, False),
            "escalation_context_changed": (True, False),
            "escalation_immutable": (True, False),
        }
        # Exact 0012 additions, including argument types: no overload/name-only
        # grant broadening. Runtime gets only the two replay wrappers.
        material_profiles = {
            "platform.telegram_replay_v1(text, jsonb)": (True, True),
            "platform.material_processing_replay(uuid, uuid)": (True, True),
            "platform.material_object(jsonb, text[])": (False, False),
            "platform.material_content_valid(jsonb)": (False, False),
            "platform.material_semantic(jsonb)": (False, False),
            "platform.material_state_valid(jsonb)": (False, False),
            "platform.telegram_validate_v2(text, jsonb)": (False, False),
            "platform.telegram_fingerprint_v2(text, jsonb)": (False, False),
            "platform.telegram_receipt_json(platform.telegram_update_receipts, text)": (
                True,
                False,
            ),
            "platform.material_result_valid(jsonb)": (False, False),
            "platform.material_integrity()": (True, False),
            "platform.material_target_check()": (True, False),
            "platform.material_suppression_check()": (True, False),
            "platform.material_no_file()": (True, False),
            "platform.message_effective(uuid, uuid)": (True, False),
            "platform.material_turn_usable(uuid, uuid)": (True, False),
            "platform.material_identity(uuid, uuid, jsonb)": (True, False),
            "platform.material_fold(uuid, uuid, uuid)": (True, False),
            "platform.material_apply(uuid, uuid, uuid, jsonb)": (True, False),
            "platform.material_apply_context(uuid, uuid, uuid, boolean)": (True, False),
            "platform.material_bump_turns(uuid, uuid[], uuid)": (True, False),
            "platform.material_bind(uuid, uuid, boolean, uuid)": (True, False),
            "platform.material_process(platform.messaging_jobs)": (True, False),
        }
        # Separate exact 0013 profile. The accepted 0012 names/signatures and
        # their assertions above remain unchanged; no wildcard/private grants.
        native_profiles = {}
        if revision in {
            "0013",
            "0015",
            "0016",
            "0017",
            "0018",
            "0019",
            "0020",
            "0021",
            "0022",
            "0023",
            "0024",
            "0025",
            "0026",
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            native_profiles = {
                "platform.human_context_hash(text,text[])": (True, False),
                "platform.human_context_text_valid(text)": (True, False),
                "platform.human_context_decimal(jsonb,boolean)": (True, False),
                "platform.human_context_uuid(jsonb)": (True, False),
                "platform.human_context_revision_json(platform.human_context_reconciliations)": (
                    True,
                    False,
                ),
                "platform.human_context_effective(app.messages,jsonb,text)": (True, False),
                "platform.human_context_projection(uuid,uuid,timestamptz)": (True, False),
                "platform.human_context_turn_projection(uuid,uuid,timestamptz)": (True, False),
                "platform.human_context_reason(jsonb,boolean)": (True, False),
                "platform.human_context_observation_digest(uuid,uuid,uuid,uuid,jsonb)": (
                    True,
                    False,
                ),
                "platform.human_context_preview(jsonb)": (True, False),
                "platform.human_context_observe(platform.telegram_update_receipts,jsonb)": (
                    True,
                    False,
                ),
                "platform.human_context_read(uuid)": (True, True),
                "platform.human_context_observations(uuid,integer,jsonb)": (True, True),
                "platform.human_context_reconcile_result(platform.human_context_reconciliations)": (
                    True,
                    False,
                ),
                "platform.human_context_reconcile(uuid,text,jsonb)": (True, True),
                "platform.human_context_current_valid(jsonb)": (True, False),
                "platform.human_context_snapshot_valid(jsonb,text)": (True, False),
                "platform.human_context_admission(uuid,uuid,jsonb)": (True, False),
                "platform.human_context_work_valid(platform.messaging_jobs)": (True, False),
                "platform.human_context_work_replay(uuid,uuid)": (True, True),
                "platform.human_context_wait(uuid,uuid,text)": (True, False),
                "platform.human_context_test_prelock(platform.messaging_jobs)": (True, False),
                "platform.human_context_test_guard(platform.messaging_jobs,jsonb)": (True, False),
                "platform.human_context_snapshot_check(jsonb,text)": (True, False),
                "platform.human_context_basic_current(uuid,uuid,uuid,bigint)": (True, False),
                "platform.human_context_escalation_hold(uuid,uuid,timestamptz)": (True, False),
                "platform.human_context_policy_result(platform.human_context_policy_receipts)": (
                    True,
                    False,
                ),
                "platform.human_context_policy_command(uuid,uuid,text,text,text,bigint,jsonb,jsonb)": (
                    True,
                    False,
                ),
                "platform.human_context_policy_guard()": (True, False),
                "platform.human_context_integrity()": (True, False),
                "platform.human_context_consistent()": (True, False),
                "platform.human_context_work_lookup(uuid,uuid)": (True, False),
                "platform.human_context_stale()": (True, False),
                "platform.human_context_schema_profile()": (True, False),
            }
        if revision in {
            "0015",
            "0016",
            "0017",
            "0018",
            "0019",
            "0020",
            "0021",
            "0022",
            "0023",
            "0024",
            "0025",
            "0026",
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            from scripts import native_context_db_catalog as catalog

            source = catalog.source_catalog(catalog.ROOT, revision)
            for signature, function in source["functions"].items():
                if signature.startswith("platform.ai_"):
                    native_profiles[signature] = (
                        function["security_definer"],
                        function["runtime_execute"],
                    )
            if revision in {
                "0018",
                "0019",
                "0020",
                "0021",
                "0022",
                "0023",
                "0024",
                "0025",
                "0026",
                "0027",
                "0028",
                "0029",
                "0030",
                "0031",
                "0032",
                "0033",
                "0034",
                "0035",
                "0036",
                "0037",
                "0038",
                "0039",
                "0040",
                "0041",
                "0042",
                "0043",
                "0044",
                "0045",
                "0046",
                "0047",
                "0048",
                "0049",
                "0050",
                "0051",
                "0052",
                "0053",
                "0054",
                "0055",
                "0056",
                "0057",
                "0058",
                "0059",
                "0060",
                "0061",
                "0062",
                "0063",
                "0064",
                "0065",
            }:
                for signature, function in source["functions"].items():
                    if (
                        signature.startswith("platform.configuration_")
                        or signature == "platform.business_configuration_schema_profile()"
                        or signature == "platform.published_knowledge_schema_profile()"
                        or (
                            revision
                            in {
                                "0020",
                                "0021",
                                "0022",
                                "0023",
                                "0024",
                                "0025",
                                "0026",
                                "0027",
                                "0028",
                                "0029",
                                "0030",
                                "0031",
                                "0032",
                                "0033",
                                "0034",
                                "0035",
                                "0036",
                                "0037",
                                "0038",
                                "0039",
                                "0040",
                                "0041",
                                "0042",
                                "0043",
                                "0044",
                                "0045",
                                "0046",
                                "0047",
                                "0048",
                                "0049",
                                "0050",
                                "0051",
                                "0052",
                                "0053",
                                "0054",
                                "0055",
                                "0056",
                                "0057",
                                "0058",
                                "0059",
                                "0060",
                                "0061",
                                "0062",
                                "0063",
                                "0064",
                                "0065",
                            }
                            and signature.startswith("platform.knowledge_")
                        )
                        or (
                            revision
                            in {
                                "0021",
                                "0022",
                                "0023",
                                "0024",
                                "0025",
                                "0026",
                                "0027",
                                "0028",
                                "0029",
                                "0030",
                                "0031",
                                "0032",
                                "0033",
                                "0034",
                                "0035",
                                "0036",
                                "0037",
                                "0038",
                                "0039",
                                "0040",
                                "0041",
                                "0042",
                                "0043",
                                "0044",
                                "0045",
                                "0046",
                                "0047",
                                "0048",
                                "0049",
                                "0050",
                                "0051",
                                "0052",
                                "0053",
                                "0054",
                                "0055",
                                "0056",
                                "0057",
                                "0058",
                                "0059",
                                "0060",
                                "0061",
                                "0062",
                                "0063",
                                "0064",
                                "0065",
                            }
                            and (
                                signature.startswith("platform.portfolio_")
                                or signature.startswith("platform.vision_")
                            )
                        )
                        or (
                            revision
                            in {
                                "0023",
                                "0024",
                                "0025",
                                "0026",
                                "0027",
                                "0028",
                                "0029",
                                "0030",
                                "0031",
                                "0032",
                                "0033",
                                "0034",
                                "0035",
                                "0036",
                                "0037",
                                "0038",
                                "0039",
                                "0040",
                                "0041",
                                "0042",
                                "0043",
                                "0044",
                                "0045",
                                "0046",
                                "0047",
                                "0048",
                                "0049",
                                "0050",
                                "0051",
                                "0052",
                                "0053",
                                "0054",
                                "0055",
                                "0056",
                                "0057",
                                "0058",
                                "0059",
                                "0060",
                                "0061",
                                "0062",
                                "0063",
                                "0064",
                                "0065",
                            }
                            and signature.startswith(("platform.intake_", "platform.duration_"))
                        )
                        or revision
                        in {
                            "0025",
                            "0026",
                            "0027",
                            "0028",
                            "0029",
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.service_request_")
                        or revision
                        in {
                            "0026",
                            "0027",
                            "0028",
                            "0029",
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.service_assessment_")
                        or revision
                        in {
                            "0027",
                            "0028",
                            "0029",
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.price_")
                        or revision
                        in {
                            "0028",
                            "0029",
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith(("platform.approval_", "platform.owner_decision_"))
                        or revision
                        in {
                            "0029",
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.quote_")
                        or revision
                        in {
                            "0030",
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature == "platform.telegram_ingest_own_text(text,jsonb,uuid)"
                        or revision
                        in {
                            "0031",
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.service_intent_")
                        or revision
                        in {
                            "0032",
                            "0033",
                            "0034",
                            "0035",
                            "0036",
                            "0037",
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.scheduling_")
                        or revision
                        in {
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith("platform.payment_checkout_")
                        or revision >= "0040"
                        and signature.startswith("platform.payment_reconciliation_")
                        or revision >= "0041"
                        and signature.startswith("platform.paid_hold_")
                        or revision >= "0042"
                        and signature.startswith(
                            (
                                "platform.manual_payment",
                                "platform.payment_activity",
                                "platform.payment_online_uncertain(",
                                "platform.payment_owner",
                                "platform.payment_refund",
                                "platform.paid_hold",
                                "platform.scheduling_paid_hold",
                            )
                        )
                        or revision
                        in {
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith(
                            (
                                "platform.fiscal_receipt_",
                                "platform.fiscal_receipts_owner(",
                                "platform.fiscal_post_gate(",
                            )
                        )
                        or revision
                        in {
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature == "platform.payment_review_schema_profile()"
                        or revision >= "0045"
                        and signature.startswith("platform.appointment_reminder_")
                        or revision >= "0047"
                        and (
                            signature.startswith("platform.client_question_")
                            or signature
                            in {
                                "platform.reminder_tasks(uuid)",
                                "platform.reminder_reply_detail(uuid,uuid,uuid)",
                            }
                        )
                        or revision
                        in {
                            "0038",
                            "0039",
                            "0040",
                            "0041",
                            "0042",
                            "0043",
                            "0044",
                            "0045",
                            "0046",
                            "0047",
                            "0048",
                            "0049",
                            "0050",
                            "0051",
                            "0052",
                            "0053",
                            "0054",
                            "0055",
                            "0056",
                            "0057",
                            "0058",
                            "0059",
                            "0060",
                            "0061",
                            "0062",
                            "0063",
                            "0064",
                            "0065",
                        }
                        and signature.startswith(
                            ("platform.payment_obligation_", "platform.percent_prepayment_")
                        )
                        or revision >= "0048"
                        and signature.startswith("platform.owner_decision_wait_")
                        or revision >= "0049"
                        and signature.startswith("platform.payment_hold_warning_")
                        or revision >= "0050"
                        and signature
                        in {
                            "platform.scheduling_reminder_routes_schema_profile()",
                            "platform.pending_telegram_visit_confirmation(platform.messaging_jobs)",
                        }
                        or revision >= "0051"
                        and signature
                        in {
                            "platform.reminder_tasks(uuid,boolean)",
                            "platform.owner_reminder_task_expiry_schema_profile()",
                        }
                        or revision >= "0053"
                        and signature.startswith(
                            ("platform.ops_", "platform.platform_ops_health_schema_profile(")
                        )
                        or revision >= "0054"
                        and signature.startswith("platform.support_access_")
                        or revision >= "0052"
                        and signature
                        in {
                            "platform.owner_ai_usage(uuid,timestamptz,timestamptz)",
                            "platform.owner_ai_usage_schema_profile()",
                        }
                    ):
                        native_profiles[signature] = (
                            function["security_definer"],
                            function["runtime_execute"],
                        )
        if revision >= "0056":
            native_profiles["platform.turn_vision(uuid,uuid,uuid,text,uuid,uuid)"] = (True, True)
            native_profiles["platform.turn_vision_schema_profile()"] = (True, False)
        if revision >= "0057":
            native_profiles["platform.telegram_service_request_schema_profile()"] = (True, False)
            native_profiles[
                "platform.telegram_service_request_observe(platform.messaging_jobs,platform.ai_runs,jsonb)"
            ] = (True, False)
        if revision >= "0058":
            native_profiles["platform.accepted_quote_turn_schema_profile()"] = (True, False)
            native_profiles["platform.accepted_quote_turn(platform.messaging_jobs)"] = (
                False,
                False,
            )
            native_profiles["platform.accepted_quote_turn_replay(uuid,bytea)"] = (False, False)
        if revision >= "0059":
            native_profiles["platform.client_request_withdrawal_schema_profile()"] = (True, False)
            for signature in (
                "platform.client_withdrawal_form(text)",
                "platform.client_request_last_withdrawal(app.service_requests)",
                "platform.client_reprice_size_mm(text)",
                "platform.client_reprice_source(app.service_requests,jsonb,boolean)",
                "platform.record_client_request_withdrawal(platform.messaging_jobs)",
                "platform.client_withdrawal_turn(platform.messaging_jobs)",
                "platform.client_withdrawal_turn_replay(uuid,bytea)",
            ):
                native_profiles[signature] = (False, False)
        if revision >= "0060":
            native_profiles["platform.telegram_cover_up_handoff_schema_profile()"] = (True, False)
            native_profiles[
                "platform.telegram_intake_observe(platform.messaging_jobs,platform.ai_runs,jsonb)"
            ] = (True, False)
        if revision >= "0061":
            native_profiles["platform.paid_confirmation_context_schema_profile()"] = (True, False)
        if revision >= "0062":
            native_profiles["platform.cancelled_appointment_reminder_schema_profile()"] = (
                True,
                False,
            )
        if revision >= "0063":
            native_profiles["platform.human_turn_routing_schema_profile()"] = (True, False)
        if revision >= "0064":
            native_profiles["platform.stale_ai_generation_schema_profile()"] = (True, False)
        if revision >= "0065":
            native_profiles["platform.replied_client_followup_schema_profile()"] = (True, False)
        native_names = {signature.split(".")[1].split("(")[0] for signature in native_profiles}
        native_rows = [row for row in functions if row["proname"] in native_names]
        assert len(native_rows) == len(native_profiles)
        native_oid_profiles = {}
        for signature, profile in native_profiles.items():
            oid = (
                await connection.execute(
                    text("SELECT CAST(CAST(:signature AS regprocedure) AS oid)"),
                    {"signature": signature},
                )
            ).scalar_one()
            assert oid not in native_oid_profiles, signature
            native_oid_profiles[oid] = profile
        assert {row["oid"] for row in native_rows} == set(native_oid_profiles)
        material_names = {signature.split(".")[1].split("(")[0] for signature in material_profiles}
        material_rows = [row for row in functions if row["proname"] in material_names]
        assert len(material_rows) == len(material_profiles) == 23
        material_oid_profiles = {}
        for signature, profile in material_profiles.items():
            oid = (
                await connection.execute(
                    text("SELECT CAST(CAST(:signature AS regprocedure) AS oid)"),
                    {"signature": signature},
                )
            ).scalar_one()
            assert oid not in material_oid_profiles, signature
            material_oid_profiles[oid] = profile
        assert {row["oid"] for row in material_rows} == set(material_oid_profiles)
        assert {row["proname"] for row in functions} == (
            legacy_functions
            | set(m1_3_profiles)
            | set(m2_profiles)
            | set(m3_profiles)
            | material_names
            | native_names
        )
        m1_3_profiles.update(m2_profiles)
        m1_3_profiles.update(m3_profiles)
        legacy_rows = [row for row in functions if row["proname"] in legacy_functions]
        assert all(
            row["prosecdef"] and row["rolname"] == "asm_migrator" and not row["public_execute"]
            for row in legacy_rows
        )
        for row in (row for row in functions if row["proname"] in m1_3_profiles):
            security_definer, runtime_execute = m1_3_profiles[row["proname"]]
            assert row["prosecdef"] is security_definer
            assert row["runtime_execute"] is runtime_execute
            assert row["rolname"] == "asm_migrator"
            assert not row["public_execute"]
            assert row["proconfig"] == ["search_path=pg_catalog, pg_temp"]
        for row in material_rows:
            security_definer, runtime_execute = material_oid_profiles[row["oid"]]
            assert row["prosecdef"] is security_definer
            assert row["runtime_execute"] is runtime_execute
            assert row["rolname"] == "asm_migrator"
            assert not row["public_execute"]
            assert row["proconfig"] == ["search_path=pg_catalog, pg_temp"]
        for row in native_rows:
            security_definer, runtime_execute = native_oid_profiles[row["oid"]]
            assert row["prosecdef"] is security_definer
            assert row["runtime_execute"] is runtime_execute
            assert row["rolname"] == "asm_migrator"
            assert not row["public_execute"]
            assert row["proconfig"] == ["search_path=pg_catalog, pg_temp"]
        assert all(row["proconfig"] == ["search_path=pg_catalog, pg_temp"] for row in functions)


async def test_real_schema_matches_contract_and_constraints(db):
    _, migrator = db
    contract = json.loads(Path("contracts/tenancy.v1.json").read_text())
    async with migrator.connect() as connection:
        revision = (
            await connection.execute(text("SELECT version_num FROM platform.alembic_version"))
        ).scalar_one()
        if revision >= "0053":
            # The tenancy.v1 snapshot describes 0003. Migration 0053 adds a nullable Ops label.
            contract["columns"]["platform.workspaces"].append("ops_label")
            contract["nullable_columns"].setdefault("platform.workspaces", []).append("ops_label")

        def verify(sync):
            inspector = inspect(sync)
            actual_fks = []
            for qualified, expected in contract["columns"].items():
                schema, table = qualified.split(".")
                columns = inspector.get_columns(table, schema=schema)
                assert [column["name"] for column in columns] == expected
                assert (
                    inspector.get_pk_constraint(table, schema=schema)["constrained_columns"]
                    == contract["primary_keys"][qualified]
                )
                assert [column["name"] for column in columns if column["nullable"]] == contract[
                    "nullable_columns"
                ].get(qualified, [])
                by_name = {column["name"]: column for column in columns}
                assert by_name["created_at"]["type"].timezone
                assert str(by_name["version"]["type"]) == "BIGINT"
                if "id" in by_name:
                    assert "uuidv7()" in by_name["id"]["default"]
                checks = inspector.get_check_constraints(table, schema=schema)
                assert any("version > 0" in check["sqltext"] for check in checks)
                if "role" in by_name:
                    for role in contract["permissions_by_role"]:
                        assert any(role in check["sqltext"] for check in checks)
                for status in contract["statuses"][qualified]:
                    assert any(status in check["sqltext"] for check in checks)
                for fk in inspector.get_foreign_keys(
                    table, schema=schema, postgresql_ignore_search_path=True
                ):
                    assert fk["options"].get("ondelete") == "RESTRICT"
                    actual_fks.append(
                        [
                            qualified,
                            fk["constrained_columns"],
                            fk["referred_schema"] + "." + fk["referred_table"],
                            fk["referred_columns"],
                        ]
                    )
            assert sorted(actual_fks, key=str) == sorted(contract["foreign_keys"], key=str)

        await connection.run_sync(verify)


async def test_concurrent_cas_has_exactly_one_winner(seeded):
    runtime, _ = seeded
    barrier = asyncio.Barrier(2)

    async def rename(name):
        try:
            async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
                await asyncio.wait_for(barrier.wait(), 3)
                await unit.rename_business(BA, name, 1)
                return "updated"
        except TenancyError as error:
            return error.code.value

    results = await asyncio.gather(rename("first"), rename("second"))
    assert sorted(results) == ["STALE_STATE", "updated"]
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["version"] == 2


async def test_membership_revocation_is_serialized_with_active_transaction(seeded):
    runtime, migrator = seeded
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["id"] == BA
        with pytest.raises(DBAPIError) as caught:
            async with migrator.begin() as connection:
                await connection.execute(text("SET LOCAL lock_timeout='100ms'"))
                await connection.execute(
                    text(
                        "UPDATE platform.workspace_memberships SET status='REVOKED' "
                        "WHERE workspace_id=:ws AND user_account_id=:actor"
                    ),
                    {"ws": A, "actor": UA},
                )
        assert caught.value.orig.sqlstate == "55P03"
    async with migrator.begin() as connection:
        await connection.execute(
            text(
                "UPDATE platform.workspace_memberships SET status='REVOKED' "
                "WHERE workspace_id=:ws AND user_account_id=:actor"
            ),
            {"ws": A, "actor": UA},
        )
    with pytest.raises(TenancyError, match="ACCESS_DENIED"):
        async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()):
            pytest.fail("revoked membership")


async def test_suppressed_database_error_still_rolls_back_whole_unit(seeded):
    runtime, _ = seeded
    with pytest.raises(TenancyError, match="TRANSACTION_STATE"):
        async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
            await unit.rename_business(BA, "must roll back", 1)
            with pytest.raises(TenancyError, match="INVALID_STATE"):
                # Deliberately probe the internal boundary: consumers never execute arbitrary SQL.
                await unit._execute("UPDATE app.businesses SET status='invalid'", {})
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        row = await unit.get_business(BA)
        assert row["version"] == 1 and row["name"] == "A"


async def test_duplicate_id_other_workspace_is_not_unique_constraint_oracle(seeded):
    runtime, migrator = seeded
    async with runtime.engine.begin() as connection:
        await raw_context(connection, B, UB)
        await connection.execute(
            text("INSERT INTO app.businesses(workspace_id,id,name) VALUES (:ws,:id,'B copy')"),
            {"ws": B, "id": BA},
        )
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), A, uuid4()) as unit:
        assert (await unit.get_business(BA))["name"] == "A"
    async with migrator.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO platform.workspace_memberships(workspace_id,user_account_id,role) "
                "VALUES (:ws,:actor,'PROVIDER')"
            ),
            {"ws": B, "actor": UA},
        )
    async with runtime.tenancy.transaction(AuthenticatedAccount(UA), B, uuid4()) as unit:
        assert (await unit.get_business(BA))["name"] == "B copy"
        assert unit.context.permissions == {Permission.READ}


async def test_row_security_off_does_not_bypass_rls(seeded):
    runtime, _ = seeded
    with pytest.raises(DBAPIError) as caught:
        async with runtime.engine.begin() as connection:
            await raw_context(connection)
            await connection.execute(text("SET LOCAL row_security=off"))
            await connection.execute(text("SELECT * FROM app.businesses"))
    assert caught.value.orig.sqlstate == "42501"
