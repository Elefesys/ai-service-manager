"""Owner commands and the narrow, audited Platform Support projection."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Request
from pydantic import Field, StringConstraints, ValidationError

from asm.auth.config import AuthSettings
from asm.auth.crypto import normalize_login, token_verifier
from asm.auth.http import mutation_token, required_cookie
from asm.auth.models import AuthCode, AuthError, EmptyRequest, ErrorResponse, StrictModel
from asm.auth.store import AuthStore
from asm.billing.validation import PositiveDecimal
from asm.configuration.http import body_as, command_key, command_schema, no_options
from asm.ops.auth import ops_verifier
from asm.ops.repository import call_ops

Scope = Literal["REQUEST_REVISION_READ"]


class SupportGrantCommand(StrictModel):
    operator_id: UUID
    scope: Scope
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    ttl_minutes: Annotated[int, Field(strict=True, ge=1, le=60)]


class SupportStaff(StrictModel):
    id: UUID
    login: str


class OwnerSupportGrant(StrictModel):
    id: UUID
    request_id: UUID
    operator_id: UUID
    operator_login: str | None
    scope: Scope
    reason: str
    issued_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    status: Literal["ACTIVE", "EXPIRED", "REVOKED", "ROLE_INACTIVE"]


class OwnerSupportGrants(StrictModel):
    items: list[OwnerSupportGrant]


class OpsSupportGrant(StrictModel):
    id: UUID
    business_id: UUID
    request_id: UUID
    expires_at: datetime


class OpsSupportGrants(StrictModel):
    items: list[OpsSupportGrant]


class SupportRequestRevision(StrictModel):
    request_id: UUID
    state: Literal["DRAFT"]
    revision: PositiveDecimal


def projection[M: StrictModel](model: type[M], result: object) -> M:
    try:
        return model.model_validate(result)
    except ValidationError:
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None


def owner_scope(token: str, workspace: UUID, business: UUID, subject: UUID) -> dict[str, object]:
    return {
        "hash": token_verifier(token),
        "workspace": workspace,
        "business": business,
        "subject": subject,
    }


def install_owner_support_access(app: FastAPI, store: AuthStore, settings: AuthSettings) -> None:
    router = APIRouter(
        prefix="/api/v1/workspaces/{workspace_id}/businesses/{business_id}"
        "/service-requests/{request_id}/support-access",
        tags=["owner-support-access"],
        responses={status: {"model": ErrorResponse} for status in (401, 403, 404, 409, 422, 503)},
    )

    @router.get("")
    async def owner_grants(
        request: Request, workspace_id: UUID, business_id: UUID, request_id: UUID
    ) -> OwnerSupportGrants:
        no_options(request)
        params = owner_scope(
            required_cookie(request, settings), workspace_id, business_id, request_id
        )
        rows = await call_ops(
            store,
            "SELECT platform.support_access_owner_list(:hash,:workspace,:business,:subject)",
            **params,
        )
        return projection(OwnerSupportGrants, {"items": rows})

    @router.get("/staff")
    async def owner_staff(
        request: Request,
        workspace_id: UUID,
        business_id: UUID,
        request_id: UUID,
        login: Annotated[str, Query(min_length=3, max_length=72)],
    ) -> SupportStaff | None:
        if (
            list(request.query_params.keys()) != ["login"]
            or len(request.query_params.multi_items()) != 1
        ):
            raise AuthError(AuthCode.INVALID_REQUEST, 422)
        params = owner_scope(
            required_cookie(request, settings), workspace_id, business_id, request_id
        )
        row = await call_ops(
            store,
            "SELECT platform.support_access_staff(:hash,:workspace,:business,:subject,:login)",
            **params,
            login=normalize_login(login),
        )
        return projection(SupportStaff, row) if row is not None else None

    @router.post("", openapi_extra=command_schema(SupportGrantCommand))
    async def owner_issue(
        request: Request, workspace_id: UUID, business_id: UUID, request_id: UUID
    ) -> OwnerSupportGrant:
        key = command_key(request)
        params = owner_scope(
            mutation_token(request, settings), workspace_id, business_id, request_id
        )
        command = await body_as(request, SupportGrantCommand)
        row = await call_ops(
            store,
            "SELECT platform.support_access_issue(:hash,:workspace,:business,:subject,:operator,:reason,:minutes,:key)",
            **params,
            operator=command.operator_id,
            reason=command.reason,
            minutes=command.ttl_minutes,
            key=key,
        )
        return projection(OwnerSupportGrant, row)

    @router.post("/{grant_id}/revoke")
    async def owner_revoke(
        request: Request,
        body: EmptyRequest,
        workspace_id: UUID,
        business_id: UUID,
        request_id: UUID,
        grant_id: UUID,
    ) -> OwnerSupportGrant:
        no_options(request)
        params = owner_scope(
            mutation_token(request, settings), workspace_id, business_id, request_id
        )
        row = await call_ops(
            store,
            "SELECT platform.support_access_revoke(:hash,:workspace,:business,:subject,:grant)",
            **params,
            grant=grant_id,
        )
        return projection(OwnerSupportGrant, row)

    app.include_router(router)


def install_ops_support_access(
    router: APIRouter, store: AuthStore, read_token: Callable[[Request], Awaitable[str]]
) -> None:
    @router.get("/workspaces/{workspace_id}/support-access")
    async def ops_grants(request: Request, workspace_id: UUID) -> OpsSupportGrants:
        no_options(request)
        rows = await call_ops(
            store,
            "SELECT platform.support_access_ops_list(:hash,:workspace)",
            hash=ops_verifier(await read_token(request)),
            workspace=workspace_id,
        )
        return projection(OpsSupportGrants, {"items": rows})

    @router.get(
        "/workspaces/{workspace_id}/businesses/{business_id}"
        "/service-requests/{request_id}/support-access/{grant_id}"
    )
    async def ops_read(
        request: Request, workspace_id: UUID, business_id: UUID, request_id: UUID, grant_id: UUID
    ) -> SupportRequestRevision:
        no_options(request)
        row = await call_ops(
            store,
            "SELECT platform.support_access_read(:hash,:workspace,:business,:subject,:grant)",
            hash=ops_verifier(await read_token(request)),
            workspace=workspace_id,
            business=business_id,
            subject=request_id,
            grant=grant_id,
        )
        # Denied reads return no projection. The audit must commit before HTTP rejects them.
        if row is None:
            raise AuthError(AuthCode.ACCESS_DENIED, 403)
        return projection(SupportRequestRevision, row)
