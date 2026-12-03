"""Bounded official Bot API client; no retries, redirects, or caller-owned origin."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asm.ai.runtime_settings import RuntimeSettings

import asyncio
import logging
import re
import ssl
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import urlsplit

import httpx
from anyio._backends._asyncio import SocketStream
from httpcore import SOCKET_OPTION, AsyncNetworkBackend, AsyncNetworkStream
from httpcore._backends.anyio import AnyIOStream

from asm.files.models import FetchPermit
from asm.messaging.errors import Code, MessagingError
from asm.messaging.models import OutcomeKind, SendOutcome, identifier
from asm.messaging.results import AISendPermit, AppointmentReminderSendPermit, SendPermit
from asm.portfolio.delivery import PortfolioPhotoSendPermit, check_photo_payload
from asm.telegram.config import TelegramSettings
from asm.telegram.normalization import connection_fields, numeric_id, object_value, strict_json


class TelegramError(Exception):
    def __init__(self, code: Code, *, definitely_unsent: bool = False) -> None:
        super().__init__(code.value)
        self.code = code
        self.definitely_unsent = definitely_unsent


@dataclass(frozen=True, slots=True)
class BusinessConnection:
    external_connection_id: str
    owner_user_id: str
    is_enabled: bool
    can_reply: bool
    date: str

    def observation(self, bot_id: str) -> dict[str, object]:
        return {
            "bot_identity": bot_id,
            "external_connection_id": self.external_connection_id,
            "owner_user_id": self.owner_user_id,
            "is_enabled": self.is_enabled,
            "can_reply": self.can_reply,
            "error_code": None,
        }


def suppress_transport_logs() -> None:
    # Bot API puts the secret in the URL. Disable before constructing a client,
    # including existing child loggers. Future children inherit a silent parent.
    for name in ("httpx", "httpcore", *tuple(logging.Logger.manager.loggerDict)):
        if name == "httpx" or name == "httpcore" or name.startswith(("httpx.", "httpcore.")):
            logger = logging.getLogger(name)
            logger.disabled = True
            logger.propagate = False
            logger.setLevel(logging.CRITICAL + 1)
            if not logger.handlers:
                logger.addHandler(logging.NullHandler())


class _OwnedTCPStream(AnyIOStream):
    """Own the raw TCP transport until httpcore has a completed TLS stream.

    Locked seams: httpcore 1.0.9 AnyIOStream._stream and anyio 4.15.1
    asyncio SocketStream._transport. The application already requires asyncio.
    TLS failure can precede AsyncHTTPConnection._connection assignment, so pool
    aclose cannot release this socket. Abort is synchronous/nonblocking: no drain,
    TLS shutdown, cleanup task, GC or cancellation checkpoint. asyncio disposes
    its socket on the next loop callback even if cancellation is repeated.
    """

    def __init__(self, stream: AsyncNetworkStream) -> None:
        super().__init__(cast(AnyIOStream, stream)._stream)
        self._tcp_transport = cast(SocketStream, self._stream)._transport

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> AsyncNetworkStream:
        try:
            return await super().start_tls(ssl_context, server_hostname, timeout)
        except BaseException:
            # Only this failed handshake's TCP transport. Successful TLS transfers
            # ownership back to httpcore unchanged; concurrent requests stay live.
            self._tcp_transport.abort()
            raise


class _OwnedTCPBackend(AsyncNetworkBackend):
    def __init__(self, backend: AsyncNetworkBackend) -> None:
        self._backend = backend

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[SOCKET_OPTION] | None = None,
    ) -> AsyncNetworkStream:
        return _OwnedTCPStream(
            await self._backend.connect_tcp(
                host,
                port,
                timeout=timeout,
                local_address=local_address,
                socket_options=socket_options,
            )
        )


class TelegramClient:
    def __init__(
        self,
        settings: TelegramSettings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        test_origin: str | None = None,
        provider_runtime: "RuntimeSettings | None" = None,
    ) -> None:
        if not settings.enabled:
            raise TelegramError(Code.NOT_ALLOWED)
        origin = "https://api.telegram.org"
        if transport is not None or test_origin is not None:
            if settings.environment != "TEST":
                raise TelegramError(Code.NOT_ALLOWED)
        if test_origin is not None:
            parsed = urlsplit(test_origin)
            if (
                parsed.scheme != "http"
                or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise TelegramError(Code.INVALID_INPUT)
            origin = test_origin
        suppress_transport_logs()
        self.settings = settings
        self.provider_runtime = provider_runtime
        if provider_runtime is not None:
            provider_runtime.current()
            if settings.environment != "TEST" or settings.bot_id != provider_runtime.bot_identity:
                raise TelegramError(Code.NOT_ALLOWED)
        self.synthetic_ai = (
            settings.environment == "TEST" and type(transport) is httpx.MockTransport
        )
        self._origin = origin
        wire = transport or httpx.AsyncHTTPTransport(
            retries=0,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
            trust_env=False,
        )
        if isinstance(wire, httpx.AsyncHTTPTransport):
            # HTTPX 0.28.1's per-transport private seam. Wrap both the production
            # factory and explicit TEST CA/destination transports; never global.
            wire._pool._network_backend = _OwnedTCPBackend(wire._pool._network_backend)
        self._http = httpx.AsyncClient(
            transport=wire,
            verify=True,
            trust_env=False,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
            timeout=httpx.Timeout(connect=5, pool=2, read=5, write=5),
            headers={"Accept-Encoding": "identity"},
        )

    def _url(self, method: str, *, file: bool = False) -> str:
        return (
            self._origin
            + ("/file/bot" if file else "/bot")
            + self.settings.token.get_secret_value()
            + "/"
            + method
        )

    async def _request(
        self, method: str, payload: dict[str, object], *, budget: float = 5
    ) -> tuple[int, dict[str, Any]]:
        try:
            async with (
                asyncio.timeout(budget),
                self._http.stream("POST", self._url(method), json=payload) as response,
            ):
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise TelegramError(Code.INVALID_INPUT)
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise TelegramError(Code.INVALID_INPUT)
                return response.status_code, strict_json(bytes(body), 65536)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise TelegramError(Code.DEPENDENCY_UNAVAILABLE, definitely_unsent=True) from None
        except (TimeoutError, httpx.TimeoutException):
            raise TelegramError(Code.DEPENDENCY_TIMEOUT) from None
        except httpx.HTTPError:
            raise TelegramError(Code.DEPENDENCY_UNAVAILABLE) from None
        except MessagingError:
            raise TelegramError(Code.INVALID_INPUT) from None

    async def _readonly(self, method: str, payload: dict[str, object]) -> Any:
        status, response = await self._request(method, payload)
        if status == 200 and response.get("ok") is True and "result" in response:
            return response["result"]
        if (
            response.get("ok") is False
            and type(response.get("error_code")) is int
            and response["error_code"] == status
            and status in {400, 401, 403, 404}
        ):
            raise TelegramError(Code.NOT_ALLOWED)
        raise TelegramError(Code.DEPENDENCY_UNAVAILABLE)

    async def get_me(self) -> str:
        try:
            result = object_value(await self._readonly("getMe", {}))
            bot = numeric_id(result.get("id"))
            if result.get("is_bot") is not True or bot != self.settings.bot_id:
                raise TelegramError(Code.NOT_ALLOWED)
            return bot
        except MessagingError:
            raise TelegramError(Code.INVALID_INPUT) from None

    async def get_webhook_info(self) -> dict[str, object]:
        result = await self._readonly("getWebhookInfo", {})
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("url"), str)
            or type(result.get("pending_update_count")) is not int
            or result["pending_update_count"] < 0
        ):
            raise TelegramError(Code.INVALID_INPUT)
        # Error messages/URLs in provider diagnostics are not returned to logging.
        return {"url": result["url"], "pending_update_count": result["pending_update_count"]}

    async def get_updates(self) -> list[dict[str, Any]]:
        result = await self._readonly(
            "getUpdates",
            {
                "limit": 100,
                "timeout": 0,
                "allowed_updates": [
                    "business_connection",
                    "business_message",
                    "edited_business_message",
                    "deleted_business_messages",
                ],
            },
        )
        if (
            type(result) is not list
            or len(result) > 100
            or any(type(item) is not dict for item in result)
        ):
            raise TelegramError(Code.INVALID_INPUT)
        return result

    async def get_business_connection(self, external_id: str) -> BusinessConnection:
        try:
            identifier(external_id)
            fields = connection_fields(
                await self._readonly(
                    "getBusinessConnection", {"business_connection_id": external_id}
                )
            )
            if fields["external_connection_id"] != external_id:
                raise TelegramError(Code.NOT_ALLOWED)
            return BusinessConnection(
                fields["external_connection_id"],
                fields["owner_user_id"],
                fields["is_enabled"],
                fields["can_reply"],
                fields["lifecycle_date"],
            )
        except MessagingError:
            raise TelegramError(Code.INVALID_INPUT) from None

    async def observe(self, bot_id: str, external_id: str, owner_id: str) -> dict[str, object]:
        try:
            if bot_id != self.settings.bot_id:
                raise TelegramError(Code.NOT_ALLOWED)
            connection = await self.get_business_connection(external_id)
            if connection.owner_user_id != owner_id:
                raise TelegramError(Code.NOT_ALLOWED)
            return connection.observation(bot_id)
        except TelegramError as error:
            return {
                "bot_identity": None,
                "external_connection_id": None,
                "owner_user_id": None,
                "is_enabled": None,
                "can_reply": None,
                "error_code": error.code.value,
            }

    async def set_webhook(self) -> None:
        result = await self._readonly(
            "setWebhook",
            {
                "url": self.settings.webhook_url,
                "secret_token": self.settings.webhook_secret.get_secret_value(),
                "allowed_updates": [
                    "business_connection",
                    "business_message",
                    "edited_business_message",
                    "deleted_business_messages",
                ],
                "max_connections": 1,
                "drop_pending_updates": False,
            },
        )
        if result is not True:
            raise TelegramError(Code.INVALID_INPUT)

    async def send(self, permit: SendPermit) -> SendOutcome:
        if isinstance(permit, PortfolioPhotoSendPermit):
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        if isinstance(permit, AppointmentReminderSendPermit) and (
            not self.synthetic_ai or self.provider_runtime is not None
        ):
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        if isinstance(permit, AISendPermit) and permit.provider_session_id is not None:
            admitted = self.provider_runtime
            if admitted is None or (
                permit.provider_session_id,
                permit.workspace_id,
                permit.connection_id,
                permit.chat_id,
                permit.bot_identity,
            ) != (
                admitted.session_id,
                admitted.workspace_id,
                admitted.connection_id,
                admitted.chat_id,
                admitted.bot_identity,
            ):
                return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        elif isinstance(permit, AISendPermit) and not self.synthetic_ai:
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        if permit.provider != "TELEGRAM" or permit.bot_identity != self.settings.bot_id:
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        try:
            status, response = await self._request(
                "sendMessage",
                {
                    "business_connection_id": permit.external_connection_id,
                    "chat_id": permit.chat_id,
                    "text": permit.text,
                },
                budget=10,
            )
            if status == 200 and response.get("ok") is True:
                result = object_value(response.get("result"))
                chat = object_value(result.get("chat"))
                message_id = numeric_id(result.get("message_id"))
                if (
                    result.get("business_connection_id") == permit.external_connection_id
                    and numeric_id(chat.get("id")) == permit.chat_id
                    and chat.get("type") == "private"
                ):
                    return SendOutcome(OutcomeKind.SUCCESS, message_id)
            if (
                response.get("ok") is False
                and type(response.get("error_code")) is int
                and response["error_code"] == status
                and isinstance(response.get("description"), str)
            ):
                if status in {400, 401, 403}:
                    return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
                if status == 429:
                    params = response.get("parameters")
                    delay = params.get("retry_after") if isinstance(params, dict) else None
                    if type(delay) is int and 1 <= delay <= 86400:
                        return SendOutcome(
                            OutcomeKind.NOT_SENT_RETRYABLE,
                            error_code=Code.DEPENDENCY_UNAVAILABLE,
                            retry_after_seconds=delay,
                        )
                    return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        except TelegramError as error:
            if error.definitely_unsent:
                return SendOutcome(OutcomeKind.NOT_SENT_RETRYABLE, error_code=error.code)
        except MessagingError:
            pass
        return SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT)

    async def _request_photo(
        self, permit: PortfolioPhotoSendPermit, content: bytes
    ) -> tuple[int, dict[str, Any]]:
        extension = "jpg" if permit.manifest.mime_type == "image/jpeg" else "png"
        try:
            async with (
                asyncio.timeout(10),
                self._http.stream(
                    "POST",
                    self._url("sendPhoto"),
                    data={
                        "business_connection_id": permit.external_connection_id,
                        "chat_id": permit.chat_id,
                        "caption": permit.text,
                    },
                    files={"photo": ("portfolio." + extension, content, permit.manifest.mime_type)},
                ) as response,
            ):
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise TelegramError(Code.INVALID_INPUT)
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise TelegramError(Code.INVALID_INPUT)
                return response.status_code, strict_json(bytes(body), 65536)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise TelegramError(Code.DEPENDENCY_UNAVAILABLE, definitely_unsent=True) from None
        except (TimeoutError, httpx.TimeoutException):
            raise TelegramError(Code.DEPENDENCY_TIMEOUT) from None
        except httpx.HTTPError:
            raise TelegramError(Code.DEPENDENCY_UNAVAILABLE) from None
        except MessagingError:
            raise TelegramError(Code.INVALID_INPUT) from None

    async def send_photo(self, permit: PortfolioPhotoSendPermit, content: bytes) -> SendOutcome:
        # No previous live/text session can opt into photo authority. The exact
        # injected MockTransport and TEST environment are the complete wire scope.
        if (
            type(permit) is not PortfolioPhotoSendPermit
            or not self.synthetic_ai
            or self.provider_runtime is not None
            or permit.provider_session_id is not None
            or permit.provider != "TELEGRAM"
            or permit.bot_identity != self.settings.bot_id
        ):
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        try:
            check_photo_payload(permit, content)
        except MessagingError:
            return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.INVALID_INPUT)
        try:
            status, response = await self._request_photo(permit, content)
            if status == 200 and response.get("ok") is True:
                result = object_value(response.get("result"))
                chat = object_value(result.get("chat"))
                message_id = numeric_id(result.get("message_id"))
                photos = result.get("photo")
                if (
                    result.get("business_connection_id") == permit.external_connection_id
                    and numeric_id(chat.get("id")) == permit.chat_id
                    and chat.get("type") == "private"
                    and type(result.get("date")) is int
                    and result["date"] > 0
                    and result.get("caption") == permit.text
                    and "text" not in result
                    and isinstance(photos, list)
                    and 1 <= len(photos) <= 10
                    and all(self._photo_size(value) for value in photos)
                ):
                    return SendOutcome(OutcomeKind.SUCCESS, message_id)
            if (
                response.get("ok") is False
                and type(response.get("error_code")) is int
                and response["error_code"] == status
                and isinstance(response.get("description"), str)
            ):
                if status in {400, 401, 403}:
                    return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
                if status == 429:
                    params = response.get("parameters")
                    delay = params.get("retry_after") if isinstance(params, dict) else None
                    if type(delay) is int and 1 <= delay <= 86400:
                        return SendOutcome(
                            OutcomeKind.NOT_SENT_RETRYABLE,
                            error_code=Code.DEPENDENCY_UNAVAILABLE,
                            retry_after_seconds=delay,
                        )
                    return SendOutcome(OutcomeKind.NOT_SENT_PERMANENT, error_code=Code.NOT_ALLOWED)
        except TelegramError as error:
            if error.definitely_unsent:
                return SendOutcome(OutcomeKind.NOT_SENT_RETRYABLE, error_code=error.code)
        except MessagingError:
            pass
        return SendOutcome(OutcomeKind.UNKNOWN, error_code=Code.UNKNOWN_EXTERNAL_RESULT)

    @staticmethod
    def _photo_size(value: object) -> bool:
        if not isinstance(value, dict):
            return False
        try:
            identifier(value.get("file_id"), image=True)
            identifier(value.get("file_unique_id"), image=True)
        except MessagingError:
            return False
        return (
            type(value.get("width")) is int
            and type(value.get("height")) is int
            and 0 < value["width"] <= 10000
            and 0 < value["height"] <= 10000
            and (
                "file_size" not in value
                or type(value["file_size"]) is int
                and value["file_size"] > 0
            )
        )

    async def open_image(self, permit: FetchPermit) -> AsyncIterator[bytes]:
        if permit.provider != "TELEGRAM" or permit.bot_identity != self.settings.bot_id:
            raise MessagingError(Code.INVALID_INPUT)
        try:
            result = object_value(
                await self._readonly("getFile", {"file_id": permit.image_file_id})
            )
            path = result.get("file_path")
            if (
                result.get("file_id") != permit.image_file_id
                or not isinstance(path, str)
                or len(path) > 1024
                or re.fullmatch(r"[A-Za-z0-9_./-]+", path) is None
                or any(segment in {"", ".", ".."} for segment in path.split("/"))
            ):
                raise TelegramError(Code.INVALID_INPUT)
            async with (
                asyncio.timeout(20),
                self._http.stream("GET", self._url(path, file=True)) as response,
            ):
                if response.status_code != 200:
                    raise TelegramError(
                        Code.INVALID_INPUT
                        if response.status_code < 500
                        else Code.DEPENDENCY_UNAVAILABLE
                    )
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    # Reject before HTTPX's decoder can allocate an inflated body.
                    raise TelegramError(Code.INVALID_INPUT)
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    yield chunk
        except TelegramError as error:
            code = Code.INVALID_INPUT if error.code == Code.NOT_ALLOWED else error.code
            raise MessagingError(code) from None
        except (TimeoutError, httpx.TimeoutException):
            raise MessagingError(Code.DEPENDENCY_TIMEOUT) from None
        except httpx.HTTPError:
            raise MessagingError(Code.DEPENDENCY_UNAVAILABLE) from None

    async def aclose(self) -> None:
        await self._http.aclose()
