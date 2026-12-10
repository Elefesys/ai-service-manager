"""Verify leased payment observations and apply owner-approved refunds."""

import asyncio
from collections.abc import Mapping
from uuid import UUID

from asm.client_payments.yookassa import RefundRejection, TestShop, YooKassa
from asm.messaging.database import MessagingDatabase
from asm.messaging.results import PaymentReconciliationClaim, RefundLookup


class RecoveryPaymentObservation:
    """Read a single, domain-leased payment from the configured TEST simulator."""

    def __init__(self, provider: YooKassa, shops: Mapping[tuple[UUID, UUID], TestShop]) -> None:
        if not provider.uses_simulator or any(scope != shop.scope for scope, shop in shops.items()):
            raise ValueError("Recovery requires matching TEST simulator bindings")
        self._provider = provider
        self._shops = dict(shops)

    @property
    def configured_shops(self) -> list[dict[str, str]]:
        return [
            {
                "workspace_id": str(shop.workspace_id),
                "business_id": str(shop.business_id),
                "shop_id": shop.shop_id,
            }
            for shop in self._shops.values()
        ]

    async def observe(self, claim: PaymentReconciliationClaim) -> dict[str, object] | None:
        shop = self._shops.get((claim.workspace_id, claim.business_id))
        if claim.kind != "PAYMENT" or shop is None or shop.shop_id != claim.shop_id:
            return None
        return await self._provider.observe(shop, "PAYMENT", claim.object_id)


class PaymentReconciliation:
    def __init__(
        self,
        database: MessagingDatabase,
        provider: YooKassa,
        shops: Mapping[tuple[UUID, UUID], TestShop],
    ) -> None:
        self.database = database
        self.provider = provider
        self.shops = shops

    async def run_once(self) -> bool:
        if not self.shops:
            return False
        shops = {scope: shop.shop_id for scope, shop in self.shops.items()}
        claim = await self.database.claim_payment_reconciliation(shops)
        if claim is not None:
            shop = self.shops.get((claim.workspace_id, claim.business_id))
            observation = (
                await self.provider.observe(shop, claim.kind, claim.object_id)
                if shop is not None and shop.shop_id == claim.shop_id
                else None
            )
            await self.database.finish_payment_reconciliation(claim, observation)
        refunded = await self._refund_once(shops)
        return claim is not None or refunded

    async def _refund_once(self, shops: dict[tuple[UUID, UUID], str]) -> bool:
        claim = await self.database.claim_refund(shops)
        if claim is None:
            return False
        shop = self.shops.get((claim.workspace_id, claim.business_id))
        if shop is None or shop.shop_id != claim.shop_id:
            await self.database.finish_refund(claim, None)
            return True
        if claim.provider_id is not None:
            observed = await self.provider.observe(shop, "REFUND", claim.provider_id)
        else:
            payment, refunds = await asyncio.gather(
                self.provider.observe(shop, "PAYMENT", claim.payment_id),
                self.provider.refunds_for_payment(shop, claim.payment_id),
            )
            if payment is None or refunds is None:
                await self.database.finish_refund(claim, None)
                return True
            permit = await self.database.begin_refund(claim, payment, refunds)
            if permit is None:
                return True
            if isinstance(permit, RefundLookup):
                observed = await self.provider.observe(shop, "REFUND", permit.provider_id)
            else:
                result = await self.provider.refund(shop, claim, permit)
                if result is RefundRejection.INVALID_REQUEST:
                    # A later rejection cannot resolve an earlier uncertain submission.
                    observed = (
                        {"first_post_rejected": True} if claim.first_request_at is None else None
                    )
                else:
                    observed = result
        await self.database.finish_refund(claim, observed)
        return True
