"""Verify one leased notification or scheduled payment lookup at a time."""

from collections.abc import Mapping
from uuid import UUID

from asm.client_payments.yookassa import TestShop, YooKassa
from asm.messaging.database import MessagingDatabase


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
        claim = await self.database.claim_payment_reconciliation(
            {scope: shop.shop_id for scope, shop in self.shops.items()}
        )
        if claim is None:
            return False
        shop = self.shops.get((claim.workspace_id, claim.business_id))
        observation = (
            await self.provider.observe(shop, claim.kind, claim.object_id)
            if shop is not None and shop.shop_id == claim.shop_id
            else None
        )
        await self.database.finish_payment_reconciliation(claim, observation)
        return True
