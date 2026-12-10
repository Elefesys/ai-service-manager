"""Isolated TEST identities and real queue work for U6/U7."""

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from uuid import UUID, uuid4

import httpx
from asm.auth.crypto import new_token
from asm.messaging.worker import Worker
from asm.ops.auth import ops_verifier
from asm.telegram.client import TelegramClient
from asm.telegram.config import TelegramSettings
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m2_3_db_postgres import (
    BOT,
    CLIENT,
    EXTERNAL,
    OWNER,
    ingress,
    projection,
    request,
    v2_fixture,
)
from test_tenancy_postgres import BB, A, B

from scripts.provision_local_ops import provision

OPS = "/api/v1/ops"
WORKSPACE_LABEL = "u67-incidents"
NEIGHBOR_LABEL = "u67-empty"
PRIVATE_MARKER = "U67-SYNTHETIC-PRIVATE-TEXT"
LOCK_OPERATOR_ROLE = """SELECT user_account_id FROM platform.platform_role_assignments
  WHERE user_account_id=:target AND role='PLATFORM_OPERATOR' AND revoked_at IS NULL FOR UPDATE"""


def workspace_path(workspace=A):
    return f"{OPS}/workspaces/{workspace}"


def recovery_path(action, target, workspace=A):
    return f"{workspace_path(workspace)}/recovery/{action}/{target}"


@dataclass(frozen=True)
class Operator:
    id: UUID
    login: str
    password: str = field(repr=False)


async def cleanup_recovery(migrator, *actors):
    ids = [actor.id for actor in actors]
    async with migrator.begin() as connection:
        for table, column in (
            ("ops_recovery_audit", "actor_id"),
            ("ops_recovery_receipts", "actor_id"),
            ("ops_recovery_permissions", "user_account_id"),
            ("auth_sessions", "user_account_id"),
            ("platform_role_assignments", "user_account_id"),
            ("auth_credentials", "user_account_id"),
            ("user_accounts", "id"),
        ):
            await connection.execute(
                text(f"DELETE FROM platform.{table} WHERE {column}=ANY(:ids)"), {"ids": ids}
            )


@asynccontextmanager
async def recovery_operator(migrator, workspace=None, actions=()):
    login = "u67." + uuid4().hex[:16]
    password = new_token()
    result = await provision(
        "TEST",
        os.environ["ASM_MIGRATION_DATABASE_URL"],
        login,
        password,
        recovery_workspace=workspace,
        recovery_actions=actions,
    )
    operator = Operator(UUID(result["user_account_id"]), login, password)
    try:
        yield operator
    finally:
        await cleanup_recovery(migrator, operator)


class TelegramWire:
    def __init__(self):
        self.preflight_unavailable = False
        self.send_unknown = False
        self.calls = []

    @property
    def sends(self):
        return self.calls.count("sendMessage")

    async def __call__(self, message):
        method = message.url.path.rsplit("/", 1)[-1]
        self.calls.append(method)
        if method == "getBusinessConnection":
            if self.preflight_unavailable:
                raise httpx.ReadTimeout("synthetic before send", request=message)
            observed = {
                "id": EXTERNAL,
                "user": {"id": int(OWNER), "is_bot": False},
                "user_chat_id": int(OWNER),
                "date": 1789990000,
                "is_enabled": True,
                "rights": {"can_reply": True},
            }
            return httpx.Response(200, json={"ok": True, "result": observed})
        assert method == "sendMessage"
        if self.send_unknown:
            raise httpx.ReadTimeout("synthetic after send", request=message)
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "message_id": 9001,
                    "business_connection_id": EXTERNAL,
                    "chat": {"id": int(CLIENT), "type": "private"},
                },
            },
        )


