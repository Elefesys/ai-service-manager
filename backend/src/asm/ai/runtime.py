"""Explicit LOCAL/TEST composition. No provider key, probe CLI or live transport."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy.exc import SQLAlchemyError

from asm.ai.contracts import AnyGatewayConfig
from asm.ai.database import AIDatabase, runtime_config
from asm.ai.fake import FakeAdapter
from asm.ai.gateway import ModelAdapter
from asm.ai.runtime_contracts import RuntimeStop
from asm.ai.runtime_settings import (
    IntakeRuntimeSettings,
    PortfolioDeliveryRuntimeSettings,
    PortfolioRuntimeSettings,
)
from asm.knowledge.embeddings import EmbeddingClient
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.messaging.results import AIJobClaim, JobClaim
from asm.telegram.client import TelegramClient

if TYPE_CHECKING:
    from asm.ai.turn_vision import TurnVision


class RuntimeExecution:
    config: AnyGatewayConfig
    database: AIDatabase
    telegram: TelegramClient | None

    def new_adapter(self) -> ModelAdapter:
        raise NotImplementedError

    async def execute(self, claim: AIJobClaim) -> None:
        try:
            adapter = self.new_adapter()
            if adapter.capabilities.route != self.config.route:
                raise MessagingError(Code.NOT_ALLOWED)
            async with asyncio.timeout(self.config.limits.duration_seconds):
                try:
                    result = await self.database.execute(
                        claim,
                        self.config,
                        adapter,
                        deadline=datetime.now(UTC)
                        + timedelta(seconds=self.config.limits.duration_seconds),
                        telegram=self.telegram,
                    )
                except SQLAlchemyError:
                    try:
                        await self.database.replay(claim, self.config)
                        return
                    except MessagingError as error:
                        if error.code != Code.STALE_CLAIM:
                            raise
                    # A missing receipt after a lost ACK permits only STOP.
                    await self.stop(claim)
                    return
            if not isinstance(result, RuntimeStop):
                return
        except asyncio.CancelledError as cancelled:
            try:
                await self.stop(claim)
            finally:
                # A second cancellation or failed STOP cannot replace the
                # original cancellation with successful completion.
                raise cancelled
        except Exception:
            # A bounded synthetic model failure terminalizes this job. It must
            # not cancel the independent inbound/manual worker task.
            pass
        await self.stop(claim)

    async def stop(self, claim: AIJobClaim) -> None:
        # The reservation already prevents regeneration. If this bounded attempt
        # fails, finite lease recovery owns terminalization; never retry a model.
        try:
            async with asyncio.timeout(2):
                await self.database._command(claim, "STOP")
        except (MessagingError, SQLAlchemyError, TimeoutError):
            pass


class SyntheticRuntime(RuntimeExecution):
    """One durable AI lane alongside the ordinary inbound/manual worker.

    The factory returns a new bounded fake model per job; it is never a recovery
    mechanism. PostgreSQL reserves calls and refuses regeneration after restart.
    """

    def __init__(
        self,
        database: MessagingDatabase,
        config: AnyGatewayConfig,
        model: Callable[[], FakeAdapter],
        *,
        environment: str,
        telegram: TelegramClient | None = None,
        embeddings: EmbeddingClient | None = None,
    ) -> None:
        self.config = runtime_config(config)
        self.database = AIDatabase(
            database, environment=environment, delivery=True, embeddings=embeddings
        )
        if telegram is not None and (
            type(telegram) is not TelegramClient or not telegram.synthetic_ai
        ):
            raise MessagingError(Code.NOT_ALLOWED)
        self.model = model
        self.telegram = telegram

    async def enqueue(self, claim: JobClaim) -> None:
        try:
            await self.database.messaging.enqueue_ai(claim)
        except SQLAlchemyError:
            # Exact source-claim replay, with no controlled consumer execution.
            await self.database.messaging.enqueue_ai(claim)

    def new_adapter(self) -> ModelAdapter:
        adapter = self.model()
        if not isinstance(adapter, FakeAdapter):
            raise MessagingError(Code.NOT_ALLOWED)
        return adapter


class PortfolioSyntheticRuntime(RuntimeExecution):
    """Explicit new TEST admission. No key, real chat adapter or image send."""

    def __init__(
        self,
        database: MessagingDatabase,
        settings: PortfolioRuntimeSettings,
        model: Callable[[], FakeAdapter],
        *,
        environment: str,
        telegram: TelegramClient | None = None,
        embeddings: EmbeddingClient | None = None,
    ):
        self.settings = PortfolioRuntimeSettings.model_validate(settings)
        self.settings.current()
        if (
            environment != "TEST"
            or telegram is not None
            and (type(telegram) is not TelegramClient or not telegram.synthetic_ai)
        ):
            raise MessagingError(Code.NOT_ALLOWED)
        self.config = self.settings.config
        self.database = AIDatabase(
            database,
            environment=environment,
            delivery=True,
            embeddings=embeddings,
            portfolio_session_id=self.settings.session_id,
        )
        self.model, self.telegram = model, telegram

    async def enqueue(self, claim: JobClaim) -> None:
        self.settings.current()
        try:
            await self.database.messaging.enqueue_ai(claim)
        except SQLAlchemyError:
            await self.database.messaging.enqueue_ai(claim)

    def new_adapter(self) -> ModelAdapter:
        self.settings.current()
        adapter = self.model()
        if not isinstance(adapter, FakeAdapter):
            raise MessagingError(Code.NOT_ALLOWED)
        return adapter


class PortfolioDeliverySyntheticRuntime(RuntimeExecution):
    """Explicit new TEST admission. One guarded photo effect; no key or real chat adapter."""

    def __init__(
        self,
        database: MessagingDatabase,
        settings: PortfolioDeliveryRuntimeSettings,
        model: Callable[[], FakeAdapter],
        *,
        environment: str,
        telegram: TelegramClient | None = None,
        embeddings: EmbeddingClient | None = None,
    ):
        self.settings = PortfolioDeliveryRuntimeSettings.model_validate(settings)
        self.settings.current()
        if (
            environment != "TEST"
            or telegram is not None
            and (type(telegram) is not TelegramClient or not telegram.synthetic_ai)
        ):
            raise MessagingError(Code.NOT_ALLOWED)
        self.config = self.settings.config
        self.database = AIDatabase(
            database,
            environment=environment,
            delivery=True,
            embeddings=embeddings,
            portfolio_session_id=self.settings.session_id,
            portfolio_delivery=True,
        )
        self.model, self.telegram = model, telegram

    async def enqueue(self, claim: JobClaim) -> None:
        self.settings.current()
        try:
            await self.database.messaging.enqueue_ai(claim)
        except SQLAlchemyError:
            await self.database.messaging.enqueue_ai(claim)

    def new_adapter(self) -> ModelAdapter:
        self.settings.current()
        adapter = self.model()
        if not isinstance(adapter, FakeAdapter):
            raise MessagingError(Code.NOT_ALLOWED)
        return adapter


class IntakeSyntheticRuntime(RuntimeExecution):
    """Explicit new TEST admission. One guarded photo effect; no key or real chat adapter."""

    def __init__(
        self,
        database: MessagingDatabase,
        settings: IntakeRuntimeSettings,
        model: Callable[[], FakeAdapter],
        *,
        environment: str,
        telegram: TelegramClient | None = None,
        embeddings: EmbeddingClient | None = None,
        turn_vision: "TurnVision | None" = None,
    ):
        self.settings = IntakeRuntimeSettings.model_validate(settings)
        self.settings.current()
        if (
            environment != "TEST"
            or telegram is not None
            and (type(telegram) is not TelegramClient or not telegram.synthetic_ai)
        ):
            raise MessagingError(Code.NOT_ALLOWED)
        self.config = self.settings.config
        self.database = AIDatabase(
            database,
            environment=environment,
            delivery=True,
            embeddings=embeddings,
            portfolio_session_id=self.settings.session_id,
            portfolio_delivery=True,
            intake=True,
            turn_vision=turn_vision,
        )
        self.model, self.telegram = model, telegram

    async def enqueue(self, claim: JobClaim) -> None:
        self.settings.current()
        try:
            await self.database.messaging.enqueue_ai(claim)
        except SQLAlchemyError:
            await self.database.messaging.enqueue_ai(claim)

    def new_adapter(self) -> ModelAdapter:
        self.settings.current()
        adapter = self.model()
        if not isinstance(adapter, FakeAdapter):
            raise MessagingError(Code.NOT_ALLOWED)
        return adapter
