import argparse
import asyncio
import hashlib
import json
import os
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from asm import __version__
from asm.auth.config import AuthSettings
from asm.auth.http import install_auth
from asm.auth.service import AuthService
from asm.auth.store import AuthStore
from asm.billing.http import install_billing
from asm.tenancy import TenantDatabase

if TYPE_CHECKING:
    from collections.abc import Callable

    from httpx import AsyncBaseTransport

    from asm.ai.contracts import AnyGatewayConfig
    from asm.ai.fake import FakeAdapter
    from asm.ai.runtime import SyntheticRuntime
    from asm.ai.runtime_settings import (
        IntakeRuntimeSettings,
        PortfolioDeliveryRuntimeSettings,
        PortfolioRuntimeSettings,
        RuntimeSettings,
    )
    from asm.ai.vision import VisionClient
    from asm.client_payments.reconciliation import RecoveryPaymentObservation
    from asm.files.storage import ObjectStorage
    from asm.knowledge.embeddings import EmbeddingClient
    from asm.messaging.adapter import ControlledAdapter
    from asm.messaging.database import MessagingDatabase
    from asm.messaging.worker import Worker
    from asm.portfolio.delivery import PrivatePhotoStorage
    from asm.portfolio.storage import PortfolioStorage
    from asm.telegram.client import TelegramClient

tracer = trace.get_tracer("ai-service-manager.foundation")

# Runtime readiness tracks the exact accepted Alembic head independently from the
# frozen historical revision embedded in the tenancy.v1 semantic contract.
DATABASE_SCHEMA_REVISION = "0062"
NATIVE_CONTEXT_PROFILE_SHA256 = "f19e441826c524c7b647ea8ecb6d9baa989152d7a5a5dd5daa05b32954ff1b4a"
NATIVE_PROFILE_BODY_SHA256 = "dfd107c4332f5420e26610bd049a5724c493a8ea12e84e1cde95673770af00b9"


def schema_failure(stage: str, error: Exception) -> None:
    """Only source-owned stage and exception class, never values/SQL/credentials."""
    print(
        json.dumps(
            {
                "component": "schema-admission",
                "event": "refused",
                "stage": stage,
                "error_type": type(error).__name__,
            }
        ),
        flush=True,
    )


async def native_schema_readiness(connection: AsyncConnection) -> None:
    """Pin the verifier itself before consulting its closed full-catalog result.

    The separate operator additionally compares every definition against clean
    approved source. Runtime images contain the accepted migrations, not Git or
    the host's process/Console approval and drain attestation.
    """
    row = (
        (
            await connection.execute(
                text("""
                SELECT p.prosrc AS body, p.proowner::regrole::text AS owner,
                    p.prosecdef, p.provolatile::text, p.proisstrict, p.proconfig,
                    l.lanname, p.prokind::text, p.pronargs,
                    p.prorettype::regtype::text AS result,
                    has_function_privilege('asm_runtime',p.oid,'EXECUTE') AS runtime,
                    EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner)))
                        WHERE grantee=0) AS public
                FROM pg_proc p JOIN pg_language l ON l.oid=p.prolang
                WHERE p.oid=to_regprocedure('platform.cancelled_appointment_reminder_schema_profile()')
            """)
            )
        )
        .mappings()
        .one()
    )
    if hashlib.sha256(row["body"].encode()).hexdigest() != NATIVE_PROFILE_BODY_SHA256 or tuple(
        row[k]
        for k in (
            "owner",
            "prosecdef",
            "provolatile",
            "proisstrict",
            "proconfig",
            "lanname",
            "prokind",
            "pronargs",
            "result",
            "runtime",
            "public",
        )
    ) != (
        "asm_migrator",
        True,
        "s",
        False,
        ["search_path=pg_catalog, pg_temp"],
        "sql",
        "f",
        0,
        "jsonb",
        False,
        False,
    ):
        schema_failure("VERIFIER_BODY_OR_SECURITY", RuntimeError())
        raise RuntimeError("Native database profile mismatch")
    # The capability remains private to the migrator. Its pinned SQL body is a
    # catalog-only SELECT, readable/executable by runtime without EXECUTE grants.
    await connection.execute(text("SET LOCAL search_path=pg_catalog,pg_temp"))
    declared = (await connection.execute(text(row["body"]))).scalar_one()
    if (
        declared
        != {
            "schema_revision": DATABASE_SCHEMA_REVISION,
            "valid": True,
            "profile_sha256": NATIVE_CONTEXT_PROFILE_SHA256,
        }
        or type(declared.get("valid")) is not bool
    ):
        schema_failure("DECLARED_PROFILE_OR_FULL_PIN", RuntimeError())
        raise RuntimeError("Native database profile mismatch")


