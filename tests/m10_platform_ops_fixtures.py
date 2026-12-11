"""Generate and remove U4's synthetic Workspace, queue and session facts."""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest_asyncio
from asm.auth.crypto import PASSWORD_HASHER, new_token
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.provision_local_ops import provision

OWNER_LOGIN = "u4.synthetic.owner"
OPS_LOGIN = "u4.synthetic.operator"
SUCCESSOR_LOGIN = "u4.synthetic.successor"
OPS_PREFIX = "/api/v1/ops"
MARKERS = {
    "text": "U4-PRIVATE-CLIENT-TEXT",
    "file": "U4-PRIVATE-FILE",
    "prompt": "U4-PRIVATE-FULL-PROMPT",
    "secret": "U4-PRIVATE-CONNECTION-SECRET",
    "payment": "U4-PRIVATE-PAYMENT-DETAIL",
}
WORKER_MARKER = "U4-PRIVATE-WORKER"
DEAD_REASON = "DEPENDENCY_UNAVAILABLE"


@dataclass(frozen=True)
class Pilot:
    workspace: UUID = field(default_factory=uuid4)
    neighbor: UUID = field(default_factory=uuid4)
    owner: UUID = field(default_factory=uuid4)
    business: UUID = field(default_factory=uuid4)
    unknown_connection: UUID = field(default_factory=uuid4)
    stale_connection: UUID = field(default_factory=uuid4)
    unavailable_connection: UUID = field(default_factory=uuid4)
    dead_job: UUID = field(default_factory=uuid4)
    expired_job: UUID = field(default_factory=uuid4)
    label: str = "pilot-a"
    neighbor_label: str = "pilot-b"
    password: str = field(default_factory=new_token, repr=False)
    successor_password: str = field(default_factory=new_token, repr=False)

    @property
    def draft_path(self):
        return f"/api/v1/workspaces/{self.workspace}/businesses/{self.business}/configuration/draft"

    def health(self, workspace=None):
        return f"{OPS_PREFIX}/workspaces/{workspace or self.workspace}/health"


async def seed_owner(connection, pilot, revision):
    account = {"account": pilot.owner, "workspace": pilot.workspace, "business": pilot.business}
    await connection.execute(
        text("INSERT INTO platform.user_accounts(id) VALUES (:account)"), account
    )
    await connection.execute(
        text("""
          INSERT INTO platform.auth_credentials(user_account_id,login,password_hash)
          VALUES (:account,:login,:hash)
        """),
        account | {"login": OWNER_LOGIN, "hash": PASSWORD_HASHER.hash(pilot.password)},
    )
    await connection.execute(
        text("INSERT INTO platform.workspaces(id) VALUES (:workspace),(:neighbor)"),
        account | {"neighbor": pilot.neighbor},
    )
    if revision >= "0053":
        await connection.execute(
            text("""
              UPDATE platform.workspaces SET ops_label=CASE WHEN id=:workspace THEN :label ELSE :neighbor_label END
               WHERE id IN (:workspace,:neighbor)
            """),
            account
            | {
                "neighbor": pilot.neighbor,
                "label": pilot.label,
                "neighbor_label": pilot.neighbor_label,
            },
        )
    await connection.execute(
        text("""
          INSERT INTO platform.workspace_memberships(workspace_id,user_account_id,role)
          VALUES (:workspace,:account,'OWNER')
        """),
        account,
    )
    await connection.execute(
        text("""
          INSERT INTO app.businesses(workspace_id,id,name) VALUES (:workspace,:business,:name)
        """),
        account | {"name": MARKERS["secret"]},
    )


