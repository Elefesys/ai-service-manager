from uuid import UUID

from pydantic import TypeAdapter, ValidationError

from asm.auth.models import AuthCode, AuthError
from asm.auth.store import AuthStore
from asm.ops.auth import ops_verifier
from asm.ops.models import OpsWorkspaceListItem, OpsWorkspaces, WorkspaceHealth
from asm.ops.repository import call_ops

_workspace_rows = TypeAdapter(list[OpsWorkspaceListItem])


async def workspaces(store: AuthStore, token: str, query: str, after: UUID | None) -> OpsWorkspaces:
    result = await call_ops(
        store,
        "SELECT platform.ops_workspaces(:hash,:search,:after)",
        hash=ops_verifier(token),
        search=query.strip(),
        after=after,
    )
    try:
        rows = _workspace_rows.validate_python(result)
        return OpsWorkspaces(items=rows[:50], next_after=rows[49].id if len(rows) == 51 else None)
    except ValidationError:
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None


async def workspace_health(store: AuthStore, token: str, workspace_id: UUID) -> WorkspaceHealth:
    result = await call_ops(
        store,
        "SELECT platform.ops_workspace_health(:hash,:workspace)",
        hash=ops_verifier(token),
        workspace=workspace_id,
    )
    try:
        return WorkspaceHealth.model_validate(result)
    except ValidationError:
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None
