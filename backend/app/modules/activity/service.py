import base64
import uuid
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.http import like_pattern
from app.modules.activity.models import Activity


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal | uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def snapshot(obj: Any, fields: Iterable[str]) -> dict[str, Any]:
    return {f: jsonable(getattr(obj, f)) for f in fields}


def diff(old: Mapping[str, Any], new: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {k: {"old": old[k], "new": new[k]} for k in new if old.get(k) != new[k]}


def record(
    session: AsyncSession,
    *,
    entity_type: str,
    entity_id: uuid.UUID,
    activity_type: str,
    summary: str,
    changes: dict[str, Any] | None = None,
    actor: str = "user",
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> None:
    """Adds an activity to the caller's transaction (FR-111). The caller commits."""
    session.add(
        Activity(
            entity_type=entity_type,
            entity_id=entity_id,
            activity_type=activity_type,
            summary=summary[:300],
            changes=changes or None,
            actor=actor,
            client_id=client_id,
            project_id=project_id,
        )
    )


def _encode_cursor(row: Activity) -> str:
    return base64.urlsafe_b64encode(f"{row.occurred_at.isoformat()}|{row.id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, id_ = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), uuid.UUID(id_)
    except ValueError as exc:
        raise AppError(400, "bad_request", "Invalid cursor.") from exc


async def list_activities(
    session: AsyncSession,
    *,
    limit: int = 25,
    cursor: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    entity_types: list[str] | None = None,
    activity_types: list[str] | None = None,
    entity_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    q: str | None = None,
) -> tuple[list[Activity], str | None]:
    stmt = select(Activity)
    if date_from:
        stmt = stmt.where(Activity.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(Activity.occurred_at <= date_to)
    if entity_types:
        stmt = stmt.where(Activity.entity_type.in_(entity_types))
    if activity_types:
        stmt = stmt.where(Activity.activity_type.in_(activity_types))
    if entity_id:
        stmt = stmt.where(Activity.entity_id == entity_id)
    if client_id:
        stmt = stmt.where(Activity.client_id == client_id)
    if project_id:
        stmt = stmt.where(Activity.project_id == project_id)
    if q:
        stmt = stmt.where(Activity.summary.ilike(like_pattern(q)))
    if cursor:
        ts, id_ = _decode_cursor(cursor)
        stmt = stmt.where(or_(Activity.occurred_at < ts, and_(Activity.occurred_at == ts, Activity.id < id_)))
    stmt = stmt.order_by(Activity.occurred_at.desc(), Activity.id.desc()).limit(limit + 1)
    rows = list((await session.execute(stmt)).scalars())
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return rows[:limit], next_cursor