async def delivery_job(h, outbox_id):
    (row,) = await query(
        h,
        """SELECT j.id,j.version,j.status,j.error_code,j.attempt_count,j.correlation_id,j.available_at,
                  o.id AS outbox_id,o.status AS delivery_status,o.attempt_id,o.dispatch_started_at
             FROM platform.messaging_jobs j JOIN app.outbox_events o
               ON (o.workspace_id,o.id)=(j.workspace_id,j.outbox_id)
            WHERE o.id=:id""",
        id=outbox_id,
    )
    return dict(row)


async def short_ops_session(migrator, client):
    assert migrator.url.database == "asm_test"
    cookie = client.cookies.get("asm_ops_session_local")
    assert cookie is not None
    async with migrator.begin() as conn:
        return (
            await conn.execute(
                text("""
                  UPDATE platform.auth_sessions
                  SET expires_at=clock_timestamp()+interval '1.05 seconds'
                  WHERE token_hash=:token AND purpose='PLATFORM_OPS'
                  RETURNING expires_at
                """),
                {"token": ops_verifier(cookie)},
            )
        ).scalar_one()


@asynccontextmanager
async def locked_recovery_row(migrator, statement, target):
    async with migrator.begin() as conn:
        assert (await conn.execute(text(statement), {"target": target})).scalar_one() is not None
        yield (await conn.execute(text("SELECT pg_backend_pid()"))).scalar_one()


async def wait_through_expiry(migrator, holder, expires_at):
    async with migrator.connect() as observer:
        async with asyncio.timeout(2):
            while True:
                blocked_at = (
                    await observer.execute(
                        text("""
                          SELECT clock_timestamp() WHERE EXISTS (
                            SELECT 1 FROM pg_stat_activity a
                            WHERE a.datname=current_database()
                              AND :holder=ANY(pg_blocking_pids(a.pid))
                          )
                        """),
                        {"holder": holder},
                    )
                ).scalar_one_or_none()
                if blocked_at is not None:
                    break
                await asyncio.sleep(0.01)
        assert blocked_at < expires_at
        await observer.execute(
            text("SELECT pg_sleep_until(:release)"),
            {"release": expires_at + timedelta(milliseconds=80)},
        )


async def request_waiting_for_expiry(migrator, client, statement, target, request):
    async with locked_recovery_row(migrator, statement, target) as holder:
        expires_at = await short_ops_session(migrator, client)
        pending = asyncio.create_task(request())
        try:
            await wait_through_expiry(migrator, holder, expires_at)
        except BaseException:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            raise
    return await asyncio.wait_for(pending, 5)


async def domain_counts(h):
    (row,) = await query(
        h,
        """SELECT
             (SELECT count(*) FROM app.messages WHERE workspace_id=:ws) AS messages,
             (SELECT count(*) FROM app.outbox_events WHERE workspace_id=:ws) AS outbox,
             (SELECT count(*) FROM platform.inbox_events WHERE workspace_id=:ws) AS inbox,
             (SELECT count(*) FROM app.payment_movements WHERE workspace_id=:ws) AS movements,
             (SELECT count(*) FROM platform.payment_refund_intents WHERE workspace_id=:ws) AS refunds""",
        ws=A,
    )
    return dict(row)


@dataclass(frozen=True)
class QueueCase:
    harness: object
    operator: Operator
    wire: TelegramWire
    client: TelegramClient
    retry: dict
    unknown: dict
    inbox_id: UUID
    inbound_job_id: UUID
    message_id: UUID
    conversation_id: UUID


async def crowd_queue(case):
    h = case.harness
    worker = Worker(h.kernel, h.adapter, telegram=case.client)
    case.wire.preflight_unavailable = True
    try:
        for index in range(20):
            queued = await request(h, case.conversation_id, f"u67-recent-{index}", PRIVATE_MARKER)
            assert await worker.run_once()
            job = await delivery_job(h, UUID(queued["outbox_id"]))
            assert (job["status"], job["error_code"]) == ("READY", "DEPENDENCY_UNAVAILABLE")
            await query(
                h,
                """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()+interval '5 minutes'
                   WHERE id=:id RETURNING id""",
                id=job["id"],
            )
    finally:
        case.wire.preflight_unavailable = False
    assert case.wire.sends == 1


