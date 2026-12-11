"""Analyse a current inbound reference under the AI generation job's authority."""

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from asm.ai.vision import VisionClient, VisionPreprocessor, unavailable
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.portfolio.errors import PortfolioError
from asm.portfolio.models import VisionReservation
from asm.portfolio.repository import decoded

if TYPE_CHECKING:
    from asm.ai.runtime_contracts import PreparedIntakeRun
    from asm.messaging.results import JobClaim
    from asm.portfolio.delivery import PrivatePhotoStorage


class TurnVision:
    def __init__(
        self, database: MessagingDatabase, storage: "PrivatePhotoStorage", client: VisionClient
    ) -> None:
        self.database = database
        self.storage = storage
        self.client = client
        self.preprocessor = VisionPreprocessor()

    async def close(self) -> None:
        await self.preprocessor.close()

    async def _command(
        self,
        claim: "JobClaim",
        run: "PreparedIntakeRun",
        operation: Literal["RESERVE", "DISPATCH", "APPLY"],
        analysis: UUID | None = None,
        ticket: UUID | None = None,
    ) -> Any:
        async with self.database.admit_job(claim.job_id, claim.claim_token) as unit:
            return await unit.turn_vision(operation, run.run_id, analysis, ticket)

    async def analyse(self, claim: "JobClaim", run: "PreparedIntakeRun") -> bool:
        pin = run.media_pin
        if not self.client.enabled or pin.availability != "READY" or pin.analysis_id is not None:
            return False

        raw = await self._command(claim, run, "RESERVE")
        if raw is None:  # The current photo belongs to another turn.
            return False
        reservation = decoded(VisionReservation, raw)
        if reservation.status == "REPLAY":
            # A reservation without an applied result cannot authorize a second POST.
            raise MessagingError(Code.AI_INCOMPLETE)
        if (
            reservation.media_pin != pin
            or str(reservation.workspace_id) != str(run.binding.workspace_id)
            or str(reservation.business_id) != str(run.binding.business_id)
            or reservation.ticket is None
            or reservation.storage_key is None
            or reservation.manifest is None
        ):
            raise MessagingError(Code.AI_STALE)

        analysis, ticket = reservation.analysis_id, reservation.ticket
        dispatched = False
        try:
            async with asyncio.timeout((reservation.deadline - datetime.now(UTC)).total_seconds()):
                original = await self.storage.get(reservation.storage_key)
                image = await self.preprocessor.prepare(original, reservation.manifest)
                # The DB admits dispatch once, after checking the source and authority.
                await self._command(claim, run, "DISPATCH", analysis, ticket)
                dispatched = True
                outcome = await self.client.complete(image, deadline=reservation.deadline)
        except asyncio.CancelledError:
            try:
                async with asyncio.timeout(1):
                    await self.database.complete_vision(
                        analysis, ticket, unavailable("CANCELLED", unknown=dispatched)
                    )
            except (
                asyncio.CancelledError,
                MessagingError,
                PortfolioError,
                SQLAlchemyError,
                TimeoutError,
            ):
                pass
            raise
        except (MessagingError, KeyError, OSError, TimeoutError, ValueError) as error:
            code = (
                "TIMEOUT"
                if isinstance(error, TimeoutError)
                else "SOURCE_STALE"
                if isinstance(error, MessagingError)
                else "INVALID_IMAGE"
            )
            await self.database.complete_vision(
                analysis, ticket, unavailable(code, unknown=dispatched)
            )
            raise

        completed = await self.database.complete_vision(analysis, ticket, outcome)
        if completed["state"] != "SUCCESS":
            raise MessagingError(Code.AI_INCOMPLETE)
        await self._command(claim, run, "APPLY", analysis, ticket)
        return True
