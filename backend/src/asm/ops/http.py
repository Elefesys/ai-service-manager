from typing import TYPE_CHECKING, Annotated, Any
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Query, Request, Response

from asm.auth.config import AuthSettings
from asm.auth.crypto import RateLimiter, normalize_login
from asm.auth.http import mutation_token, session_cookie, set_cookie
from asm.auth.models import (
    AuthCode,
    AuthError,
    BootstrapResponse,
    EmptyRequest,
    ErrorResponse,
    LoginRequest,
)
from asm.auth.service import AuthService
from asm.ops import service
from asm.ops.auth import OpsAuth
from asm.ops.diagnostics import OpsDiagnostics, workspace_diagnostics
from asm.ops.models import OpsBootstrapResponse, OpsWorkspaces, WorkspaceHealth
from asm.ops.recovery import RecoveryAction, RecoveryReceipt, RecoveryRequest, execute_recovery
from asm.ops.support_access import install_ops_support_access, install_owner_support_access

if TYPE_CHECKING:
    from asm.client_payments.reconciliation import RecoveryPaymentObservation


def install_ops(
    app: FastAPI,
    auth: AuthService,
    settings: AuthSettings,
    limiter: RateLimiter,
    *,
    recovery_payments: "RecoveryPaymentObservation | None" = None,
) -> None:
    ops_auth = OpsAuth(auth)
    cookie_name = "__Host-asm_ops_session" if settings.auth_secure else "asm_ops_session_local"
    errors: dict[int | str, dict[str, Any]] = {
        status: {"model": ErrorResponse} for status in (401, 403, 404, 413, 415, 422, 429, 500, 503)
    }
    router = APIRouter(prefix="/api/v1/ops", tags=["platform-ops"], responses=errors)

    def ops_cookie(request: Request) -> str | None:
        return session_cookie(request, settings, required=False, cookie_name=cookie_name)

    async def read_token(request: Request) -> str:
        token = ops_cookie(request)
        business = session_cookie(request, settings, required=False) if token is None else None
        return await ops_auth.require_ops_cookie(token, business)

    @router.post("/auth/bootstrap")
    async def ops_bootstrap(
        request: Request, body: EmptyRequest, response: Response
    ) -> OpsBootstrapResponse:
        if request.headers.getlist("x-csrf-bootstrap") != ["1"]:
            raise AuthError(AuthCode.CSRF_REJECTED, 403)
        result, fresh = await ops_auth.bootstrap(ops_cookie(request))
        if fresh is not None:
            set_cookie(response, fresh, result.expires_at, settings, cookie_name=cookie_name)
        return result

    @router.post("/auth/login")
    async def ops_login(
        request: Request, body: LoginRequest, response: Response
    ) -> BootstrapResponse:
        token = mutation_token(request, settings, cookie_name=cookie_name)
        normalized = normalize_login(body.login)
        limiter.consume("login:" + normalized, settings.auth_login_limit)
        result, fresh = await ops_auth.login(token, normalized, body.password.get_secret_value())
        set_cookie(response, fresh, result.expires_at, settings, cookie_name=cookie_name)
        return result

    @router.get("/auth/session")
    async def ops_session(request: Request) -> BootstrapResponse:
        return await ops_auth.current(await read_token(request))

    @router.post("/auth/logout", status_code=204)
    async def ops_logout(request: Request, body: EmptyRequest) -> Response:
        await ops_auth.logout(mutation_token(request, settings, cookie_name=cookie_name))
        response = Response(status_code=204)
        response.delete_cookie(
            cookie_name, path="/", secure=settings.auth_secure, httponly=True, samesite="lax"
        )
        return response

    @router.get("/workspaces")
    async def ops_workspaces(
        request: Request, q: Annotated[str, Query(max_length=80)] = "", after: UUID | None = None
    ) -> OpsWorkspaces:
        token = await read_token(request)
        if set(request.query_params) - {"q", "after"} or len(request.query_params) != len(
            request.query_params.multi_items()
        ):
            raise AuthError(AuthCode.INVALID_REQUEST, 422)
        return await service.workspaces(auth.store, token, q, after)

    @router.get("/workspaces/{workspace_id}/health")
    async def ops_workspace_health(request: Request, workspace_id: UUID) -> WorkspaceHealth:
        return await service.workspace_health(auth.store, await read_token(request), workspace_id)

    @router.get("/workspaces/{workspace_id}/diagnostics")
    async def ops_workspace_diagnostics(
        request: Request, workspace_id: UUID, job_id: UUID | None = None
    ) -> OpsDiagnostics:
        return await workspace_diagnostics(
            auth.store, await read_token(request), workspace_id, job_id
        )

    @router.post(
        "/workspaces/{workspace_id}/recovery/{action}/{target_id}",
        responses={409: {"model": ErrorResponse}},
    )
    async def ops_recovery_command(
        request: Request,
        workspace_id: UUID,
        action: RecoveryAction,
        target_id: UUID,
        body: RecoveryRequest,
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> RecoveryReceipt:
        await read_token(request)
        token = mutation_token(request, settings, cookie_name=cookie_name)
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise AuthError(AuthCode.INVALID_REQUEST, 422)
        return await execute_recovery(
            auth.store, token, workspace_id, action, target_id, body, key, recovery_payments
        )

    install_ops_support_access(router, auth.store, read_token)
    app.include_router(router)
    install_owner_support_access(app, auth.store, settings)