class Settings(AuthSettings):
    model_config = SettingsConfigDict(env_prefix="ASM_", extra="ignore", hide_input_in_errors=True)
    # This synthetic authentication slice is not deployable outside LOCAL/TEST.
    environment: Literal["LOCAL", "TEST"]
    database_url: SecretStr
    yookassa_issue_links: bool = True

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except ArgumentError:
            raise ValueError("Invalid database URL") from None
        if url.drivername != "postgresql+psycopg" or not url.host or not url.database:
            raise ValueError("An explicit postgresql+psycopg connection is required")
        if url.username != "asm_runtime":
            raise ValueError("API/Worker/Scheduler must use the runtime identity")
        return value


class Database(Protocol):
    async def check(self) -> None: ...
    async def close(self) -> None: ...


class RuntimeDatabase:
    def __init__(self, settings: Settings, pool_size: int = 5) -> None:
        self.engine = create_async_engine(
            settings.database_url.get_secret_value(),
            pool_size=pool_size,
            max_overflow=0,
            pool_timeout=3,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
            hide_parameters=True,
        )
        self.tenancy = TenantDatabase(self.engine)

    async def check(self) -> None:
        try:
            await self._check()
        except Exception as error:
            schema_failure("RUNTIME_READINESS", error)
            raise

    async def _check(self) -> None:
        with tracer.start_as_current_span("database.readiness"):
            async with asyncio.timeout(3), self.engine.connect() as connection:
                role = (
                    (
                        await connection.execute(
                            text("""
                    SELECT rolname, rolsuper, rolbypassrls, rolinherit,
                        rolcreaterole, rolcreatedb, rolreplication,
                        current_user <> session_user AS assumed_role,
                        EXISTS(SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid) AS membership,
                        EXISTS(SELECT 1 FROM pg_database WHERE datdba=pg_roles.oid) AS owns_database,
                        EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                            WHERE n.nspname IN ('app','platform') AND c.relowner=pg_roles.oid) AS owns_relation,
                        has_schema_privilege(current_user, 'app', 'CREATE') AS app_ddl,
                        has_schema_privilege(current_user, 'platform', 'CREATE') AS platform_ddl
                    FROM pg_roles WHERE rolname = current_user
                """)
                        )
                    )
                    .mappings()
                    .one()
                )
                if role["rolname"] != "asm_runtime" or any(
                    role[key]
                    for key in (
                        "rolsuper",
                        "rolbypassrls",
                        "rolinherit",
                        "rolcreaterole",
                        "rolcreatedb",
                        "rolreplication",
                        "assumed_role",
                        "membership",
                        "owns_database",
                        "owns_relation",
                        "app_ddl",
                        "platform_ddl",
                    )
                ):
                    raise RuntimeError("Unsafe runtime database role")
                version = (
                    await connection.execute(
                        text("SELECT version_num FROM platform.alembic_version")
                    )
                ).scalar_one()
                extension = (
                    await connection.execute(
                        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                    )
                ).scalar_one()
                server = (await connection.execute(text("SHOW server_version_num"))).scalar_one()
                if (
                    version != DATABASE_SCHEMA_REVISION
                    or extension != "0.8.6"
                    or int(server) // 10000 != 18
                ):
                    raise RuntimeError("Database capability/schema mismatch")
                await native_schema_readiness(connection)

    async def close(self) -> None:
        await self.engine.dispose()


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: Literal["ok", "unavailable"]
    component: Literal["api", "database"]


class SystemInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    application: Literal["ai-service-manager"] = "ai-service-manager"
    version: str = __version__
    milestone: Literal["M0"] = "M0"
    business_features_enabled: Literal[False] = False


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    *,
    telegram: "TelegramClient | None" = None,
    object_storage: "ObjectStorage | None" = None,
    knowledge_embeddings: "EmbeddingClient | None" = None,
    portfolio_storage: "PortfolioStorage | None" = None,
    portfolio_vision: "VisionClient | None" = None,
    portfolio_embeddings: "EmbeddingClient | None" = None,
    recovery_payments: "RecoveryPaymentObservation | None" = None,
) -> FastAPI:
    from asm.ai.owner_usage_http import install_owner_ai_usage
    from asm.client_payments.http import install_client_payments
    from asm.client_payments.webhook import install_payment_webhook
    from asm.configuration.http import install_configuration
    from asm.conversations.escalation_http import install_escalations
    from asm.conversations.http import install_control
    from asm.conversations.native_context_http import install_native_context
    from asm.files.config import StorageSettings
    from asm.files.storage import S3ObjectStorage
    from asm.fiscalization.http import install_fiscalization
    from asm.intake.http import install_intake
    from asm.knowledge.http import install_knowledge
    from asm.messaging.database import MessagingDatabase
    from asm.messaging.http import install_messaging
    from asm.ops.http import install_ops
    from asm.portfolio.http import install_portfolio
    from asm.portfolio.service import PortfolioService
    from asm.scheduling.http import install_scheduling
    from asm.service_requests.http import install_service_requests
    from asm.telegram.adapter import TelegramRefresher
    from asm.telegram.client import TelegramClient
    from asm.telegram.config import TelegramSettings
    from asm.telegram.database import TelegramIngress
    from asm.telegram.webhook import install_webhook

    config = settings if settings is not None else Settings()
    db = database if database is not None else RuntimeDatabase(config)

    auth_store = AuthStore(config.database_url.get_secret_value())
    auth = AuthService(auth_store, db.tenancy if isinstance(db, RuntimeDatabase) else None, config)

    telegram_settings = TelegramSettings(ASM_ENVIRONMENT=config.environment)
    telegram_client = telegram or (
        TelegramClient(telegram_settings) if telegram_settings.enabled else None
    )
    storage = object_storage
    if isinstance(db, RuntimeDatabase) and storage is None:
        storage_settings = StorageSettings()
        if storage_settings.environment != config.environment:
            raise RuntimeError("Storage environment mismatch")
        storage = S3ObjectStorage(storage_settings)

    portfolio = PortfolioService(
        auth,
        portfolio_storage
        if portfolio_storage is not None
        else storage
        if isinstance(storage, S3ObjectStorage)
        else None,
        vision=portfolio_vision,
        embeddings=portfolio_embeddings,
        environment=config.environment,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            if isinstance(db, RuntimeDatabase):
                # Same exact source/schema boundary as Worker/Scheduler, before
                # ASGI admits business requests. Health stubs remain unit-only.
                await db.check()
            yield
        finally:
            await portfolio.close()
            if telegram_client is not None:
                await telegram_client.aclose()
            if isinstance(storage, S3ObjectStorage):
                await storage.close()
            await auth_store.close()
            await db.close()

    app = FastAPI(title="AI Service Manager", version=__version__, lifespan=lifespan)

    @app.get("/health/live", response_model=Health)
    async def live() -> Health:
        return Health(status="ok", component="api")

    @app.get("/health/ready", response_model=Health, responses={503: {"model": Health}})
    async def ready() -> Health | JSONResponse:
        try:
            await db.check()
        except (SQLAlchemyError, TimeoutError, RuntimeError):
            return JSONResponse(
                status_code=503, content={"status": "unavailable", "component": "database"}
            )
        return Health(status="ok", component="database")

    @app.get("/api/v1/system", response_model=SystemInfo)
    async def system() -> SystemInfo:
        return SystemInfo()

    app.state.auth_service = auth
    auth_limiter = install_auth(app, auth, config)
    install_ops(app, auth, config, auth_limiter, recovery_payments=recovery_payments)
    install_billing(app, auth, config)
    install_configuration(app, auth, config)
    install_owner_ai_usage(app, auth, config)
    install_intake(app, auth, config)
    install_service_requests(app, auth, config)
    install_scheduling(app, auth, config)
    install_client_payments(app, auth, config)
    install_fiscalization(app, auth, config)
    install_payment_webhook(
        app,
        MessagingDatabase(db.engine, environment=config.environment)
        if config.environment == "TEST" and isinstance(db, RuntimeDatabase)
        else None,
    )
    install_knowledge(app, auth, config, embeddings=knowledge_embeddings)
    app.state.portfolio_service = portfolio
    install_portfolio(app, portfolio, config)
    install_messaging(
        app,
        auth,
        config,
        environment=config.environment,
        storage=storage,
        telegram=TelegramRefresher(telegram_client) if telegram_client is not None else None,
    )
    install_control(app, auth, config)
    install_native_context(app, auth, config)
    install_escalations(app, auth, config)
    install_webhook(
        app,
        telegram_settings,
        TelegramIngress(MessagingDatabase(db.engine), telegram_settings.bot_id)
        if telegram_settings.enabled and isinstance(db, RuntimeDatabase)
        else None,
    )
    return app


def create_worker(
    database: "MessagingDatabase",
    adapter: "ControlledAdapter",
    *,
    environment: str,
    ai_config: "AnyGatewayConfig | None" = None,
    model: "Callable[[], FakeAdapter] | None" = None,
    ai_telegram: "TelegramClient | None" = None,
    ai_embeddings: "EmbeddingClient | None" = None,
    portfolio_settings: "PortfolioRuntimeSettings | None" = None,
    portfolio_delivery_settings: "PortfolioDeliveryRuntimeSettings | None" = None,
    intake_settings: "IntakeRuntimeSettings | None" = None,
    portfolio_storage: "PrivatePhotoStorage | None" = None,
    ai_vision: "VisionClient | None" = None,
    provider_settings: "RuntimeSettings | None" = None,
    provider_key_file: Path | None = None,
    provider_transport: "AsyncBaseTransport | None" = None,
) -> "Worker":
    """Explicit synthetic application entry. Default composition has AI disabled."""
    from asm.ai.provider_runtime import ProviderRuntime
    from asm.ai.runtime import (
        IntakeSyntheticRuntime,
        PortfolioDeliverySyntheticRuntime,
        PortfolioSyntheticRuntime,
        SyntheticRuntime,
    )
    from asm.ai.turn_vision import TurnVision
    from asm.ai.vision import VisionClient
    from asm.messaging.errors import Code, MessagingError
    from asm.messaging.worker import Worker
    from asm.portfolio.delivery import PortfolioDelivery

    if ai_vision is not None and (intake_settings is None or type(ai_vision) is not VisionClient):
        raise MessagingError(Code.INVALID_INPUT)
    if provider_settings is not None:
        if (
            portfolio_settings is not None
            or portfolio_delivery_settings is not None
            or intake_settings is not None
            or portfolio_storage is not None
            or ai_embeddings is not None
            or ai_config is not None
            or model is not None
            or provider_key_file is None
            or ai_telegram is None
        ):
            raise MessagingError(Code.INVALID_INPUT)
        return Worker(
            database,
            adapter,
            telegram=ai_telegram,
            ai=ProviderRuntime(
                database,
                provider_settings,
                environment=environment,
                key_file=provider_key_file,
                telegram=ai_telegram,
                transport=provider_transport,
            ),
        )
    if provider_key_file is not None or provider_transport is not None:
        raise MessagingError(Code.INVALID_INPUT)
    if intake_settings is not None:
        if (
            portfolio_settings is not None
            or portfolio_delivery_settings is not None
            or ai_config is not None
            or model is None
            or portfolio_storage is None
        ):
            raise MessagingError(Code.INVALID_INPUT)
        return Worker(
            database,
            adapter,
            ai=IntakeSyntheticRuntime(
                database,
                intake_settings,
                model,
                environment=environment,
                telegram=ai_telegram,
                embeddings=ai_embeddings,
                turn_vision=TurnVision(database, portfolio_storage, ai_vision)
                if ai_vision is not None
                else None,
            ),
            portfolio_delivery=PortfolioDelivery(database, portfolio_storage),
        )
    if portfolio_delivery_settings is not None:
        if (
            portfolio_settings is not None
            or ai_config is not None
            or model is None
            or portfolio_storage is None
        ):
            raise MessagingError(Code.INVALID_INPUT)
        return Worker(
            database,
            adapter,
            ai=PortfolioDeliverySyntheticRuntime(
                database,
                portfolio_delivery_settings,
                model,
                environment=environment,
                telegram=ai_telegram,
                embeddings=ai_embeddings,
            ),
            portfolio_delivery=PortfolioDelivery(database, portfolio_storage),
        )
    if portfolio_storage is not None:
        raise MessagingError(Code.INVALID_INPUT)
    if portfolio_settings is not None:
        if ai_config is not None or model is None:
            raise MessagingError(Code.INVALID_INPUT)
        return Worker(
            database,
            adapter,
            ai=PortfolioSyntheticRuntime(
                database,
                portfolio_settings,
                model,
                environment=environment,
                telegram=ai_telegram,
                embeddings=ai_embeddings,
            ),
        )
    if ai_config is None and ai_embeddings is not None:
        raise MessagingError(Code.INVALID_INPUT)
    if (ai_config is None) != (model is None) or (ai_config is None and ai_telegram is not None):
        raise MessagingError(Code.INVALID_INPUT)
    ai = None
    if ai_config is not None and model is not None:
        ai = SyntheticRuntime(
            database,
            ai_config,
            model,
            environment=environment,
            telegram=ai_telegram,
            embeddings=ai_embeddings,
        )
    return Worker(database, adapter, ai=ai)


async def serve(
    role: Literal["worker", "scheduler"],
    *,
    synthetic: "Callable[[MessagingDatabase], SyntheticRuntime] | None" = None,
) -> None:
    from asm.client_payments.checkout import Checkout
    from asm.client_payments.reconciliation import PaymentReconciliation
    from asm.client_payments.yookassa import YooKassa, read_test_shops
    from asm.files.config import StorageSettings
    from asm.files.database import FileDatabase
    from asm.files.provider import ChannelImageProvider, ControlledImageProvider
    from asm.files.storage import S3ObjectStorage
    from asm.files.transfer import CleanupSweep, FetchTransfer
    from asm.messaging.adapter import ControlledAdapter
    from asm.messaging.database import MessagingDatabase
    from asm.messaging.worker import run
    from asm.portfolio.storage import PortfolioCleanupSweep
    from asm.telegram.client import TelegramClient
    from asm.telegram.config import TelegramSettings

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    settings = Settings()
    db = RuntimeDatabase(settings)
    storage = None
    files = None
    telegram = None
    checkout = None
    reconciliation = None
    yookassa = None
    try:
        from asm.ai.provider_runtime import ProviderRuntime
        from asm.ai.runtime_settings import load_settings

        provider_settings = None
        config_path = os.environ.get("ASM_POLZA_RUNTIME_CONFIG") if role == "worker" else None
        key_path = os.environ.get("ASM_POLZA_RUNTIME_KEY_FILE") if role == "worker" else None
        if (config_path is None) != (key_path is None) or (
            config_path is not None and synthetic is not None
        ):
            raise RuntimeError("RUNTIME_CONFIG_INVALID")
        if config_path is not None:
            provider_settings = load_settings(Path(config_path))
        telegram_settings = TelegramSettings(ASM_ENVIRONMENT=settings.environment)
        telegram = (
            TelegramClient(telegram_settings, provider_runtime=provider_settings)
            if telegram_settings.enabled
            else None
        )
        await db.check()
        kernel = MessagingDatabase(db.engine, environment=settings.environment)
        ai: SyntheticRuntime | ProviderRuntime | None = (
            synthetic(kernel) if synthetic is not None else None
        )
        if provider_settings is not None:
            if telegram is None or key_path is None:
                raise RuntimeError("RUNTIME_CONFIG_INVALID")
            ai = ProviderRuntime(
                kernel,
                provider_settings,
                environment=settings.environment,
                key_file=Path(key_path),
                telegram=telegram,
            )
        shop_config = os.environ.get("ASM_YOOKASSA_TEST_CONFIG") if role == "worker" else None
        if shop_config is not None:
            shops = read_test_shops(Path(shop_config))
            yookassa = YooKassa(environment=settings.environment)
            checkout = Checkout(kernel, yookassa)
            await checkout.register(shops)
            # Claims check saved TEST bindings for reconciliation after a provider outage.
            reconciliation = PaymentReconciliation(
                kernel, yookassa, {shop.scope: shop for shop in shops}
            )
        storage_settings = StorageSettings()
        if storage_settings.environment != settings.environment:
            raise RuntimeError("Storage environment mismatch")
        storage = S3ObjectStorage(storage_settings)
        file_db = FileDatabase(kernel)
        files = FetchTransfer(
            file_db,
            kernel,
            ChannelImageProvider(
                ControlledImageProvider(environment=settings.environment), telegram
            ),
            storage,
        )
        print(
            json.dumps(
                {"component": role, "event": "started", "mode": "controlled", "jobs_enabled": True}
            ),
            flush=True,
        )
        await run(
            role,
            kernel,
            ControlledAdapter(environment=settings.environment),
            stop,
            files=files,
            cleanup=CleanupSweep(file_db, storage),
            portfolio_cleanup=PortfolioCleanupSweep(kernel, storage),
            telegram=telegram,
            ai=ai,
            checkout=checkout if settings.yookassa_issue_links else None,
            reconciliation=reconciliation,
            fiscal_receipts=settings.environment in {"LOCAL", "TEST"},
        )
    finally:
        if yookassa is not None:
            await yookassa.aclose()
        if telegram is not None:
            await telegram.aclose()
        if files is not None:
            await files.close()
        if storage is not None:
            await storage.close()
        await db.close()
        print(json.dumps({"component": role, "event": "stopped"}), flush=True)
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.remove_signal_handler(sig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["worker", "scheduler"])
    args = parser.parse_args()
    asyncio.run(serve(args.role))


if __name__ == "__main__":
    main()