@asynccontextmanager
async def queue_case(h):
    async with h.migrator.begin() as connection:
        await connection.execute(
            text("""
              UPDATE platform.workspaces SET ops_label=CASE WHEN id=:a THEN :label ELSE :neighbor END
              WHERE id IN (:a,:b)
            """),
            {"a": A, "b": B, "label": WORKSPACE_LABEL, "neighbor": NEIGHBOR_LABEL},
        )
        # The empty Workspace also has a connection whose rights have never been observed.
        await connection.execute(
            text("""
              INSERT INTO app.channel_connections(workspace_id,id,business_id,provider,
                                                   bot_identity,external_connection_id)
              VALUES (:ws,:id,:business,'TELEGRAM',:bot,:external)
            """),
            {"ws": B, "id": uuid4(), "business": BB, "bot": BOT, "external": "u67-unobserved"},
        )
    wire = TelegramWire()
    client = TelegramClient(
        TelegramSettings(
            ASM_ENVIRONMENT="TEST",
            ASM_TELEGRAM_ENABLED=True,
            TG_BOT_TOKEN=f"{BOT}:synthetic_ops_transport_token",
            TG_WEBHOOK_SECRET="synthetic_ops_webhook_secret",
            ASM_TELEGRAM_EXPECTED_BOT_ID=BOT,
            ASM_TELEGRAM_WEBHOOK_URL="https://test.invalid/webhooks/telegram",
        ),
        transport=httpx.MockTransport(wire),
    )
    try:
        saved = projection()
        saved["event"]["text"] = PRIVATE_MARKER
        inbound = await ingress(h, v2_fixture(saved))
        claim = await h.kernel.claim_job("u67-fixture-inbox")
        assert str(claim.job_id) == inbound["job_id"]
        original = await h.kernel.process_inbox(claim)
        (row,) = await query(
            h, "SELECT conversation_id FROM app.messages WHERE id=:id", id=original.message_id
        )
        conversation = row["conversation_id"]
        # This show drives only the Inbox and the two selected manual send jobs.
        await query(
            h,
            """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()+interval '5 minutes'
               WHERE workspace_id=:ws AND kind='PROCESS_TURN' RETURNING id""",
            ws=A,
        )
        worker = Worker(h.kernel, h.adapter, telegram=client)
        queued = await request(h, conversation, "u67-ready", PRIVATE_MARKER)
        wire.preflight_unavailable = True
        assert await worker.run_once()
        assert wire.sends == 0
        retry = await delivery_job(h, UUID(queued["outbox_id"]))
        assert retry["status"] == "READY" and retry["error_code"] == "DEPENDENCY_UNAVAILABLE"
        assert retry["attempt_id"] is None and retry["dispatch_started_at"] is None
        await query(
            h,
            """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()+interval '5 minutes'
               WHERE id=:id RETURNING id""",
            id=retry["id"],
        )
        lost = await request(h, conversation, "u67-unknown", PRIVATE_MARKER)
        wire.preflight_unavailable = False
        wire.send_unknown = True
        assert await worker.run_once()
        wire.send_unknown = False
        unknown = await delivery_job(h, UUID(lost["outbox_id"]))
        assert unknown["delivery_status"] == "UNKNOWN" and wire.sends == 1
        assert unknown["dispatch_started_at"] is not None
        async with recovery_operator(h.migrator, A, ("retry", "replay")) as operator:
            yield QueueCase(
                h,
                operator,
                wire,
                client,
                retry,
                unknown,
                UUID(inbound["inbox_id"]),
                UUID(inbound["job_id"]),
                original.message_id,
                conversation,
            )
    finally:
        await client.aclose()
