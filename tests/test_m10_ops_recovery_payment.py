"""Check the TEST-only payment observation boundary used by Ops Resync."""

from uuid import uuid4

import httpx
import pytest
from asm.client_payments.reconciliation import RecoveryPaymentObservation
from asm.client_payments.yookassa import TestShop, YooKassa
from asm.messaging.results import PaymentReconciliationClaim


async def test_resync_adapter_gets_only_the_leased_test_payment():
    first = TestShop(uuid4(), uuid4(), "123", "https://asm.test/payment-return", "test_fixture_1")
    other = TestShop(uuid4(), uuid4(), "124", first.return_url, "test_fixture_2")
    calls = []

    def wire(request):
        calls.append((request.method, request.url.path))
        return httpx.Response(
            200,
            json={
                "id": "selected-payment",
                "status": "pending",
                "amount": {"value": "500.00", "currency": "RUB"},
                "test": True,
                "paid": False,
                "recipient": {"account_id": first.shop_id},
                "confirmation": {"confirmation_url": "https://yoomoney.ru/synthetic-private"},
            },
        )

    provider = YooKassa(environment="TEST", transport=httpx.MockTransport(wire))
    try:
        reader = RecoveryPaymentObservation(provider, {other.scope: other, first.scope: first})
        assert {
            (binding["workspace_id"], binding["business_id"], binding["shop_id"])
            for binding in reader.configured_shops
        } == {
            (str(shop.workspace_id), str(shop.business_id), shop.shop_id) for shop in (first, other)
        }
        claim = PaymentReconciliationClaim(
            id=uuid4(),
            lease_token=uuid4(),
            workspace_id=first.workspace_id,
            business_id=first.business_id,
            shop_id=first.shop_id,
            kind="PAYMENT",
            object_id="selected-payment",
        )
        for change in (
            {"workspace_id": other.workspace_id},
            {"business_id": other.business_id},
            {"shop_id": other.shop_id},
            {"kind": "REFUND"},
        ):
            assert await reader.observe(claim.model_copy(update=change)) is None
        assert calls == []

        observed = await reader.observe(claim)
        assert observed is not None
        assert (observed["id"], observed["status"], observed["shop_id"]) == (
            "selected-payment",
            "pending",
            first.shop_id,
        )
        assert "synthetic-private" not in str(observed)
        assert calls == [("GET", "/v3/payments/selected-payment")]
    finally:
        await provider.aclose()


async def test_resync_adapter_requires_the_simulator_and_exact_configured_scope():
    shop = TestShop(uuid4(), uuid4(), "123", "https://asm.test/payment-return", "test_fixture_1")
    without_simulator = YooKassa(environment="TEST")
    simulator = YooKassa(environment="TEST", transport=httpx.MockTransport(lambda _: pytest.fail()))
    try:
        with pytest.raises(ValueError, match="TEST simulator"):
            RecoveryPaymentObservation(without_simulator, {shop.scope: shop})
        with pytest.raises(ValueError, match="TEST simulator"):
            RecoveryPaymentObservation(simulator, {(uuid4(), shop.business_id): shop})
    finally:
        await without_simulator.aclose()
        await simulator.aclose()