async def seed_queues(connection, pilot):
    at = datetime.now(UTC).replace(microsecond=0)
    context = {
        "workspace": pilot.workspace,
        "business": pilot.business,
        "connection": uuid4(),
        "client": uuid4(),
        "identity": uuid4(),
        "conversation": uuid4(),
        "now": at,
    }

    async def execute(sql, **values):
        await connection.execute(text(sql), context | values)

    await execute("""
      INSERT INTO platform.workspace_service_modes(workspace_id,mode,reason_code,effective_from)
      VALUES (:workspace,'GRACE','TEST_GRACE',CAST(:now AS timestamptz)-interval '1 hour')
    """)
    await execute("""
      INSERT INTO app.channel_connections(workspace_id,id,business_id,provider,bot_identity,external_connection_id)
      VALUES (:workspace,:connection,:business,'CONTROLLED','u4-fixture','u4-controlled')
    """)
    for number, (connection_id, observation) in enumerate(
        [
            (pilot.unknown_connection, None),
            (pilot.stale_connection, at - timedelta(minutes=5)),
            (pilot.unavailable_connection, at),
        ],
        1,
    ):
        error = DEAD_REASON if connection_id == pilot.unavailable_connection else None
        values = {
            "telegram": connection_id,
            "external": f"u4-telegram-{number}",
            "bot": "9988774455",
            "observed": observation,
            "generation": 1 if observation else None,
            "enabled": True if observation and not error else None,
            "error": error,
        }
        await execute(
            """
          INSERT INTO app.channel_connections(workspace_id,id,business_id,provider,bot_identity,external_connection_id)
          VALUES (:workspace,:telegram,:business,'TELEGRAM',:bot,:external)
        """,
            **values,
        )
        await execute(
            """
          INSERT INTO platform.telegram_connection_state(
            workspace_id,connection_id,bot_identity,external_connection_id,owner_user_id,
            observed_at,observed_generation,observation_xid,is_enabled,can_reply,error_code)
          VALUES (:workspace,:telegram,:bot,:external,'9988773322',
            :observed,:generation,CASE WHEN CAST(:observed AS timestamptz) IS NOT NULL THEN pg_current_xact_id() END,
            :enabled,:enabled,:error)
        """,
            **values,
        )

    await execute("INSERT INTO app.clients(workspace_id,id) VALUES (:workspace,:client)")
    await execute("""
      INSERT INTO app.client_identities(workspace_id,id,client_id,provider,external_user_id)
      VALUES (:workspace,:identity,:client,'CONTROLLED','u4-private-user')
    """)
    await execute("""
      INSERT INTO app.conversations(workspace_id,id,connection_id,business_id,client_id,identity_id,provider_chat_id)
      VALUES (:workspace,:conversation,:connection,:business,:client,:identity,'u4-private-chat')
    """)
    oldest = at - timedelta(minutes=20)
    boxes = []
    for created in (oldest, at - timedelta(minutes=3)):
        message, box = uuid4(), uuid4()
        await execute(
            """
          INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
            direction,content_type,text,occurred_at)
          VALUES (:workspace,:message,:conversation,:connection,'u4-private-chat','OUTBOUND','TEXT',:message_text,:now)
        """,
            message=message,
            message_text=MARKERS["text"],
        )
        await execute(
            """
          INSERT INTO app.outbox_events(workspace_id,id,connection_id,message_id,created_at)
          VALUES (:workspace,:box,:connection,:message,:created)
        """,
            box=box,
            message=message,
            created=created,
        )
        boxes.append(box)

    oldest_inbox = at - timedelta(minutes=7)
    for event_id, received, failed in [
        ("u4-pending", oldest_inbox, False),
        ("u4-terminal", oldest, True),
    ]:
        inbox, correlation = uuid4(), uuid4()
        await execute(
            """
          INSERT INTO platform.inbox_events(workspace_id,id,connection_id,provider,bot_identity,
            external_connection_id,event_id,normalized_event,event_fingerprint,correlation_id,
            received_at,status,result_code,completed_at)
          VALUES (:workspace,:inbox,:connection,'CONTROLLED','u4-fixture','u4-controlled',
            :event_id,CAST(:payload AS jsonb),decode(repeat('1a',32),'hex'),:correlation,
            :received,:status,:reason,:completed)
        """,
            inbox=inbox,
            event_id=event_id,
            payload=json.dumps(MARKERS),
            correlation=correlation,
            received=received,
            status="FAILED" if failed else "PENDING",
            reason=DEAD_REASON if failed else None,
            completed=at if failed else None,
        )
        if failed:
            await execute(
                """
              INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,inbox_id,
                correlation_id,status,attempt_count,first_started_at,error_code,completed_at)
              VALUES (:workspace,:job,:connection,'PROCESS_INBOX',:inbox,:correlation,
                'DEAD',1,:received,:reason,:now)
            """,
                job=pilot.dead_job,
                inbox=inbox,
                correlation=correlation,
                received=received,
                reason=DEAD_REASON,
            )
        else:
            await execute(
                """
              INSERT INTO platform.messaging_jobs(workspace_id,connection_id,kind,inbox_id,correlation_id)
              VALUES (:workspace,:connection,'PROCESS_INBOX',:inbox,:correlation)
            """,
                inbox=inbox,
                correlation=correlation,
            )

    await execute(
        """
      INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,outbox_id,
        correlation_id,status,claim_token,lease_until,worker_id,attempt_count,first_started_at)
      VALUES (:workspace,:id,:connection,'SEND_MANUAL_TEXT',:box,:correlation,'RUNNING',
        :claim,CAST(:now AS timestamptz)-interval '2 minutes',:worker,1,:started)
    """,
        id=pilot.expired_job,
        box=boxes[0],
        correlation=uuid4(),
        claim=uuid4(),
        worker=WORKER_MARKER,
        started=oldest,
    )
    await execute(
        """
      INSERT INTO platform.messaging_jobs(workspace_id,connection_id,kind,outbox_id,correlation_id)
      VALUES (:workspace,:connection,'SEND_MANUAL_TEXT',:box,:correlation)
    """,
        box=boxes[1],
        correlation=uuid4(),
    )
    return oldest, oldest_inbox


