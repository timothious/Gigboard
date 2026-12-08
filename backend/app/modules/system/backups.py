"""Backups on disk (FR-144, NFR-REL-03/04/07): pg_dump custom format plus an archive of the attachment
store, with a checksummed manifest, optional encryption, verification, retention and restore.

The backup folder is the source of truth, not a database table: a restore replaces the database, and it
must not forget the backups made after the one being restored."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Any

from sqlalchemy.engine import make_url

from app.core import crypto
from app.core.config import get_config

PREFIX = "gigboard-"
NAME = re.compile(r"^gigboard-\d{8}T\d{6}Z$")
INCOMING = ".incoming"  # in-flight uploads, never part of a backup
PARTS = ("db.dump", "files.tar.gz")
KEEP_DAYS = 14
KEEP_WEEKS = 8
STALE = timedelta(hours=1)


class BackupError(Exception):
    pass


def pg_env() -> dict[str, str]:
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


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return _digest(f)


def path_of(backup_id: str) -> Path:
    """The folder of a backup. The id must match a strict pattern, so it can never escape the folder."""
    if not NAME.fullmatch(backup_id):
        raise BackupError("Unknown backup.")
    path = get_config().backup_dir / backup_id
    if not path.is_dir():
        raise BackupError("Unknown backup.")
    return path


def _stored_name(part: str, encrypted: bool) -> str:
    return f"{part}.enc" if encrypted else part


def create(trigger: str, schema_revision: str | None, *, encrypt: bool = False) -> str:
    """Writes a new backup and returns its id. A failed backup leaves nothing behind."""
    cfg = get_config()
    cfg.backup_dir.mkdir(parents=True, exist_ok=True)
    for _ in range(
        3
    ):  # ids have one-second resolution: a second backup in the same second waits for the next
        backup_id = f"{PREFIX}{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
        dest = cfg.backup_dir / backup_id
        try:
            dest.mkdir()
            break
        except FileExistsError:
            time.sleep(1)
    else:
        raise BackupError("Another backup is being written. Try again in a moment.")
    try:
        plain = {"db.dump": dest / "db.dump", "files.tar.gz": dest / "files.tar.gz"}
        subprocess.run(
            ["pg_dump", "-Fc", "-f", str(plain["db.dump"])], env=pg_env(), check=True, capture_output=True
        )
        attachments: list[str] = []
        with tarfile.open(plain["files.tar.gz"], "w:gz") as tar:
            for path in sorted(cfg.files_dir.rglob("*")) if cfg.files_dir.exists() else []:
                rel = path.relative_to(cfg.files_dir)
                if path.is_file() and INCOMING not in rel.parts:
                    tar.add(path, arcname=str(rel))
                    attachments.append(path.name)
        if encrypt:
            for part, path in plain.items():
                crypto.encrypt_file(path, dest / _stored_name(part, True))
                path.unlink()
        stored = [_stored_name(p, encrypt) for p in PARTS]
        manifest = {
            "id": backup_id,
            "created_at": datetime.now(UTC).isoformat(),
            "trigger": trigger,
            "schema_revision": schema_revision,
            "encrypted": encrypt,
            "sha256": {n: sha256(dest / n) for n in stored},
            "attachments": attachments,
            "size_bytes": sum((dest / n).stat().st_size for n in stored),
        }
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(dest, ignore_errors=True)
        raise BackupError(f"pg_dump failed: {exc.stderr.decode(errors='replace').strip()[:300]}") from exc
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)  # never leave a half-written backup behind
        raise
    return backup_id


def manifest(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((path / "manifest.json").read_text())
    return result


@contextmanager
def plain_parts(path: Path) -> Iterator[dict[str, Path]]:
    """The unencrypted dump and archive of a backup; encrypted ones are decrypted into a temporary folder."""
    info = manifest(path)
    if not info.get("encrypted"):
        yield {p: path / p for p in PARTS}
        return
    with tempfile.TemporaryDirectory(prefix="gigboard-restore-") as tmp:
        parts = {p: Path(tmp) / p for p in PARTS}
        for part, target in parts.items():
            crypto.decrypt_file(path / _stored_name(part, True), target)
        yield parts


def verify(backup_id: str) -> list[str]:
    """Checksums, pg_restore --list and every attachment present and intact. The result is remembered."""
    path = path_of(backup_id)
    problems: list[str] = []
    info = manifest(path)
    for name, expected in info["sha256"].items():
        if not (path / name).is_file() or sha256(path / name) != expected:
            problems.append(f"checksum mismatch: {name}")
    if not problems:
        try:
            with plain_parts(path) as parts:
                listing = subprocess.run(["pg_restore", "--list", str(parts["db.dump"])], capture_output=True)
                if listing.returncode != 0:
                    problems.append("pg_restore cannot read the database dump")
                found: dict[str, str] = {}
                with tarfile.open(parts["files.tar.gz"]) as tar:
                    for member in tar:
                        handle = tar.extractfile(member)
                        if handle is not None:
                            found[Path(member.name).name] = _digest(handle)
                problems += [
                    f"attachment missing or corrupt: {s}" for s in info["attachments"] if found.get(s) != s
                ]
        except ValueError as exc:
            problems.append(str(exc))
    (path / "verified.json").write_text(
        json.dumps({"verified_at": datetime.now(UTC).isoformat(), "ok": not problems, "problems": problems})
    )
    return problems


def listing() -> list[dict[str, Any]]:
    """Every backup folder, newest first, with its manifest and last verification."""
    root = get_config().backup_dir
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob(f"{PREFIX}*"), reverse=True) if root.exists() else []:
        if not NAME.fullmatch(path.name) or not path.is_dir():
            continue
        row: dict[str, Any] = {"id": path.name}
        if (path / "manifest.json").is_file():
            row.update(manifest(path), status="ready")
            verified = path / "verified.json"
            row["verification"] = json.loads(verified.read_text()) if verified.is_file() else None
        else:
            age = datetime.now(UTC) - datetime.fromtimestamp(path.stat().st_mtime, UTC)
            row["status"] = "incomplete" if age > STALE else "running"
        rows.append(row)
    return rows


def created_at(backup_id: str) -> datetime:
    return datetime.strptime(backup_id.removeprefix(PREFIX), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def expired(backup_ids: list[str], now: datetime) -> list[str]:
    """Retention (AC-SET-06): everything from the last 14 days, then the newest backup of each of the 8
    ISO weeks before that. The newest backup is always kept."""
    newest_first = sorted(backup_ids, key=created_at, reverse=True)
    keep = set(newest_first[:1])
    weeks: set[tuple[int, int]] = set()
    for backup_id in newest_first:
        when = created_at(backup_id)
        if now - when <= timedelta(days=KEEP_DAYS):
            keep.add(backup_id)
            continue
        week = when.isocalendar()[:2]
        if week not in weeks and len(weeks) < KEEP_WEEKS:
            weeks.add(week)
            keep.add(backup_id)
    return [b for b in newest_first if b not in keep]


def prune(now: datetime) -> list[str]:
    ready = [r["id"] for r in listing() if r["status"] in ("ready", "incomplete")]
    gone = expired(ready, now)
    for backup_id in gone:
        shutil.rmtree(get_config().backup_dir / backup_id)
    return gone


def restore_database(backup_id: str) -> None:
    """Replaces the whole database with the backup's, in one transaction (all or nothing)."""
    with plain_parts(path_of(backup_id)) as parts:
        result = subprocess.run(
            [
                "pg_restore",
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-privileges",
                "--single-transaction",
                "--exit-on-error",
                "-d",
                pg_env()["PGDATABASE"],
                str(parts["db.dump"]),
            ],
            env=pg_env(),
            capture_output=True,
        )
        if result.returncode != 0:
            raise BackupError(f"pg_restore failed: {result.stderr.decode(errors='replace').strip()[:300]}")


