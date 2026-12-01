"""YooKassa TEST refund simulator with a durable provider-side result per key."""

import json
from uuid import uuid4

import httpx
from asm.client_payments.yookassa import rubles
from asm.messaging.database import worker_active
from m8_payment_checkout_fixtures import SHOP, SimulatedCrash
from test_m8_payment_reconciliation_postgres import ReconciliationWire


class RefundWire(ReconciliationWire):
    def __init__(self):
        super().__init__()
        self.refund_posts = []
        self.refund_lists = 0
        self.known_keys = {}
        self.outcome = "succeeded"
        self.loss = None
        self.before_list = None
        self.before_refund = None

    def record_refund(self, payment, amount, *, status="succeeded", metadata=None):
        refund_id = str(uuid4())
        row = {
            "id": refund_id,
            "payment_id": payment,
            "amount": {"currency": "RUB", "value": rubles(amount)},
            "status": status,
            "metadata": metadata or {},
        }
        self.refunds[refund_id] = row
        return row

    async def call(self, request):
        if request.url.path == "/v3/refunds":
            assert not worker_active() and request.url.host == "api.yookassa.ru"
            assert (
                request.headers["Authorization"]
                == httpx.BasicAuth(SHOP.shop_id, SHOP.secret)._auth_header
            )
            if request.method == "GET":
                self.refund_lists += 1
                if self.before_list is not None:
                    await self.before_list()
                payment_id = request.url.params["payment_id"]
                return httpx.Response(
                    200,
                    json={
                        "type": "list",
                        "items": [
                            r for r in self.refunds.values() if r["payment_id"] == payment_id
                        ],
                    },
                )
            assert request.method == "POST"
            body = json.loads(request.content)
            key = request.headers["Idempotence-Key"]
            if self.before_refund is not None:
                await self.before_refund(body["metadata"]["asm_refund_id"])
            assert body["amount"]["currency"] == "RUB"
            self.refund_posts.append((key, body))
            existing = self.known_keys.get(key)
            if existing:
                assert existing[0] == body
                return httpx.Response(200, json=self.refunds[existing[1]])
            if self.loss == "http500":
                return httpx.Response(500)
            payment = body["payment_id"]
            amount = int(body["amount"]["value"].replace(".", ""))
            assert amount + self.refunded(payment, include_pending=True) <= 50_000
            row = self.record_refund(
                payment, amount, status=self.outcome, metadata=body["metadata"]
            )
            self.known_keys[key] = body, row["id"]
            if self.loss == "timeout":
                raise httpx.ReadTimeout("Simulated response loss after refund", request=request)
            if self.loss == "crash":
                raise SimulatedCrash
            return httpx.Response(200, json=row)
        response = await super().call(request)
        if (
            request.method == "GET"
            and request.url.path.startswith("/v3/payments/")
            and response.is_success
        ):
            payment = response.json()
            refunded = self.refunded(payment["id"])
            payment["refundable"] = refunded < 50_000
            if refunded:
                payment["refunded_amount"] = {"currency": "RUB", "value": rubles(refunded)}
            return httpx.Response(200, json=payment)
        return response

    def refunded(self, payment_id, *, include_pending=False):
        statuses = {"succeeded", "pending"} if include_pending else {"succeeded"}
        return sum(
            int(row["amount"]["value"].replace(".", ""))
            for row in self.refunds.values()
            if row["payment_id"] == payment_id and row["status"] in statuses
        )
