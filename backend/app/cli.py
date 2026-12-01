"""Admin CLI: python -m app.cli {migrate,backup,verify-backup,reset-password}."""

import argparse
import asyncio
import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

from alembic.config import Config as AlembicConfig
from sqlalchemy import text, update
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import get_config
from app.core.db import SessionLocal, engine
from app.core.security import MIN_PASSWORD_LENGTH, hash_password
from app.main import ALEMBIC_INI, migration_head
from app.modules.auth.models import AuditLog, AuthSession, User

BACKUP_PREFIX = "gigaboard-"
DEFAULT_KEEP = 14
INCOMING = ".incoming"  # in-flight uploads, never part of a backup


def _run[T](coro: Coroutine[Any, Any, T]) -> T:
    """Runs one coroutine to completion, then closes the pool: each asyncio.run needs its own connections."""

    async def wrapper() -> T:
        try:
            return await coro
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


def _pg_env() -> dict[str, str]:
    url = make_url(get_config().database_url)
    env = {**os.environ, "PGHOST": url.host or "localhost", "PGPORT": str(url.port or 5432)}
    env["PGUSER"] = url.username or ""
    env["PGPASSWORD"] = url.password or ""
    env["PGDATABASE"] = url.database or ""
    return env


def _digest(handle: IO[bytes]) -> str:
    digest = hashlib.sha256()
    while chunk := handle.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return _digest(f)


async def _schema_revision() -> str | None:
    """The applied Alembic revision, or None for an empty database."""
    async with engine.connect() as conn:
        exists = (await conn.execute(text("SELECT to_regclass('alembic_version')"))).scalar_one()
        if exists is None:
            return None
        return (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()


def backup(keep: int = DEFAULT_KEEP) -> Path:
    """FR-144 (v0): pg_dump custom format + files archive + checksummed manifest."""
    cfg = get_config()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dest = cfg.backup_dir / f"{BACKUP_PREFIX}{stamp}"
    dest.mkdir(parents=True)
    try:
        subprocess.run(["pg_dump", "-Fc", "-f", str(dest / "db.dump")], env=_pg_env(), check=True)
        attachments: list[str] = []
        with tarfile.open(dest / "files.tar.gz", "w:gz") as tar:
            for path in sorted(cfg.files_dir.rglob("*")) if cfg.files_dir.exists() else []:
                rel = path.relative_to(cfg.files_dir)
                if path.is_file() and INCOMING not in rel.parts:
                    tar.add(path, arcname=str(rel))
                    attachments.append(path.name)
        manifest = {
            "created_at": datetime.now(UTC).isoformat(),
            "schema_revision": _run(_schema_revision()),
            "sha256": {n: _sha256(dest / n) for n in ("db.dump", "files.tar.gz")},
            "attachments": attachments,
        }
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)  # never leave a half-written backup behind
        raise
    for old in sorted(cfg.backup_dir.glob(f"{BACKUP_PREFIX}*"))[:-keep]:
        shutil.rmtree(old)
    return dest


def verify_backup(path: Path) -> list[str]:
    """NFR-REL-04 / NFR-REL-07: checksums, pg_restore --list, and every attachment present and intact."""
    problems: list[str] = []
    manifest = json.loads((path / "manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        if _sha256(path / name) != expected:
            problems.append(f"checksum mismatch: {name}")
    listing = subprocess.run(["pg_restore", "--list", str(path / "db.dump")], capture_output=True)
    if listing.returncode != 0:
        problems.append("pg_restore --list failed")
    found: dict[str, str] = {}
    with tarfile.open(path / "files.tar.gz") as tar:
        for member in tar:
            handle = tar.extractfile(member)
            if handle is not None:
                found[Path(member.name).name] = _digest(handle)
    for sha in manifest["attachments"]:
        if found.get(sha) != sha:
            problems.append(f"attachment missing or corrupt: {sha}")
    return problems


def migrate() -> None:
    """NFR-DEP-03: back up an existing database before applying pending migrations."""
    current = _run(_schema_revision())
    if current is not None and current != migration_head():
        print(f"Schema {current} -> {migration_head()}: taking a pre-migration backup.", flush=True)
        print(f"Backup written to {backup()}", flush=True)
    command.upgrade(AlembicConfig(str(ALEMBIC_INI)), "head")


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
    parser = argparse.ArgumentParser(prog="gigaboard")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="back up (if needed) and apply migrations")
    p_backup = sub.add_parser("backup", help="create a verified backup")
    p_backup.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="backups to retain")
    p_verify = sub.add_parser("verify-backup", help="verify a backup directory")
    p_verify.add_argument("path", type=Path)
    sub.add_parser("reset-password", help="set a new owner password and revoke all sessions")
    args = parser.parse_args()

    if args.command == "migrate":
        migrate()
    elif args.command == "backup":
        dest = backup(args.keep)
        problems = verify_backup(dest)
        if problems:
            sys.exit(f"Backup {dest} FAILED verification:\n" + "\n".join(problems))
        print(f"Backup {dest} verified.")
    elif args.command == "verify-backup":
        problems = verify_backup(args.path)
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
