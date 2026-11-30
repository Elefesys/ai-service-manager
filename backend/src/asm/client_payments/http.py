"""Owner Console access to accepted prepayments and payment reconciliation."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Request, Response
from pydantic import Field, ValidationError, field_validator

from asm.auth.config import AuthSettings
from asm.auth.http import mutation_token, required_cookie
from asm.auth.service import AuthService
from asm.billing.validation import CanonicalUUID, PositiveDecimal, Timestamp
from asm.client_payments.yookassa import checkout_url
from asm.configuration.http import body_as, command_key, command_schema
from asm.configuration.models import ConfigurationModel, PriceMinor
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


ReconciliationReview = Annotated[
    UnboundPaymentReview | PaidHoldReview, Field(discriminator="reason")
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


def install_client_payments(app: FastAPI, auth: AuthService, settings: AuthSettings) -> None:
    business_router = APIRouter(
        prefix="/api/v1/workspaces/{workspace_id}/businesses/{business_id}",
        tags=["client-payments"],
    )
    router = APIRouter(
        prefix="/intake/conversations/{conversation_id}/service-requests/{request_id}/sessions/{session_id}"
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

    business_router.include_router(router)
    app.include_router(business_router)
