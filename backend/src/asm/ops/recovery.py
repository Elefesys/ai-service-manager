"""Stable receipts for the narrow Platform Ops recovery commands."""

import json
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, ValidationError

from asm.auth.models import AuthCode, AuthError, StrictModel
from asm.auth.store import AuthStore
from asm.messaging.results import PaymentReconciliationClaim
from asm.ops.auth import ops_verifier
from asm.ops.repository import call_ops

if TYPE_CHECKING:
    from asm.client_payments.reconciliation import RecoveryPaymentObservation

RecoveryAction = Literal["retry", "replay", "resync"]
RecoveryStatus = Literal["ACCEPTED", "COMPLETED", "DENIED", "UNKNOWN", "IN_PROGRESS"]
ResultCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]{1,80}$")]


class RecoveryRequest(StrictModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    version: Annotated[str, StringConstraints(min_length=1, max_length=96)]


class RecoveryDomainIds(StrictModel):
    conversation_id: UUID | None = None
    quote_id: UUID | None = None
    acceptance_id: UUID | None = None
    order_id: UUID | None = None
    session_id: UUID | None = None


class RecoveryReceipt(StrictModel):
    id: UUID | None
    action: RecoveryAction
    target_id: UUID
    status: RecoveryStatus
    reason_code: ResultCode
    correlation_id: UUID
    submitted_at: AwareDatetime
    result_id: UUID | None = None
    job_id: UUID | None = None
    outbox_id: UUID | None = None
    inbox_id: UUID | None = None
    message_id: UUID | None = None
    domain_correlation_id: UUID | None = None
    event_result: ResultCode | None = None
    domain_ids: RecoveryDomainIds | None = None


class _RecoveryAdmission(RecoveryReceipt):
    claim: PaymentReconciliationClaim | None = Field(default=None, exclude=True, repr=False)
    lease_until: AwareDatetime | None = Field(default=None, exclude=True, repr=False)


def _admission(row: object) -> _RecoveryAdmission:
    try:
        return _RecoveryAdmission.model_validate(row)
    except ValidationError:
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None


async def execute_recovery(
    store: AuthStore,
    token: str,
    workspace_id: UUID,
    action: RecoveryAction,
    target_id: UUID,
    body: RecoveryRequest,
    key: UUID,
    payments: "RecoveryPaymentObservation | None",
) -> RecoveryReceipt:
    verifier = ops_verifier(token)
    shops = payments.configured_shops if payments is not None and action == "resync" else []
    admission = _admission(
        await call_ops(
            store,
            """SELECT platform.ops_recovery_command(
                :hash,:ws,:action,:target,:version,:reason,:key,CAST(:shops AS jsonb))""",
            hash=verifier,
            ws=workspace_id,
            action=action,
            target=target_id,
            version=body.version,
            reason=body.reason,
            key=key,
            shops=json.dumps(shops),
        )
    )
    claim = admission.claim
    if claim is not None:
        if (
            payments is None
            or action != "resync"
            or admission.id is None
            or admission.status != "IN_PROGRESS"
            or claim.kind != "PAYMENT"
            or claim.id != target_id
            or claim.workspace_id != workspace_id
        ):
            raise AuthError(AuthCode.UNAVAILABLE, 503)
        # The admission transaction has committed before an external observation.
        observation = await payments.observe(claim)
        try:
            evidence = json.dumps(observation, allow_nan=False) if observation is not None else None
        except (TypeError, ValueError):
            evidence = None
        admission = _admission(
            await call_ops(
                store,
                """SELECT platform.ops_recovery_finish(
                    :hash,:ws,:receipt,:lease,CAST(:observation AS jsonb))""",
                hash=verifier,
                ws=workspace_id,
                receipt=admission.id,
                lease=claim.lease_token,
                observation=evidence,
            )
        )
    if admission.reason_code == "ACCESS_DENIED":
        # SQL has committed the refusal before the HTTP response is constructed.
        raise AuthError(AuthCode.ACCESS_DENIED, 403)
    return RecoveryReceipt.model_validate(admission.model_dump())
