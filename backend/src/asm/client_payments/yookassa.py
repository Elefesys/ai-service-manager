"""The TEST-only YooKassa API boundary. No provider payloads are logged."""

import asyncio
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any, Literal
from urllib.parse import SplitResult, urlencode, urlsplit
from uuid import UUID

import httpx

from asm.messaging.errors import MessagingError
from asm.messaging.results import RefundClaim, RefundSend
from asm.telegram.client import suppress_transport_logs
from asm.telegram.normalization import strict_json

API = "https://api.yookassa.ru/v3/"
CHECKOUT_HOSTS = {"yookassa.ru", "yoomoney.ru"}
PAYMENT_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}", re.ASCII)
PAYMENT_STATUS = Literal["pending", "canceled", "succeeded", "waiting_for_capture"]
WEBHOOK_SOURCES = tuple(
    ip_network(network)
    for network in (
        "185.71.76.0/27",
        "185.71.77.0/27",
        "77.75.153.0/25",
        "77.75.156.11",
        "77.75.156.35",
        "77.75.154.128/25",
        "2a02:5180::/32",
    )
)


class RefundRejection(Enum):
    INVALID_REQUEST = "invalid_request"


def webhook_source(host: str) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in WEBHOOK_SOURCES)


def observed_amount(value: object) -> tuple[int | None, str | None]:
    if not isinstance(value, dict):
        return None, None
    amount, currency = value.get("value"), value.get("currency")
    minor = (
        int(amount.replace(".", ""))
        if type(amount) is str and re.fullmatch(r"[0-9]{1,11}\.[0-9]{2}", amount)
        else None
    )
    return minor, currency if type(currency) is str and re.fullmatch(
        r"[A-Z]{3}", currency
    ) else None


def observed_id(value: object) -> str | None:
    return value if type(value) is str and PAYMENT_ID.fullmatch(value) else None


def observed_attempt(value: object) -> str | None:
    if type(value) is not str or len(value) != 36:
        return None
    try:
        return value if str(UUID(value)) == value else None
    except ValueError:
        return None


def observed_capture(value: object) -> str | None:
    if type(value) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])",
        value,
    ):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(UTC).isoformat()
    except (ValueError, OverflowError):
        return None


def refund_observation(value: object, payment_id: str) -> dict[str, object] | None:
    if type(value) is not dict:
        return None
    refund_id = observed_id(value.get("id"))
    amount, currency = observed_amount(value.get("amount"))
    status = value.get("status")
    if (
        refund_id is None
        or value.get("payment_id") != payment_id
        or currency is None
        or amount is None
        or amount <= 0
        or status not in ("pending", "succeeded", "canceled")
    ):
        return None
    metadata = value.get("metadata")
    return {
        "id": refund_id,
        "payment_id": payment_id,
        "amount_minor": amount,
        "currency": currency,
        "status": status,
        "refund_intent_id": observed_attempt(metadata.get("asm_refund_id"))
        if type(metadata) is dict
        else None,
    }


def read_private_file(path: Path, limit: int) -> str:
    if not path.is_absolute():
        raise ValueError("TEST shop file requires an absolute path")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
            or not 1 <= info.st_size <= limit
        ):
            raise ValueError("TEST shop file must be private")
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("TEST shop file is too large")
    return raw.decode("utf-8")


def rubles(minor: int) -> str:
    units, kopecks = divmod(minor, 100)
    return f"{units}.{kopecks:02}"


def https_parts(url: str) -> SplitResult:
    if not 1 <= len(url) <= 2048 or not url.isascii() or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("Invalid HTTPS URL")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.fragment
    ):
        raise ValueError("Invalid HTTPS origin")
    return parsed


def checkout_url(value: object) -> str | None:
    if type(value) is not str:
        return None
    try:
        parts = https_parts(value)
    except ValueError:
        return None
    if parts.hostname not in CHECKOUT_HOSTS or not value.startswith(f"https://{parts.netloc}/"):
        return None
    authority = parts.hostname + (":443" if parts.port is not None else "")
    return value if parts.netloc == authority else None


