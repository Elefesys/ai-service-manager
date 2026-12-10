"""Allowlisted incident metadata for platform operators."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, ValidationError

from asm.auth.models import AuthCode, AuthError, StrictModel
from asm.auth.store import AuthStore
from asm.ops.auth import ops_verifier
from asm.ops.repository import call_ops

_Code = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
_Action = Literal["retry", "replay", "resync"]


class OpsAIObservation(StrictModel):
    run_id: UUID
    status: Literal["IN_PROGRESS", "SELECTED"]
    selected_at: datetime | None
    provider_outcome: Literal["OUTPUT", "TOOLS", "REFUSAL", "TRUNCATED", "ERROR", "UNKNOWN"] | None
    provider_observed_at: datetime | None
    tool_reads: int = Field(ge=0, le=1)


class OpsPaymentObservation(StrictModel):
    business_id: UUID
    attempt_id: UUID | None
    attempt_status: (
        Literal["QUEUED", "UNKNOWN", "WAITING", "READY", "NO_LINK", "CANCELED", "BLOCKED"] | None
    )
    provider_status: Literal["pending", "canceled", "succeeded", "waiting_for_capture"] | None
    observed_at: datetime | None


class OpsIncident(StrictModel):
    kind: Literal["job", "event", "payment"]
    id: UUID
    state: _Code
    reason_code: _Code
    occurred_at: datetime
    correlation_id: UUID | None
    version: str = Field(min_length=1, max_length=64)
    action: _Action | None
    blocked_reason: _Code | None
    subject_id: UUID | None
    job_kind: _Code | None
    external_started_at: datetime | None
    delivery_status: Literal["PENDING", "DISPATCHING", "SENT", "FAILED", "UNKNOWN"] | None
    ai: OpsAIObservation | None
    payment: OpsPaymentObservation | None


class OpsDiagnostics(StrictModel):
    as_of: datetime
    permissions: list[_Action] = Field(max_length=3)
    items: list[OpsIncident] = Field(max_length=70)


async def workspace_diagnostics(store: AuthStore, token: str, workspace_id: UUID) -> OpsDiagnostics:
    result = await call_ops(
        store,
        "SELECT platform.ops_recovery_diagnostics(:hash, :workspace)",
        hash=ops_verifier(token),
        workspace=workspace_id,
    )
    try:
        return OpsDiagnostics.model_validate(result)
    except ValidationError:
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None
