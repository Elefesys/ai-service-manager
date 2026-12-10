"""Prepare a real checkout attempt and a separate waiting observation for Ops Resync."""

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from uuid import UUID, uuid4

import httpx
from asm.auth.crypto import new_token
from asm.client_payments.reconciliation import RecoveryPaymentObservation
from asm.client_payments.yookassa import TestShop, YooKassa
from asm.foundation import RuntimeDatabase, Settings, create_app
from sqlalchemy import text
from test_m8_payment_reconciliation_postgres import SHOP, ReconciliationWire, inbox, notify, placed
from test_m10_platform_ops_postgres import OPS_PREFIX, ORIGIN, login
from test_tenancy_postgres import B

from scripts.provision_local_ops import provision


class PaymentRecoveryWire(ReconciliationWire):
    def __init__(self):
        super().__init__()
        self.started = asyncio.Event()
        self.resume: asyncio.Event | None = None

    async def call(self, request):
        if (
            self.resume is not None
            and request.method == "GET"
            and request.url.path.startswith("/v3/payments/")
        ):
            self.started.set()
            await self.resume.wait()
        return await super().call(request)

    @property
    def posts(self) -> int:
        return sum(method == "POST" for method, *_ in self.requests)


@dataclass(frozen=True, slots=True)
class PaymentRecoverySeed:
    target_id: UUID
    provider_id: str = field(repr=False)
    peer_provider_id: str = field(repr=False)
    wire: PaymentRecoveryWire = field(repr=False)
    provider: YooKassa = field(repr=False)
    store: TestShop = field(default=SHOP, repr=False)

    @property
    def workspace_id(self) -> UUID:
        return self.store.workspace_id

    @property
    def diagnostics_path(self) -> str:
        return f"{OPS_PREFIX}/workspaces/{self.workspace_id}/diagnostics"

    def path(self, workspace: UUID | None = None) -> str:
        return f"{OPS_PREFIX}/workspaces/{workspace or self.workspace_id}/recovery/resync/{self.target_id}"

    def observation(self, store: TestShop | None = None) -> RecoveryPaymentObservation:
        configured = store or self.store
        return RecoveryPaymentObservation(self.provider, {configured.scope: configured})


@asynccontextmanager
async def prepared_payment_recovery(h, auth, webhook):
    wire = PaymentRecoveryWire()
    _, _, _, provider = await placed(h, auth, wire)
    try:
        known = wire.paid()
        target = await inbox(h, known["id"])
        peer = f"u7-peer-{uuid4().hex}"
        assert await notify(webhook, peer) == 200
        assert (await inbox(h, peer))["status"] == "READY"
        yield PaymentRecoverySeed(target["id"], known["id"], peer, wire, provider)
    finally:
        await provider.aclose()


@dataclass(frozen=True, slots=True)
class PaymentOperator:
    id: UUID
    login: str
    password: str = field(repr=False)


@asynccontextmanager
async def prepared_payment_operator(migrator, workspace: UUID, *, foreign_workspace: UUID = B):
    username = f"u7.resync.{uuid4().hex}"
    password = new_token()
    account = await provision(
        os.environ["ASM_ENVIRONMENT"], os.environ["ASM_MIGRATION_DATABASE_URL"], username, password
    )
    operator = PaymentOperator(UUID(account["user_account_id"]), username, password)
    try:
        async with migrator.begin() as c:
            await c.execute(
                text("""
                  INSERT INTO platform.ops_recovery_permissions(user_account_id,workspace_id,action)
                  VALUES(:operator,:workspace,'resync'),(:operator,:foreign,'resync')
                """),
                {"operator": operator.id, "workspace": workspace, "foreign": foreign_workspace},
            )
        yield operator
    finally:
        async with migrator.begin() as c:
            for table, column in (
                ("platform.ops_recovery_audit", "actor_id"),
                ("platform.ops_recovery_receipts", "actor_id"),
                ("platform.ops_recovery_permissions", "user_account_id"),
                ("platform.auth_sessions", "user_account_id"),
                ("platform.platform_role_assignments", "user_account_id"),
                ("platform.auth_credentials", "user_account_id"),
                ("platform.user_accounts", "id"),
            ):
                await c.execute(
                    text(f"DELETE FROM {table} WHERE {column}=:actor"), {"actor": operator.id}
                )


class _DropSelectedResponse(httpx.ASGITransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await super().handle_async_request(request)
        if request.extensions.get("drop_resync_response"):
            await response.aclose()
            raise httpx.ReadError("Synthetic lost response", request=request)
        return response


@asynccontextmanager
async def payment_ops_session(operator: PaymentOperator, observation: RecoveryPaymentObservation):
    settings = Settings(auth_origins=(ORIGIN,))
    app = create_app(settings, RuntimeDatabase(settings), recovery_payments=observation)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=_DropSelectedResponse(app=app), base_url=ORIGIN) as client,
    ):
        response = await login(client, f"{OPS_PREFIX}/auth", operator.login, operator.password)
        assert response.status_code == 200
        yield client, {"Origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]}
