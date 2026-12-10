"""Provision a standalone Platform Operator on an isolated LOCAL/TEST database."""

import asyncio
import json
import os
import sys
from uuid import UUID, uuid4

from asm.auth.crypto import PASSWORD_HASHER, normalize_login
from asm.foundation import DATABASE_SCHEMA_REVISION
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.provision_local_auth import (
    PrivateArgumentParser,
    ProvisioningError,
    read_password,
    validate_target,
)


async def provision(
    environment, database_url, login, password, *, recovery_workspace=None, recovery_actions=()
):
    url = validate_target(environment, database_url)
    login = normalize_login(login)
    if bool(recovery_actions) != (recovery_workspace is not None) or set(recovery_actions) - {
        "retry",
        "replay",
        "resync",
    }:
        raise ProvisioningError("A recovery Workspace requires explicit allowed actions")
    if not 15 <= len(password) <= 128 or len(password.encode("utf-8")) > 1024:
        raise ProvisioningError("Password must contain 15–128 characters")
    encoded = PASSWORD_HASHER.hash(password)
    account = uuid4()
    engine = create_async_engine(url, hide_parameters=True, connect_args={"connect_timeout": 3})
    try:
        async with asyncio.timeout(10), engine.begin() as connection:
            role, revision = (
                await connection.execute(
                    text("SELECT current_user, version_num FROM platform.alembic_version")
                )
            ).one()
            if role != "asm_migrator" or revision != DATABASE_SCHEMA_REVISION:
                raise ProvisioningError("Unexpected provisioning identity or schema revision")
            await connection.execute(
                text("INSERT INTO platform.user_accounts(id) VALUES (:id)"), {"id": account}
            )
            await connection.execute(
                text("""
                INSERT INTO platform.auth_credentials(user_account_id,login,password_hash)
                VALUES (:id,:login,:encoded)
                """),
                {"id": account, "login": login, "encoded": encoded},
            )
            await connection.execute(
                text("""
                INSERT INTO platform.platform_role_assignments(user_account_id,role)
                VALUES (:id,'PLATFORM_OPERATOR')
                """),
                {"id": account},
            )
            if recovery_workspace is not None:
                await connection.execute(
                    text("""
                    INSERT INTO platform.ops_recovery_permissions(user_account_id,workspace_id,action)
                    VALUES (:id,:workspace,:action)
                    """),
                    [
                        {"id": account, "workspace": recovery_workspace, "action": action}
                        for action in dict.fromkeys(recovery_actions)
                    ],
                )
        return {"user_account_id": str(account), "role": "PLATFORM_OPERATOR"}
    finally:
        await engine.dispose()


def main():
    try:
        parser = PrivateArgumentParser(description=__doc__)
        parser.add_argument("--login", required=True)
        parser.add_argument("--password-file", required=True)
        parser.add_argument("--recovery-workspace", type=UUID)
        parser.add_argument(
            "--recovery-action", choices=("retry", "replay", "resync"), action="append"
        )
        args = parser.parse_args()
        result = asyncio.run(
            provision(
                os.environ.get("ASM_ENVIRONMENT", ""),
                os.environ.get("ASM_MIGRATION_DATABASE_URL", ""),
                args.login,
                read_password(args.password_file),
                recovery_workspace=args.recovery_workspace,
                recovery_actions=args.recovery_action or (),
            )
        )
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception:
        print("Synthetic operator provisioning failed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