@dataclass(frozen=True, slots=True)
class TestShop:
    __test__ = False

    workspace_id: UUID
    business_id: UUID
    shop_id: str
    return_url: str
    secret: str = field(repr=False)

    def __post_init__(self) -> None:
        url = https_parts(self.return_url)
        if (
            not re.fullmatch(r"[0-9]{1,20}", self.shop_id)
            or url.path != "/payment-return"
            or url.query
            or not re.fullmatch(r"test_[a-zA-Z0-9_+=/-]{8,256}", self.secret)
        ):
            raise ValueError("Invalid YooKassa TEST shop configuration")

    @property
    def scope(self) -> tuple[UUID, UUID]:
        return self.workspace_id, self.business_id


def read_test_shops(config_file: Path) -> tuple[TestShop, ...]:
    try:
        config = json.loads(read_private_file(config_file, 16_384))
        if type(config) is not list or not 1 <= len(config) <= 32:
            raise ValueError
        shops: list[TestShop] = []
        for item in config:
            if (
                type(item) is not dict
                or set(item)
                != {
                    "workspace_id",
                    "business_id",
                    "confirmed_test_shop_id",
                    "return_url",
                    "secret_file",
                    "receipt_required",
                }
                or item["receipt_required"] is not False
            ):
                raise ValueError
            shop = TestShop(
                UUID(item["workspace_id"]),
                UUID(item["business_id"]),
                item["confirmed_test_shop_id"],
                item["return_url"],
                read_private_file(Path(item["secret_file"]), 512).strip(),
            )
            shops.append(shop)
        if len({shop.scope for shop in shops}) != len(shops) or len(
            {shop.shop_id for shop in shops}
        ) != len(shops):
            raise ValueError
    except (OSError, TypeError, ValueError, AttributeError):
        raise ValueError("Invalid YooKassa TEST shop configuration") from None
    return tuple(shops)


@dataclass(frozen=True, slots=True)
class CheckoutRequest:
    attempt_id: UUID
    idempotence_key: UUID = field(repr=False)
    body: str = field(repr=False)
    sha256: str
    amount_minor: int

    @classmethod
    def from_job(cls, data: dict[str, Any]) -> "CheckoutRequest":
        return cls(
            UUID(data["attempt_id"]),
            UUID(data["idempotence_key"]),
            data["request_body"],
            data["request_sha256"],
            data["amount_minor"],
        )

    def valid(self, shop: TestShop) -> bool:
        try:
            data = json.loads(self.body)
        except ValueError:
            return False
        return (
            type(self.amount_minor) is int
            and self.amount_minor >= 100
            and hashlib.sha256(self.body.encode("utf-8")).hexdigest() == self.sha256
            and data
            == {
                "amount": {"value": rubles(self.amount_minor), "currency": "RUB"},
                "capture": True,
                "confirmation": {"type": "redirect", "return_url": shop.return_url},
                "payment_method_data": {"type": "bank_card"},
                "metadata": {"asm_attempt_id": str(self.attempt_id)},
                "description": "Предоплата за визит",
            }
            and data["capture"] is True
        )


@dataclass(frozen=True, slots=True)
class ProviderPayment:
    id: str
    status: PAYMENT_STATUS
    link: str | None = field(repr=False)


