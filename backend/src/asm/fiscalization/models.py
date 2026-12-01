"""Closed owner Console contract for the synthetic receipt route."""

import hashlib
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from asm.billing.validation import CanonicalUUID, Timestamp
from asm.client_payments.http import HoldReferences
from asm.configuration.models import ConfigurationModel
from asm.scheduling.service import SelectedSession

FiscalGateReason = Literal["FISCAL_REQUISITE_REQUIRED", "FISCAL_PROFILE_ERROR"]
FiscalAction = Literal["WAIT", "FAIL", "REGISTER", "DELIVER", "SERVICE_PERFORMED"]
FiscalErrorCode = Literal[
    "TEST_PROCEDURE_FAILED",
    "HISTORICAL_PROFILE_UNKNOWN",
    "HISTORICAL_OPERATION_TIME_UNKNOWN",
    "FISCAL_PROFILE_ERROR",
]


class FiscalReceipt(ConfigurationModel):
    id: CanonicalUUID
    kind: Literal["PREPAYMENT", "REFUND", "OFFSET", "CORRECTION"]
    status: Literal["REQUIRED", "WAITING", "FAILED", "REGISTERED", "DELIVERED", "REVIEW"]
    amount_minor: Annotated[int, Field(ge=1, le=9007199254740991)]
    currency: Literal["RUB"]
    profile_version_id: CanonicalUUID | None
    responsible_id: CanonicalUUID | None
    due_at: Timestamp | None
    overdue: bool
    requires_delivery: bool
    source_movement_id: CanonicalUUID
    related_movement_id: CanonicalUUID | None
    related_receipt_id: CanonicalUUID | None
    registered_by: CanonicalUUID | None
    registered_at: Timestamp | None
    delivered_by: CanonicalUUID | None
    delivered_at: Timestamp | None
    error_code: FiscalErrorCode | None
    can_record_service: bool


class FiscalReceipts(ConfigurationModel):
    items: list[FiscalReceipt]
    live_ready: Literal[False]
    checkout_block_reason: FiscalGateReason | None
    refund_block_reason: FiscalGateReason | None


class FiscalTaskScope(SelectedSession):
    hold_id: CanonicalUUID
    allocation_id: CanonicalUUID


class FiscalReceiptTask(FiscalReceipt):
    scope: FiscalTaskScope


class FiscalReceiptTaskQuery(ConfigurationModel):
    cursor: CanonicalUUID | None = None


class FiscalReceiptTasks(ConfigurationModel):
    items: Annotated[list[FiscalReceiptTask], Field(max_length=50)]
    next_cursor: CanonicalUUID | None


class FiscalOwnerCommand(HoldReferences):
    action: FiscalAction
    evidence_token: Annotated[str, Field(pattern=r"^test_[A-Za-z0-9_-]{32,64}$")] | None = Field(
        default=None, repr=False, json_schema_extra={"writeOnly": True}
    )
    error_code: Literal["TEST_PROCEDURE_FAILED"] | None = None

    @model_validator(mode="after")
    def exact_action_payload(self) -> Self:
        required = {
            "REGISTER": {"evidence_token"},
            "DELIVER": {"evidence_token"},
            "FAIL": {"error_code"},
        }.get(self.action, set())
        supplied = self.model_fields_set & {"evidence_token", "error_code"}
        if supplied != required or any(getattr(self, name) is None for name in supplied):
            raise ValueError("Invalid fiscal command payload")
        return self

    def protected_payload(self) -> dict[str, object]:
        if self.evidence_token is not None:
            return {
                "evidence_digest": hashlib.sha256(self.evidence_token.encode("ascii")).hexdigest()
            }
        if self.error_code is not None:
            return {"error_code": self.error_code}
        return {}


class FiscalCommandResult(ConfigurationModel):
    id: CanonicalUUID


class FiscalConflictDetail(ConfigurationModel):
    code: Literal["EVIDENCE_MISMATCH", "STALE_STATE", "IDEMPOTENCY_KEY_CONFLICT"]


class FiscalConflictResponse(ConfigurationModel):
    error: FiscalConflictDetail