def restore_files(backup_id: str) -> None:
    """Puts back every stored attachment. Files are named by their hash, so existing ones are identical."""
    files_dir = get_config().files_dir
    files_dir.mkdir(parents=True, exist_ok=True)
    with plain_parts(path_of(backup_id)) as parts, tarfile.open(parts["files.tar.gz"]) as tar:
        tar.extractall(files_dir, filter="data")  # the data filter refuses absolute paths and '..'


def zip_backup(backup_id: str, out: IO[bytes]) -> None:
    path = path_of(backup_id)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        for name in ("manifest.json", *manifest(path)["sha256"]):
            archive.write(path / name, name)


def import_zip(source: IO[bytes]) -> str:
    """Adds a downloaded backup back into the folder, for example on a new machine. Only the expected
    file names are accepted, and the backup is verified before it is listed as usable."""
    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise BackupError("This is not a Gigboard backup file.") from exc
    with archive:
        names = set(archive.namelist())
        info = json.loads(archive.read("manifest.json")) if "manifest.json" in names else None
        allowed = {n for p in PARTS for n in (p, f"{p}.enc")}
        parts = set(info.get("sha256", {})) if info else set()
        if info is None or not parts <= allowed or parts | {"manifest.json"} != names:
            raise BackupError("This is not a Gigboard backup file.")
        backup_id = str(info.get("id", ""))
        if not NAME.fullmatch(backup_id):
            raise BackupError("This is not a Gigboard backup file.")
        dest = get_config().backup_dir / backup_id
        if dest.exists():
            raise BackupError("That backup is already here.")
        dest.mkdir(parents=True)
        for name in names:
            with archive.open(name) as member, (dest / name).open("wb") as out:
                shutil.copyfileobj(member, out)
    return backup_id
