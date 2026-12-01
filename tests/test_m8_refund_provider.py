"""YooKassa refund request fencing and authenticated, complete list validation."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from asm.client_payments.yookassa import RefundRejection, YooKassa
from asm.messaging.results import RefundClaim, RefundSend
from m8_payment_checkout_fixtures import SHOP


@pytest.mark.parametrize("bad_page", [None, "repeat-cursor", "foreign-payment", "duplicate-id"])
async def test_refund_listing_is_complete_and_scoped(bad_page):
    calls = []

    async def wire(request):
        assert request.method == "GET" and request.url.path == "/v3/refunds"
        assert request.url.params["payment_id"] == "paid-1"
        cursor = request.url.params.get("cursor")
        calls.append(cursor)
        item = {
            "id": "refund-1" if cursor is None or bad_page == "duplicate-id" else "refund-2",
            "payment_id": "other" if cursor and bad_page == "foreign-payment" else "paid-1",
            "amount": {"value": "50.00", "currency": "RUB"},
            "status": "succeeded",
        }
        return httpx.Response(
            200,
            json={"type": "list", "items": [item]}
            | (
                {"next_cursor": "opaque+page&2"}
                if cursor is None or bad_page == "repeat-cursor"
                else {}
            ),
        )

    provider = YooKassa(environment="TEST", transport=httpx.MockTransport(wire))
    try:
        observations = await provider.refunds_for_payment(SHOP, "paid-1")
        assert calls == [None, "opaque+page&2"]
        if bad_page is not None:
            assert observations is None
        else:
            assert observations is not None
            assert [row["id"] for row in observations] == ["refund-1", "refund-2"]
    finally:
        await provider.aclose()


@pytest.mark.parametrize(
    ("status", "error", "expected_rejection"),
    [
        pytest.param(200, None, None, id="succeeded"),
        pytest.param(
            400,
            {"type": "error", "code": "invalid_request"},
            RefundRejection.INVALID_REQUEST,
            id="confirmed-rejection",
        ),
        pytest.param(400, {"code": "invalid_request"}, None, id="malformed-rejection"),
        pytest.param(400, {"type": "error", "code": "forbidden"}, None, id="other-error"),
        pytest.param(500, {"type": "error", "code": "invalid_request"}, None, id="ambiguous-500"),
        pytest.param(200, {"type": "error", "code": "invalid_request"}, None, id="wrong-status"),
    ],
)
async def test_refund_emits_only_admitted_immutable_request(status, error, expected_rejection):
    claim = RefundClaim(
        id=uuid4(),
        lease_token=uuid4(),
        workspace_id=SHOP.workspace_id,
        business_id=SHOP.business_id,
        shop_id=SHOP.shop_id,
        payment_id="paid-1",
        amount_minor=30_000,
        provider_id=None,
        first_request_at=None,
    )
    body = json.dumps(
        {
            "payment_id": "paid-1",
            "amount": {"value": "300.00", "currency": "RUB"},
            "metadata": {"asm_refund_id": str(claim.id)},
        },
    )
    permit = RefundSend(
        idempotence_key=uuid4(),
        request_body=body,
        request_sha256=hashlib.sha256(body.encode()).hexdigest(),
        send_before=datetime.now(UTC) + timedelta(seconds=10),
    )
    calls = 0

    async def wire(request):
        nonlocal calls
        calls += 1
        assert request.method == "POST" and request.url.path == "/v3/refunds"
        assert request.content == body.encode() and request.headers["Idempotence-Key"] == str(
            permit.idempotence_key
        )
        return httpx.Response(
            status,
            json=error
            if error is not None
            else json.loads(body)
            | {
                "id": "refund-2",
                "status": "succeeded",
                "first_post_succeeded_at": "2000-01-01T00:00:00Z",
            },
        )

    provider = YooKassa(environment="TEST", transport=httpx.MockTransport(wire))
    try:
        assert (
            await provider.refund(
                SHOP, claim, permit.model_copy(update={"request_sha256": "0" * 64})
            )
            is None
        )
        assert (
            await provider.refund(
                SHOP, claim, permit.model_copy(update={"send_before": datetime.now(UTC)})
            )
            is None
        )
        mismatched = claim.model_copy(update={"payment_id": "other"})
        assert await provider.refund(SHOP, mismatched, permit) is None
        assert calls == 0
        sent_at = datetime.now(UTC)
        result = await provider.refund(SHOP, claim, permit)
        received_at = datetime.now(UTC)
        assert calls == 1
        if error is None:
            expected = {
                "id": "refund-2",
                "payment_id": "paid-1",
                "status": "succeeded",
                "refund_intent_id": str(claim.id),
                "amount_minor": 30_000,
                "currency": "RUB",
            }
            assert isinstance(result, dict)
            confirmed_at = result["first_post_succeeded_at"]
            assert isinstance(confirmed_at, str)
            assert sent_at <= datetime.fromisoformat(confirmed_at) <= received_at
            assert result == expected | {"first_post_succeeded_at": confirmed_at}
            retry = claim.model_copy(update={"first_request_at": sent_at})
            assert await provider.refund(SHOP, retry, permit) == expected
            assert calls == 2
        else:
            assert result is expected_rejection
    finally:
        await provider.aclose()
