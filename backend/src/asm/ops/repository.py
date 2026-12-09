"""Only the explicit operator projections may cross the tenant boundary."""

from typing import Any

from psycopg import Error
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from asm.auth.models import AuthCode, AuthError
from asm.auth.store import AuthStore

_OPS_ERRORS = {
    "SESSION_REQUIRED": (AuthCode.SESSION_REQUIRED, 401),
    "ACCESS_DENIED": (AuthCode.ACCESS_DENIED, 403),
    "NOT_FOUND": (AuthCode.NOT_FOUND, 404),
    "INVALID_REQUEST": (AuthCode.INVALID_REQUEST, 422),
    "COMMAND_CONFLICT": (AuthCode.INVALID_REQUEST, 409),
}


async def call_ops(store: AuthStore, sql: str, **params: object) -> Any:
    try:
        async with store.transaction() as connection:
            return (await connection.execute(text(sql), params)).scalar_one()
    except DBAPIError as error:
        original = error.orig
        if isinstance(original, Error) and original.sqlstate == "P3201":
            failure = _OPS_ERRORS.get(original.diag.message_primary or "")
            if failure is not None:
                raise AuthError(*failure) from None
        raise AuthError(AuthCode.UNAVAILABLE, 503) from None