class YooKassa:
    def __init__(self, *, environment: str, transport: httpx.MockTransport | None = None):
        if environment != "TEST" or (
            transport is not None and type(transport) is not httpx.MockTransport
        ):
            raise ValueError("Checkout requires TEST")
        self._uses_simulator = transport is not None
        suppress_transport_logs()
        self.http = httpx.AsyncClient(
            base_url=API,
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(5),
            headers={"Accept-Encoding": "identity"},
        )

    @property
    def uses_simulator(self) -> bool:
        return self._uses_simulator

    async def aclose(self) -> None:
        await self.http.aclose()

    async def _request(
        self,
        shop: TestShop,
        method: str,
        path: str,
        *,
        body: str | None = None,
        key: UUID | None = None,
    ) -> dict[str, Any] | None:
        response = await self._response(shop, method, path, body=body, key=key)
        return response[1] if response is not None and response[0] in (200, 201) else None

    async def _response(
        self,
        shop: TestShop,
        method: str,
        path: str,
        *,
        body: str | None = None,
        key: UUID | None = None,
    ) -> tuple[int, dict[str, Any]] | None:
        headers = {"Idempotence-Key": str(key), "Content-Type": "application/json"} if key else {}
        try:
            async with (
                asyncio.timeout(8),
                self.http.stream(
                    method,
                    path,
                    auth=(shop.shop_id, shop.secret),
                    content=body.encode("utf-8") if body is not None else None,
                    headers=headers,
                ) as response,
            ):
                status = response.status_code
                if status not in (200, 201) and (method, path, status) != ("POST", "refunds", 400):
                    return None
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    return None
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    raw.extend(chunk)
                    if len(raw) > 65536:
                        return None
                return status, strict_json(bytes(raw), 65536)
        except (TimeoutError, httpx.HTTPError, ValueError, MessagingError):
            # A lost response, including HTTP 500, may follow a real payment creation.
            return None

    @staticmethod
    def _belongs_to_test_shop(shop: TestShop, value: dict[str, Any]) -> bool:
        recipient = value.get("recipient")
        return (
            value.get("test") is True
            and type(recipient) is dict
            and recipient.get("account_id") == shop.shop_id
        )

    async def verify_shop(self, shop: TestShop) -> bool:
        # An empty list verifies credentials only. TEST also requires the
        # operator's confirmed shop ID and a TEST key in the protected manifest.
        raw = await self._request(shop, "GET", "payments?limit=1")
        return (
            raw is not None
            and raw.get("type") == "list"
            and type(raw.get("items")) is list
            and all(
                type(item) is dict and self._belongs_to_test_shop(shop, item)
                for item in raw["items"]
            )
        )

    async def observe(
        self, shop: TestShop, kind: Literal["PAYMENT", "REFUND"], object_id: str
    ) -> dict[str, object] | None:
        if observed_id(object_id) is None:
            return None
        collection = "payments" if kind == "PAYMENT" else "refunds"
        raw = await self._request(shop, "GET", f"{collection}/{object_id}")
        if raw is None:
            return None
        amount, currency = observed_amount(raw.get("amount"))
        status = raw.get("status")
        recipient = raw.get("recipient")
        account = recipient.get("account_id") if isinstance(recipient, dict) else None
        metadata = raw.get("metadata")
        refunded, refunded_currency = observed_amount(raw.get("refunded_amount"))
        return {
            "id": observed_id(raw.get("id")),
            "status": status
            if type(status) is str
            and status in ("pending", "canceled", "succeeded", "waiting_for_capture")
            else None,
            "amount_minor": amount,
            "currency": currency,
            "shop_id": account
            if type(account) is str and re.fullmatch(r"[0-9]{1,20}", account)
            else None,
            "test": raw["test"] if type(raw.get("test")) is bool else None,
            "paid": raw["paid"] if type(raw.get("paid")) is bool else None,
            "captured_at": observed_capture(raw.get("captured_at"))
            if kind == "PAYMENT" and status == "succeeded" and raw.get("paid") is True
            else None,
            "attempt_id": observed_attempt(metadata.get("asm_attempt_id"))
            if isinstance(metadata, dict)
            else None,
            "payment_id": observed_id(raw.get("payment_id")),
            "refund_intent_id": observed_attempt(metadata.get("asm_refund_id"))
            if kind == "REFUND" and isinstance(metadata, dict)
            else None,
            "refunded_minor": 0
            if "refunded_amount" not in raw
            else (refunded if refunded_currency == currency else None),
            "refundable": raw["refundable"] if type(raw.get("refundable")) is bool else None,
        }

    async def refunds_for_payment(
        self, shop: TestShop, payment_id: str
    ) -> list[dict[str, object]] | None:
        if observed_id(payment_id) is None:
            return None
        params = {"payment_id": payment_id, "limit": "50"}
        seen_cursors: set[str] = set()
        observations: dict[object, dict[str, object]] = {}
        try:
            async with asyncio.timeout(10):
                while True:
                    page = await self._request(shop, "GET", f"refunds?{urlencode(params)}")
                    if (
                        page is None
                        or page.get("type") != "list"
                        or type(page.get("items")) is not list
                    ):
                        return None
                    for item in page["items"]:
                        row = refund_observation(item, payment_id)
                        if row is None or row["id"] in observations:
                            return None
                        observations[row["id"]] = row
                    if "next_cursor" not in page:
                        return list(observations.values())
                    cursor = page["next_cursor"]
                    if (
                        type(cursor) is not str
                        or not 1 <= len(cursor) <= 2048
                        or cursor in seen_cursors
                        or not page["items"]
                    ):
                        return None
                    seen_cursors.add(cursor)
                    params["cursor"] = cursor
        except TimeoutError:
            return None

    async def refund(
        self, shop: TestShop, claim: RefundClaim, permit: RefundSend
    ) -> dict[str, object] | RefundRejection | None:
        body = permit.request_body.encode("utf-8")
        try:
            payload = json.loads(body)
        except ValueError:
            return None
        if (
            hashlib.sha256(body).hexdigest() != permit.request_sha256
            or payload
            != {
                "payment_id": claim.payment_id,
                "amount": {"value": rubles(claim.amount_minor), "currency": "RUB"},
                "metadata": {"asm_refund_id": str(claim.id)},
            }
            or datetime.now(UTC) >= permit.send_before
        ):
            return None
        response = await self._response(
            shop, "POST", "refunds", body=permit.request_body, key=permit.idempotence_key
        )
        if response is None:
            return None
        status, data = response
        if status == 400:
            if data.get("type") == "error" and data.get("code") == "invalid_request":
                return RefundRejection.INVALID_REQUEST
            return None
        observation = refund_observation(data, claim.payment_id)
        if (
            observation is None
            or observation["amount_minor"] != claim.amount_minor
            or observation["currency"] != "RUB"
            or observation["refund_intent_id"] != str(claim.id)
        ):
            return None
        if claim.first_request_at is None and observation["status"] == "succeeded":
            # A final response to the first POST bounds execution to that request.
            # The refund object's created_at and later reads give no such evidence.
            observation["first_post_succeeded_at"] = datetime.now(UTC).isoformat()
        return observation

    async def payment(
        self, shop: TestShop, request: CheckoutRequest, provider_id: str | None = None
    ) -> ProviderPayment | None:
        if not request.valid(shop):
            return None
        if provider_id is None:
            value = await self._request(
                shop, "POST", "payments", body=request.body, key=request.idempotence_key
            )
        elif PAYMENT_ID.fullmatch(provider_id):
            value = await self._request(shop, "GET", f"payments/{provider_id}")
        else:
            return None
        if value is None or not self._belongs_to_test_shop(shop, value):
            return None
        payment_id = value.get("id")
        status = value.get("status")
        metadata = value.get("metadata")
        if (
            type(payment_id) is not str
            or not PAYMENT_ID.fullmatch(payment_id)
            or (provider_id is not None and payment_id != provider_id)
            or value.get("amount") != {"value": rubles(request.amount_minor), "currency": "RUB"}
            or type(metadata) is not dict
            or metadata.get("asm_attempt_id") != str(request.attempt_id)
            or status not in ("pending", "canceled", "succeeded", "waiting_for_capture")
            or value.get("paid") is not (status in ("succeeded", "waiting_for_capture"))
        ):
            return None
        confirmation = value.get("confirmation")
        link = (
            checkout_url(confirmation.get("confirmation_url"))
            if status == "pending"
            and type(confirmation) is dict
            and confirmation.get("type") == "redirect"
            else None
        )
        return ProviderPayment(payment_id, status, link)
