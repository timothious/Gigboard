"""Data export (FR-143): every table as JSON plus the attachment files in one ZIP, and per-entity CSV.
Secrets never leave: password and token hashes, TOTP secrets and integration credentials are left out."""

import csv
import io
import json
import zipfile
from datetime import UTC, datetime
from typing import IO, Any

from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_config
from app.core.db import Base
from app.modules.activity.service import jsonable
from app.modules.files.models import Attachment
from app.modules.time.service import csv_cell

SKIP_TABLES = {"auth_sessions"}
SECRET_COLUMNS = {
    "users": {"password_hash", "totp_secret_enc", "totp_last_step", "backup_codes"},
    "integrations": {"credentials_enc", "cursor"},
}
CSV_ENTITIES = (
    "clients",
    "leads",
    "proposals",
    "projects",
    "tasks",
    "time_entries",
    "invoices",
    "payments",
    "expenses",
)


def _columns(table: Table) -> list[Any]:
    hidden = SECRET_COLUMNS.get(table.name, set())
    return [c for c in table.columns if c.name not in hidden]


async def _rows(session: AsyncSession, table: Table) -> list[dict[str, Any]]:
    columns = _columns(table)
    result = await session.execute(select(*columns))
    return [{c.name: jsonable(v) for c, v in zip(columns, row, strict=True)} for row in result.all()]


async def write_zip(session: AsyncSession, out: IO[bytes], schema_revision: str | None) -> None:
    files_dir = get_config().files_dir
    counts: dict[str, int] = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for table in Base.metadata.sorted_tables:
            if table.name in SKIP_TABLES:
                continue
            rows = await _rows(session, table)
            counts[table.name] = len(rows)
            archive.writestr(f"data/{table.name}.json", json.dumps(rows, indent=1, default=str))
        stored = (await session.execute(select(Attachment.storage_path).distinct())).scalars()
        for path in stored:
            if (files_dir / path).is_file():
                archive.write(files_dir / path, f"files/{path}")
        manifest = {
            "exported_at": datetime.now(UTC).isoformat(),
            "schema_revision": schema_revision,
            "rows": counts,
        }
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))


async def entity_csv(session: AsyncSession, entity: str) -> str:
    table = Base.metadata.tables[entity]
    columns = _columns(table)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([c.name for c in columns])
    for row in (await session.execute(select(*columns))).all():
        writer.writerow([csv_cell(jsonable(v)) for v in row])
    return buffer.getvalue()
