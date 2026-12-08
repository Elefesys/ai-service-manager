"""Read the selected Business's AI usage through the existing session boundary."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Query, Request
from pydantic import ValidationError

from asm.ai.owner_usage import OwnerAIUsage
from asm.auth.config import AuthSettings
from asm.auth.http import required_cookie
from asm.auth.models import AuthCode, AuthError, ErrorResponse
from asm.auth.service import AuthService
from asm.billing.validation import CanonicalUUID, timestamp
from asm.service_requests.errors import ServiceRequestCode, ServiceRequestError

_PERIOD_TIMESTAMP = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]{1,6})?(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])$"
)


def install_owner_ai_usage(app: FastAPI, auth: AuthService, settings: AuthSettings) -> None:
    @app.get(
        "/api/v1/workspaces/{workspace_id}/businesses/{business_id}/ai-usage",
        tags=["owner-ai-usage"],
        response_model=OwnerAIUsage,
        responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422, 503)},
        description=(
            "Read stored PostgreSQL facts for the selected active Business as Workspace OWNER. "
            "Completed observations and unverified attempts use their completion time. Unfinished "
            "attempts with a reservation use their reservation time. Both use [from, to). "
            "Dialogue coverage uses stored output, tool, refusal and truncation results. Vision "
            "and embedding coverage uses stored success, provider request identifiers, confirmed "
            "costs or validated response token counts. Cost totals describe provider usage."
        ),
    )
    async def owner_ai_usage(
        request: Request,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        from_: Annotated[
            str,
            Query(
                alias="from",
                pattern=_PERIOD_TIMESTAMP,
                description="Inclusive timestamp with a timezone offset.",
                json_schema_extra={"format": "date-time"},
            ),
        ],
        to: Annotated[
            str,
            Query(
                pattern=_PERIOD_TIMESTAMP,
                description="Exclusive timestamp with a timezone offset.",
                json_schema_extra={"format": "date-time"},
            ),
        ],
    ) -> OwnerAIUsage:
        token = required_cookie(request, settings)
        if len(request.query_params.multi_items()) != 2:
            raise AuthError(AuthCode.INVALID_REQUEST, 422)
        try:
            start = datetime.fromisoformat(from_).astimezone(UTC)
            end = datetime.fromisoformat(to).astimezone(UTC)
        except (ValueError, OverflowError):
            raise AuthError(AuthCode.INVALID_REQUEST, 422) from None
        if start >= end:
            raise AuthError(AuthCode.INVALID_REQUEST, 422)

        async with auth.workspace(token, UUID(workspace_id)) as unit:
            projection = await unit.owner_ai_usage(UUID(business_id), start, end)
            try:
                usage = OwnerAIUsage.model_validate(projection)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None
            if (usage.workspace_id, usage.business_id, usage.period.from_, usage.period.to) != (
                workspace_id,
                business_id,
                timestamp(start),
                timestamp(end),
            ):
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE)
            return usage
