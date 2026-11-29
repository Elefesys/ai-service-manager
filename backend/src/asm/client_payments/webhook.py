"""Accept a minimal, source-checked notification before acknowledging delivery."""

import asyncio
from typing import Annotated

from fastapi import FastAPI, Path, Request, Response
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import ClientDisconnect

from asm.client_payments.yookassa import observed_id, webhook_source
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import MessagingError
from asm.telegram.normalization import strict_json

MAX_NOTIFICATION = 65_536
EVENTS = {
    "payment.succeeded",
    "payment.waiting_for_capture",
    "payment.canceled",
    "refund.succeeded",
}


def reply(status: int) -> Response:
    return Response(status_code=status, headers={"Cache-Control": "no-store"})


def install_payment_webhook(app: FastAPI, database: MessagingDatabase | None) -> None:
    @app.post(
        "/webhooks/yookassa/test/{shop_id}",
        response_class=Response,
        responses={
            403: {"description": "Source or TEST shop not admitted"},
            413: {"description": "Notification too large"},
            415: {"description": "Unsupported notification format"},
            422: {"description": "Unsupported event or invalid notification"},
            503: {"description": "Durable receipt unavailable"},
        },
    )
    async def yookassa_notification(
        request: Request,
        shop_id: Annotated[str, Path(pattern=r"^[0-9]{1,20}$")],
    ) -> Response:
        # The ASGI server applies proxy headers only for its trusted peers.
        # Never use client-supplied Forwarded headers as a second authority.
        if request.client is None or not webhook_source(request.client.host):
            return reply(403)
        if database is None:
            return reply(503)
        types = request.headers.getlist("content-type")
        encodings = request.headers.getlist("content-encoding")
        if (
            len(types) != 1
            or types[0].split(";", 1)[0].strip().lower() != "application/json"
            or encodings not in ([], ["identity"])
        ):
            return reply(415)
        raw = bytearray()
        try:
            async with asyncio.timeout(3):
                async for chunk in request.stream():
                    if len(raw) + len(chunk) > MAX_NOTIFICATION:
                        return reply(413)
                    raw.extend(chunk)
            envelope = strict_json(bytes(raw), MAX_NOTIFICATION)
        except (ClientDisconnect, MessagingError, TimeoutError):
            return reply(422)
        event = envelope.get("event")
        obj = envelope.get("object")
        object_id = observed_id(obj.get("id")) if isinstance(obj, dict) else None
        if (
            envelope.get("type") != "notification"
            or type(event) is not str
            or event not in EVENTS
            or object_id is None
        ):
            return reply(422)
        try:
            admitted = await database.receive_payment_notification(shop_id, event, object_id)
        except (MessagingError, SQLAlchemyError, TimeoutError):
            return reply(503)
        return reply(200 if admitted else 403)
