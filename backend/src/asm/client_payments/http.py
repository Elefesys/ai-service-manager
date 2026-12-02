"""Owner Console access to accepted prepayments and payment reconciliation."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field, ValidationError, field_validator

from asm.auth.config import AuthSettings
from asm.auth.http import mutation_token, required_cookie
from asm.auth.service import AuthService
from asm.billing.validation import CanonicalUUID, PositiveDecimal, Timestamp
from asm.client_payments.errors import PaymentConflict, PaymentConflictCode
from asm.client_payments.yookassa import checkout_url
from asm.configuration.http import body_as, command_key, command_schema
from asm.configuration.models import ConfigurationModel, Nonblank, PriceMinor
from asm.intake.models import Digest
from asm.scheduling.http import SessionReferences, check_query, selected_session
from asm.scheduling.service import SelectedSession
from asm.service_requests.approvals import ProvisionalPriceRange
from asm.service_requests.errors import ServiceRequestCode, ServiceRequestError


class HoldReferences(SessionReferences):
    hold_id: CanonicalUUID


PaymentTotal = Annotated[int, Field(ge=0, le=9007199254740991)]
PaymentReview = Literal[
    "GET_UNAVAILABLE",
    "ID_MISMATCH",
    "MERCHANT_MISMATCH",
    "MODE_MISMATCH",
    "CURRENCY_MISMATCH",
    "AMOUNT_MISMATCH",
    "UNBOUND_PAYMENT",
    "BINDING_CONFLICT",
    "UNCONFIRMED_PAYMENT",
    "UNKNOWN_PAYMENT",
    "PAYMENT_UNVERIFIED",
    "REFUND_MISMATCH",
    "INVALID_OBJECT",
    "OVERPAYMENT",
    "TOTAL_OUT_OF_RANGE",
]


class PaymentObligation(ConfigurationModel):
    id: CanonicalUUID
    status: Literal["UNPAID", "CHECKING", "PAID", "REVIEW"]
    quote_version: PositiveDecimal
    terms_sha256: Digest
    deposit_terms_version: CanonicalUUID
    acceptance_id: CanonicalUUID
    currency: Literal["RUB"]
    price_minor: PriceMinor | None
    price_range: ProvisionalPriceRange | None
    mode: Literal["FIXED_DEPOSIT", "PERCENT_DEPOSIT", "FULL_PREPAYMENT"]
    amount_minor: PriceMinor
    percent: Annotated[int, Field(ge=1, le=100)] | None
    rounding_version: Literal["HALF_UP_V1"] | None
    received_minor: PaymentTotal
    credited_minor: PaymentTotal
    overpaid_minor: PaymentTotal
    refunded_minor: PaymentTotal
    payment_review: PaymentReview | None


class HoldPaymentObligation(ConfigurationModel):
    hold_id: CanonicalUUID
    allocation_id: CanonicalUUID
    expires_at: Timestamp
    hold_status: Literal["HELD", "EXPIRED", "RELEASED", "CONFIRMED"]
    requires_prepayment: bool
    obligation: PaymentObligation | None


class PaymentReviewQuery(ConfigurationModel):
    cursor: CanonicalUUID | None = None


class UnboundPaymentReview(ConfigurationModel):
    id: CanonicalUUID
    amount_minor: Annotated[int, Field(ge=1, le=9999999999999)]
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    reason: Literal["UNBOUND_PAYMENT"]


class PaidHoldReview(ConfigurationModel):
    id: CanonicalUUID
    amount_minor: Annotated[
        int, Field(ge=1, le=9007199254740991, description="Verified amount received for the hold")
    ]
    overpaid_minor: PaymentTotal
    currency: Literal["RUB"]
    reason: Literal["PAID_HOLD_NOT_CONFIRMED"]
    booking_issue: Literal[
        "HOLD_EXPIRED", "HOLD_RELEASED", "AGREEMENT_CHANGED", "CALENDAR_CONFLICT"
    ]
    hold_id: CanonicalUUID
    visit_start: Timestamp
    timezone: str


class PaymentReviewScope(SelectedSession):
    hold_id: CanonicalUUID
    allocation_id: CanonicalUUID


class LinkedPaymentReview(ConfigurationModel):
    id: CanonicalUUID
    amount_minor: Annotated[int, Field(ge=1, le=9007199254740991)]
    currency: Literal["RUB"]
    scope: PaymentReviewScope


class OverpaymentReview(LinkedPaymentReview):
    reason: Literal["OVERPAYMENT"]
    overpaid_minor: Annotated[int, Field(ge=1, le=9007199254740991)]


class UnknownRefundReview(LinkedPaymentReview):
    reason: Literal["REFUND_UNKNOWN"]


ReconciliationReview = Annotated[
    UnboundPaymentReview | PaidHoldReview | OverpaymentReview | UnknownRefundReview,
    Field(discriminator="reason"),
]


class PaymentReconciliationReviews(ConfigurationModel):
    items: Annotated[list[ReconciliationReview], Field(max_length=50)]
    next_cursor: CanonicalUUID | None


class CheckoutReferences(HoldReferences):
    replace_attempt_id: CanonicalUUID | None = None


class PaymentCheckout(ConfigurationModel):
    id: CanonicalUUID
    obligation_id: CanonicalUUID
    hold_id: CanonicalUUID
    expires_at: Timestamp
    status: Literal["QUEUED", "UNKNOWN", "WAITING", "READY", "NO_LINK", "CANCELED", "BLOCKED"]
    reason: (
        Literal[
            "CARD_MINIMUM",
            "STORE_UNAVAILABLE",
            "HOLD_INACTIVE",
            "CONTEXT_CHANGED",
            "CHANNEL_RIGHTS_UNAVAILABLE",
            "PROVIDER_UNKNOWN",
            "IDEMPOTENCE_EXPIRED",
        ]
        | None
    )
    delivery: Literal["PENDING", "DISPATCHING", "SENT", "FAILED", "UNKNOWN"] | None


class HoldCheckout(ConfigurationModel):
    checkout: PaymentCheckout | None


class OpenCheckout(HoldCheckout):
    confirmation_url: str | None = Field(repr=False)

    @field_validator("confirmation_url")
    @classmethod
    def validated_url(cls, value: str | None) -> str | None:
        if value is not None and checkout_url(value) is None:
            raise ValueError("Invalid checkout origin")
        return value


PaymentMethod = Literal["CASH", "TRANSFER"]


class PaymentActivityEntry(ConfigurationModel):
    id: CanonicalUUID
    kind: Literal["PAYMENT", "CORRECTION", "REFUND"]
    source: Literal["MANUAL", "YOOKASSA"]
    method: PaymentMethod | None
    amount_minor: Annotated[int, Field(ge=-9007199254740991, le=9007199254740991)]
    actor_id: CanonicalUUID | None
    recorded_at: Timestamp
    reason: Nonblank | None
    payment_id: CanonicalUUID | None
    status: Literal["RECORDED", "PENDING", "UNKNOWN", "SUCCEEDED", "REJECTED"]
    refunded_minor: PaymentTotal | None
    reserved_minor: PaymentTotal | None
    available_minor: PaymentTotal | None


class PaymentActivity(ConfigurationModel):
    online_payment_uncertain: bool
    entries: list[PaymentActivityEntry]


class PaymentCommand(HoldReferences):
    amount_minor: PriceMinor
    reason: Annotated[Nonblank, Field(min_length=1, max_length=300)]

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        return value.strip()


class ManualPaymentReceipt(PaymentCommand):
    method: PaymentMethod
    acknowledge_online_risk: bool


class ManualPaymentCorrection(PaymentCommand):
    payment_id: CanonicalUUID


class PaymentRefund(PaymentCommand):
    payment_id: CanonicalUUID
    confirm_offline: bool


class PaymentCommandResult(ConfigurationModel):
    id: CanonicalUUID


class PaymentConflictDetail(ConfigurationModel):
    code: PaymentConflictCode | Literal["STALE_STATE", "IDEMPOTENCY_KEY_CONFLICT"]


class PaymentConflictResponse(ConfigurationModel):
    error: PaymentConflictDetail


def install_client_payments(app: FastAPI, auth: AuthService, settings: AuthSettings) -> None:
    business_router = APIRouter(
        prefix="/api/v1/workspaces/{workspace_id}/businesses/{business_id}",
        tags=["client-payments"],
    )
    router = APIRouter(
        prefix="/intake/conversations/{conversation_id}/service-requests/{request_id}/sessions/{session_id}"
    )
    command_conflict: dict[int | str, dict[str, Any]] = {409: {"model": PaymentConflictResponse}}

    @app.exception_handler(PaymentConflict)
    async def payment_conflict(_request: Request, error: PaymentConflict) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": error.code.value}},
            status_code=409,
            headers={"Cache-Control": "no-store"},
        )

    @business_router.get(
        "/payment-reconciliation-reviews", response_model=PaymentReconciliationReviews
    )
    async def read_payment_reconciliation_reviews(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        query: Annotated[PaymentReviewQuery, Query()],
    ) -> PaymentReconciliationReviews:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        cursor = UUID(query.cursor) if query.cursor is not None else None
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.payment_reconciliation_reviews_owner(UUID(business_id), cursor)
            try:
                return PaymentReconciliationReviews.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    async def load(
        token: str,
        selection: SelectedSession,
        hold_id: str,
        key: str | None,
    ) -> HoldPaymentObligation:
        async with auth.workspace(token, UUID(selection.workspace_id)) as unit:
            raw = await unit.payment_obligation_owner(
                selection.model_dump(mode="json"), UUID(hold_id), key
            )
            try:
                return HoldPaymentObligation.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    @router.get("/payment-obligation", response_model=HoldPaymentObligation)
    async def read_payment_obligation(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
        query: Annotated[HoldReferences, Query()],
    ) -> HoldPaymentObligation:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, query
        )
        return await load(token, selection, query.hold_id, None)

    @router.post(
        "/payment-obligation",
        response_model=HoldPaymentObligation,
        openapi_extra=command_schema(HoldReferences),
        responses={
            409: {
                "description": "Expired or released hold, conflicting key, or clarification required"
            },
        },
        description=(
            "Open the agreed prepayment obligation for an active hold. "
            "Replay returns the original obligation and the current hold status."
        ),
    )
    async def open_payment_obligation(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
    ) -> HoldPaymentObligation:
        token = mutation_token(request, settings)
        key = command_key(request)
        references = await body_as(request, HoldReferences)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, references
        )
        return await load(token, selection, references.hold_id, key)

    @router.get("/payment-checkout", response_model=HoldCheckout)
    async def read_payment_checkout(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
        query: Annotated[HoldReferences, Query()],
    ) -> HoldCheckout:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, query
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.payment_checkout_owner(
                selection.model_dump(mode="json"), UUID(query.hold_id), None, None
            )
            try:
                return HoldCheckout.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    @router.post(
        "/payment-checkout",
        response_model=OpenCheckout,
        openapi_extra=command_schema(CheckoutReferences),
        responses={
            409: {"description": "Stale hold, conflicting key, or unconfirmed cancellation"}
        },
        description="Open or replay the checkout for the selected hold. Replacement requires a verified canceled payment.",
    )
    async def open_payment_checkout(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
    ) -> OpenCheckout:
        token = mutation_token(request, settings)
        key = command_key(request)
        ref = await body_as(request, CheckoutReferences)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, ref
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.payment_checkout_owner(
                selection.model_dump(mode="json"),
                UUID(ref.hold_id),
                key,
                UUID(ref.replace_attempt_id) if ref.replace_attempt_id is not None else None,
            )
            try:
                return OpenCheckout.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    @router.get("/payment-activity", response_model=PaymentActivity)
    async def read_payment_activity(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
        query: Annotated[HoldReferences, Query()],
    ) -> PaymentActivity:
        check_query(request)
        token = required_cookie(request, settings)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, query
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.payment_activity_owner(
                selection.model_dump(mode="json"), UUID(query.hold_id)
            )
            try:
                return PaymentActivity.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    async def execute_owner_command(
        request: Request,
        response: Response,
        workspace_id: str,
        business_id: str,
        conversation_id: str,
        request_id: str,
        session_id: str,
        model: type[PaymentCommand],
        operation: Literal["RECEIPT", "CORRECTION", "REFUND"],
    ) -> PaymentCommandResult:
        token = mutation_token(request, settings)
        key = command_key(request)
        body = await body_as(request, model)
        response.headers["Cache-Control"] = "no-store"
        selection = selected_session(
            workspace_id, business_id, conversation_id, request_id, session_id, body
        )
        async with auth.workspace(token, UUID(workspace_id)) as unit:
            raw = await unit.payment_owner_command(
                selection.model_dump(mode="json"),
                UUID(body.hold_id),
                key,
                operation,
                body.model_dump(mode="json", exclude=set(HoldReferences.model_fields)),
            )
            try:
                return PaymentCommandResult.model_validate(raw)
            except ValidationError:
                raise ServiceRequestError(ServiceRequestCode.UNAVAILABLE) from None

    @router.post(
        "/payment-receipts",
        response_model=PaymentCommandResult,
        openapi_extra=command_schema(ManualPaymentReceipt),
        responses=command_conflict,
        description="Record an offline receipt for the selected hold with current owner authority.",
    )
    async def record_manual_payment(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
    ) -> PaymentCommandResult:
        return await execute_owner_command(
            request,
            response,
            workspace_id,
            business_id,
            conversation_id,
            request_id,
            session_id,
            ManualPaymentReceipt,
            "RECEIPT",
        )

    @router.post(
        "/payment-corrections",
        response_model=PaymentCommandResult,
        openapi_extra=command_schema(ManualPaymentCorrection),
        responses=command_conflict,
        description="Add an audited deduction to the original manual receipt.",
    )
    async def record_payment_correction(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
    ) -> PaymentCommandResult:
        return await execute_owner_command(
            request,
            response,
            workspace_id,
            business_id,
            conversation_id,
            request_id,
            session_id,
            ManualPaymentCorrection,
            "CORRECTION",
        )

    @router.post(
        "/payment-refunds",
        response_model=PaymentCommandResult,
        openapi_extra=command_schema(PaymentRefund),
        responses=command_conflict,
        description="Reserve an online refund or record a confirmed offline refund for the selected receipt.",
    )
    async def request_payment_refund(
        request: Request,
        response: Response,
        workspace_id: CanonicalUUID,
        business_id: CanonicalUUID,
        conversation_id: CanonicalUUID,
        request_id: CanonicalUUID,
        session_id: CanonicalUUID,
    ) -> PaymentCommandResult:
        return await execute_owner_command(
            request,
            response,
            workspace_id,
            business_id,
            conversation_id,
            request_id,
            session_id,
            PaymentRefund,
            "REFUND",
        )

    business_router.include_router(router)
    app.include_router(business_router)
