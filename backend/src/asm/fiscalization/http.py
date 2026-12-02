"""Owner-scoped fiscal reads and idempotent evidence commands."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from asm.auth.config import AuthSettings
from asm.auth.http import mutation_token, required_cookie
from asm.auth.service import AuthService
from asm.billing.validation import CanonicalUUID
from asm.client_payments.http import HoldReferences
from asm.configuration.http import body_as, command_key, command_schema
from asm.configuration.models import ConfigurationModel
from asm.fiscalization.database import FiscalEvidenceMismatch
from asm.fiscalization.models import (
    FiscalCommandResult,
    FiscalConflictResponse,
    FiscalOwnerCommand,
    FiscalReceipts,
    FiscalReceiptTaskQuery,
    FiscalReceiptTasks,
)
from asm.scheduling.http import check_query, selected_session
from asm.service_requests.errors import ServiceRequestCode, ServiceRequestError


def _validated[T: ConfigurationModel](model: type[T], raw: object) -> T:
    try:
        return model.model_validate(raw)
    except ValidationError:
        raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None


def install_fiscalization(app: FastAPI, auth: AuthService, settings: AuthSettings) -> None:
    businesses = APIRouter(
        prefix="/api/v1/workspaces/{workspace_id}/businesses/{business_id}",
        tags=["fiscalization"],
    )
    sessions = APIRouter(
        prefix="/intake/conversations/{conversation_id}/service-requests/{request_id}/sessions/{session_id}"
    )

    @app.exception_handler(FiscalEvidenceMismatch)
    async def evidence_mismatch(_request: Request, _error: FiscalEvidenceMismatch) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": "EVIDENCE_MISMATCH"}},
            status_code=409,
            headers={"Cache-Control": "no-store"},
        )

    @businesses.get("/fiscal-receipt-tasks", response_model=FiscalReceiptTasks)
    async def read_fiscal_receipt_tasks(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        query: Annotated[FiscalReceiptTaskQuery, Query()],
    ) -> FiscalReceiptTasks:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        cursor = UUID(query.cursor) if query.cursor is not None else None
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.fiscal_receipt_tasks_owner(UUID(business_id), cursor)
            return _validated(FiscalReceiptTasks, raw)

    @sessions.get("/fiscal-receipts", response_model=FiscalReceipts)
    async def read_fiscal_receipts(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
        query: Annotated[HoldReferences, Query()],
    ) -> FiscalReceipts:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, query
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.fiscal_receipts_owner(
                selection.model_dump(mode="json"), UUID(query.hold_id)
            )
            return _validated(FiscalReceipts, raw)

    @sessions.post(
        "/fiscal-receipts/{receipt_id}",
        response_model=FiscalCommandResult,
        openapi_extra=command_schema(FiscalOwnerCommand),
        responses={409: {"model": FiscalConflictResponse}},
        description=(
            "Record a synthetic receipt action under current owner authority. "
            "REGISTER and DELIVER require a protected evidence token. "
            "FAIL requires TEST_PROCEDURE_FAILED. SERVICE_PERFORMED records an applicable offset."
        ),
    )
    async def perform_fiscal_receipt_action(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
        receipt_id: CanonicalUUID,
    ) -> FiscalCommandResult:
        token = mutation_token(request, settings)
        key = command_key(request)
        body = await body_as(request, FiscalOwnerCommand)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, body
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.fiscal_receipt_owner_command(
                selection.model_dump(mode="json"),
                UUID(body.hold_id),
                UUID(receipt_id),
                key,
                body.action,
                body.protected_payload(),
            )
            return _validated(FiscalCommandResult, raw)

    businesses.include_router(sessions)
    app.include_router(businesses)
