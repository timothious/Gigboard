import uuid
from datetime import date
from typing import Any, TypeVar

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base, ensure_exists
from app.core.errors import AppError, conflict, not_found, validation_error
from app.modules.reference.models import (
    Currency,
    ExchangeRate,
    ServiceCategory,
    Tag,
    Tagging,
)

M = TypeVar("M", bound=Base)


async def list_all[M: Base](session: AsyncSession, model: type[M], order: Any) -> list[M]:
    return list((await session.execute(select(model).order_by(order))).scalars())


async def create[M: Base](session: AsyncSession, row: M) -> M:
    session.add(row)
    await session.commit()
    return row


async def get_or_404[M: Base](session: AsyncSession, model: type[M], id_: uuid.UUID, what: str) -> M:
    row = await session.get(model, id_)
    if row is None:
        raise not_found(what)
    return row


async def patch[M: Base](
    session: AsyncSession, row: M, changes: dict[str, Any], not_null: tuple[str, ...] = ()
) -> M:
    for name in not_null:
        if name in changes and changes[name] is None:
            raise validation_error(name, "Cannot be null.")
    if isinstance(row, ServiceCategory) and changes.get("parent_id") is not None:
        if changes["parent_id"] == row.id:
            raise validation_error("parent_id", "A category cannot be its own parent.")
        await ensure_exists(session, ServiceCategory, changes["parent_id"], "parent_id")
    for key, value in changes.items():
        setattr(row, key, value)
    await session.commit()
    return row


async def delete_unused(session: AsyncSession, row: Base, what: str) -> None:
    """BR-21: a row that is referenced cannot be deleted; deactivate it instead."""
    await session.delete(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("conflict", f"{what} is in use and cannot be deleted. Deactivate it instead.") from exc


# --- currencies and exchange rates ---------------------------------------------------------


async def currency_enabled(session: AsyncSession, code: str) -> bool:
    cur = await session.get(Currency, code)
    return cur is not None and cur.is_enabled


async def patch_currency(
    session: AsyncSession, code: str, changes: dict[str, Any], base_currency: str
) -> Currency:
    cur = await session.get(Currency, code)
    if cur is None:
        raise not_found("Currency")
    if changes.get("is_enabled") is False and code == base_currency:
        raise conflict("conflict", "The base currency cannot be disabled.")
    for key, value in changes.items():
        setattr(cur, key, value)
    await session.commit()
    return cur


async def create_rate(session: AsyncSession, row: ExchangeRate) -> ExchangeRate:
    if row.from_currency == row.to_currency:
        raise validation_error("to_currency", "Must differ from from_currency.")
    for field, code in (("from_currency", row.from_currency), ("to_currency", row.to_currency)):
        if not await currency_enabled(session, code):
            raise validation_error(field, "Currency is not enabled.")
    row.source = "manual"
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "duplicate", "A rate for this currency pair and date already exists.") from exc
    return row


async def suggest_rate(
    session: AsyncSession, from_currency: str, to_currency: str, on: date
) -> ExchangeRate | None:
    stmt = (
        select(ExchangeRate)
        .where(
            ExchangeRate.from_currency == from_currency,
            ExchangeRate.to_currency == to_currency,
            ExchangeRate.rate_date <= on,
        )
        .order_by(ExchangeRate.rate_date.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


# --- tags ----------------------------------------------------------------------------------


async def set_tags(
    session: AsyncSession, entity_type: str, entity_id: uuid.UUID, tag_ids: list[uuid.UUID]
) -> list[Tag]:
    unique_ids = set(tag_ids)
    tags = list((await session.execute(select(Tag).where(Tag.id.in_(unique_ids)))).scalars())
    if len(tags) != len(unique_ids):
        raise validation_error("tag_ids", "One or more tags do not exist.")
    await session.execute(
        delete(Tagging).where(Tagging.entity_type == entity_type, Tagging.entity_id == entity_id)
    )
    session.add_all(Tagging(tag_id=t.id, entity_type=entity_type, entity_id=entity_id) for t in tags)
    await session.commit()
    return sorted(tags, key=lambda t: t.name.lower())