async def effects(migrator, pilot):
    async with migrator.connect() as connection:
        sql = """
          SELECT
            (SELECT count(*) FROM platform.workspace_memberships WHERE workspace_id IN (:a,:b)) AS memberships,
            (SELECT count(*) FROM platform.inbox_events WHERE workspace_id IN (:a,:b) AND status='PROCESSED') AS processed,
            (SELECT count(*) FROM app.outbox_events WHERE workspace_id IN (:a,:b) AND status='SENT') AS sent,
            (SELECT count(*) FROM app.outbox_events WHERE workspace_id IN (:a,:b)) AS outbox,
            (SELECT count(*) FROM platform.messaging_jobs WHERE workspace_id IN (:a,:b)) AS jobs,
            (SELECT coalesce(sum(attempt_count),0) FROM platform.messaging_jobs WHERE workspace_id IN (:a,:b)) AS attempts,
            (SELECT count(*) FROM app.payment_checkout_attempts WHERE workspace_id IN (:a,:b)) AS payments,
            (SELECT count(*) FROM platform.manual_payment_movements WHERE workspace_id IN (:a,:b)) AS manual_movements,
            (SELECT count(*) FROM platform.business_configuration_receipts WHERE workspace_id IN (:a,:b)) AS configuration_commands
        """
        return dict(
            (await connection.execute(text(sql), {"a": pilot.workspace, "b": pilot.neighbor}))
            .mappings()
            .one()
        )


async def cleanup(migrator, pilot, operators=()):
    async with migrator.begin() as connection:
        ids = {
            "a": pilot.workspace,
            "b": pilot.neighbor,
            "accounts": [pilot.owner, *operators],
        }
        for table in (
            "platform.messaging_jobs",
            "app.outbox_events",
            "platform.inbox_events",
            "app.messages",
            "app.conversations",
            "app.client_identities",
            "app.clients",
            "platform.telegram_connection_state",
            "app.channel_connections",
            "platform.workspace_service_modes",
            "platform.business_configuration_receipts",
            "platform.business_configuration_state",
            "platform.workspace_memberships",
            "app.businesses",
        ):
            await connection.execute(
                text(f"DELETE FROM {table} WHERE workspace_id IN (:a,:b)"), ids
            )
        await connection.execute(text("DELETE FROM platform.workspaces WHERE id IN (:a,:b)"), ids)
        for table in ("auth_sessions", "platform_role_assignments", "auth_credentials"):
            await connection.execute(
                text(f"DELETE FROM platform.{table} WHERE user_account_id=ANY(:accounts)"),
                ids,
            )
        await connection.execute(
            text("DELETE FROM platform.user_accounts WHERE id=ANY(:accounts)"), ids
        )


@asynccontextmanager
async def prepared_pilot(db, pilot):
    runtime, migrator = db
    async with migrator.begin() as connection:
        await seed_owner(connection, pilot, "0056")
        oldest, oldest_inbox = await seed_queues(connection, pilot)
    operators = []
    try:
        for login, password in (
            (OPS_LOGIN, pilot.password),
            (SUCCESSOR_LOGIN, pilot.successor_password),
        ):
            provisioned = await provision(
                "TEST", os.environ["ASM_MIGRATION_DATABASE_URL"], login, password
            )
            operators.append(UUID(provisioned["user_account_id"]))
        yield pilot, tuple(operators), runtime, migrator, oldest, oldest_inbox
    finally:
        await cleanup(migrator, pilot, operators)


@pytest_asyncio.fixture
async def pilot(db):
    async with prepared_pilot(db, Pilot()) as prepared:
        yield prepared


async def revoke(migrator, operator):
    async with migrator.begin() as connection:
        count = (
            await connection.execute(
                text("""
          WITH revoked AS (
            UPDATE platform.platform_role_assignments SET revoked_at=clock_timestamp()
            WHERE user_account_id=:operator AND revoked_at IS NULL RETURNING user_account_id
          ) SELECT count(*) FROM revoked
        """),
                {"operator": operator},
            )
        ).scalar_one()
        assert count == 1


async def revoke_for_browser(operator):
    url = make_url(os.environ["ASM_MIGRATION_DATABASE_URL"])
    if os.environ.get("ASM_ENVIRONMENT") != "TEST" or (url.username, url.database) != (
        "asm_migrator",
        "asm_test",
    ):
        raise RuntimeError("The U4 browser fixture requires the isolated asm_test database.")
    engine = create_async_engine(url, hide_parameters=True)
    try:
        await revoke(engine, operator)
    finally:
        await engine.dispose()


@asynccontextmanager
async def browser_session(settings):
    from test_auth_postgres import browser

    async with browser(settings) as (_, client):
        yield client


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "revoke":
        raise SystemExit("Expected the U4 revoke command and a synthetic operator ID.")
    asyncio.run(revoke_for_browser(UUID(sys.argv[2])))
