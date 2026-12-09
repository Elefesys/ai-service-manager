"""Opaque Ops sessions use the existing lifecycle with a separate token namespace."""

from datetime import datetime
from hashlib import sha256
from typing import cast

from sqlalchemy import text

from asm.auth.crypto import csrf_value, new_token, token_verifier
from asm.auth.models import AuthCode, AuthError, BootstrapResponse
from asm.auth.service import AuthService
from asm.ops.models import OpsBootstrapResponse
from asm.ops.repository import call_ops


def ops_verifier(token: str) -> str:
    business_verifier = token_verifier(token)
    return sha256(b"asm:ops:session:v1\0" + business_verifier.encode("ascii")).hexdigest()


class OpsAuth:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth

    async def require_ops_cookie(self, ops_token: str | None, business_token: str | None) -> str:
        if ops_token is not None:
            return ops_token
        if business_token is not None:
            async with self.auth.store.transaction() as connection:
                await self.auth.store.authenticated(connection, business_token)
            raise AuthError(AuthCode.ACCESS_DENIED, 403)
        raise AuthError(AuthCode.SESSION_REQUIRED, 401)

    async def bootstrap(self, token: str | None) -> tuple[OpsBootstrapResponse, str | None]:
        async with self.auth.store.transaction() as connection:
            if token is not None:
                session = (
                    (
                        await connection.execute(
                            text("""
                                SELECT user_account_id IS NOT NULL AS authenticated, expires_at
                                  FROM platform.auth_session(:hash)
                            """),
                            {"hash": ops_verifier(token)},
                        )
                    )
                    .mappings()
                    .one_or_none()
                )
                if session is not None:
                    return OpsBootstrapResponse(
                        csrf_token=csrf_value(token),
                        expires_at=session["expires_at"],
                        authenticated=session["authenticated"],
                    ), None
            fresh = new_token()
            expires = (
                await connection.execute(
                    text("SELECT platform.auth_bootstrap(:hash,:ttl)"),
                    {
                        "hash": ops_verifier(fresh),
                        "ttl": self.auth.settings.auth_prelogin_ttl_seconds,
                    },
                )
            ).scalar_one()
        return OpsBootstrapResponse(
            csrf_token=csrf_value(fresh), expires_at=expires, authenticated=False
        ), fresh

    async def login(self, token: str, login: str, password: str) -> tuple[BootstrapResponse, str]:
        previous = ops_verifier(token)
        async with self.auth.store.transaction() as connection:
            anonymous = (
                await connection.execute(
                    text(
                        "SELECT 1 FROM platform.auth_session(:hash) WHERE user_account_id IS NULL"
                    ),
                    {"hash": previous},
                )
            ).scalar_one_or_none()
        if anonymous is None:
            raise AuthError(AuthCode.SESSION_REQUIRED, 401)
        credentials = await self.auth.verify_credentials(login, password)
        fresh = new_token()
        expires = await call_ops(
            self.auth.store,
            "SELECT platform.ops_login(:previous,:account,:av,:cv,:fresh,:ttl)",
            previous=previous,
            account=credentials.user_account_id,
            av=credentials.account_version,
            cv=credentials.credential_version,
            fresh=ops_verifier(fresh),
            ttl=self.auth.settings.auth_session_ttl_seconds,
        )
        if expires is None:
            raise AuthError(AuthCode.INVALID_CREDENTIALS, 401)
        return BootstrapResponse(csrf_token=csrf_value(fresh), expires_at=expires), fresh

    async def current(self, token: str) -> BootstrapResponse:
        expires = await call_ops(
            self.auth.store, "SELECT platform.ops_session(:hash)", hash=ops_verifier(token)
        )
        return BootstrapResponse(csrf_token=csrf_value(token), expires_at=cast(datetime, expires))

    async def logout(self, token: str) -> None:
        # Revocation must still be possible after the platform role is removed.
        async with self.auth.store.transaction() as connection:
            revoked = (
                await connection.execute(
                    text("SELECT platform.auth_logout(:hash)"), {"hash": ops_verifier(token)}
                )
            ).scalar_one()
        if not revoked:
            raise AuthError(AuthCode.SESSION_REQUIRED, 401)
