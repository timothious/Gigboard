"""Admin CLI: python -m app.cli {migrate,backup,verify-backup,reset-password}."""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text, update

from alembic import command
from app.core.db import SessionLocal, engine
from app.core.migrations import alembic_config, migration_head
from app.core.security import MIN_PASSWORD_LENGTH, hash_password
from app.modules.auth.models import AuditLog, AuthSession, User
from app.modules.system import backups


def _run[T](coro: Coroutine[Any, Any, T]) -> T:
    """Runs one coroutine to completion, then closes the pool: each asyncio.run needs its own connections."""

    async def wrapper() -> T:
        try:
            return await coro
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


async def _schema_revision() -> str | None:
    """The applied Alembic revision, or None for an empty database."""
    async with engine.connect() as conn:
        exists = (await conn.execute(text("SELECT to_regclass('alembic_version')"))).scalar_one()
        if exists is None:
            return None
        return (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()


def backup(trigger: str = "manual") -> str:
    return backups.create(trigger, _run(_schema_revision()))


def migrate() -> None:
    """NFR-DEP-03: back up an existing database before applying pending migrations."""
    current = _run(_schema_revision())
    if current is not None and current != migration_head():
        print(f"Schema {current} -> {migration_head()}: taking a pre-migration backup.", flush=True)
        print(f"Backup written to {backup('pre_migration')}", flush=True)
    command.upgrade(alembic_config(), "head")


async def _reset_password(new_password: str) -> None:
    async with SessionLocal() as session:
        user = (await session.execute(text("SELECT id FROM users LIMIT 1"))).first()
        if user is None:
            sys.exit("No owner account exists yet. Open the app to run first-time setup.")
        await session.execute(
            update(User).values(
                password_hash=hash_password(new_password), failed_login_count=0, locked_until=None
            )
        )
        await session.execute(
            update(AuthSession).where(AuthSession.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC))
        )
        session.add(AuditLog(event="password_changed", details={"via": "cli"}))
        await session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(prog="gigboard")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="back up (if needed) and apply migrations")
    sub.add_parser("backup", help="create a verified backup")
    p_verify = sub.add_parser("verify-backup", help="verify a backup by its id (folder name)")
    p_verify.add_argument("backup_id")
    sub.add_parser("reset-password", help="set a new owner password and revoke all sessions")
    args = parser.parse_args()

    if args.command == "migrate":
        migrate()
    elif args.command == "backup":
        backup_id = backup()
        problems = backups.verify(backup_id)
        if problems:
            sys.exit(f"Backup {backup_id} FAILED verification:\n" + "\n".join(problems))
        print(f"Backup {backup_id} verified.")
    elif args.command == "verify-backup":
        problems = backups.verify(args.backup_id)
        if problems:
            sys.exit("\n".join(problems))
        print("Backup verified.")
    else:
        password = getpass.getpass("New password: ")
        if len(password) < MIN_PASSWORD_LENGTH:
            sys.exit(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        if password != getpass.getpass("Repeat password: "):
            sys.exit("Passwords do not match.")
        _run(_reset_password(password))
        print("Password updated; all sessions revoked.")


if __name__ == "__main__":
    main()
