import math
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Annotated, Any, TypeVar

from fastapi import Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.errors import AppError, validation_error

T = TypeVar("T")

CURRENCY_PATTERN = r"^[A-Z]{3}$"
CurrencyCode = Annotated[str, Field(pattern=CURRENCY_PATTERN)]
MoneyAmount = Annotated[Decimal, Field(max_digits=14, decimal_places=2, ge=0)]


class RequestModel(BaseModel):
    """Request bodies reject unknown fields (422) and strip whitespace."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Money(RequestModel):
    amount: MoneyAmount
    currency: CurrencyCode

    @field_validator("amount", mode="before")
    @classmethod
    def _no_floats(cls, v: Any) -> Any:
        if isinstance(v, float):
            raise ValueError("Send money as a decimal string, not a float.")
        return v


class MoneyOut(ResponseModel):
    amount: Decimal
    currency: str


def money_out(amount: Decimal | None, currency: str | None) -> MoneyOut | None:
    if amount is None or currency is None:
        return None
    return MoneyOut(amount=amount, currency=currency)


class PageParams:
    def __init__(
        self,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
        sort: str | None = None,
    ) -> None:
        self.page = page
        self.page_size = page_size
        self.sort = sort


class Page[T](ResponseModel):
    items: list[T]
    page: int
    page_size: int
    total: int
    total_pages: int


def apply_sort(
    stmt: Select[Any],
    sort: str | None,
    allowed: dict[str, InstrumentedAttribute[Any]],
    default: Sequence[Any],
) -> Select[Any]:
    """Comma-separated sort keys, '-' prefix = descending. Keys are allow-listed."""
    if not sort:
        return stmt.order_by(*default)
    clauses = []
    for key in sort.split(","):
        key = key.strip()
        name = key.lstrip("-")
        if name not in allowed:
            raise AppError(400, "bad_request", f"Cannot sort by '{name}'.")
        column = allowed[name]
        clauses.append(column.desc() if key.startswith("-") else column.asc())
    # Stable tiebreak so pages never overlap.
    return stmt.order_by(*clauses, *default[-1:])


async def paginate(
    session: AsyncSession, stmt: Select[Any], params: PageParams
) -> tuple[list[Any], int, int]:
    """Returns (rows, total, total_pages) for the already filtered and sorted statement."""
    total = (
        await session.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))
    ).scalar_one()
    rows = (
        await session.execute(stmt.limit(params.page_size).offset((params.page - 1) * params.page_size))
    ).all()
    return list(rows), total, math.ceil(total / params.page_size)


def like_pattern(q: str) -> str:
    """Escape LIKE wildcards in user search text."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"


def set_etag(response: Response, version: int) -> None:
    response.headers["ETag"] = f'"{version}"'


def check_if_match(if_match: str | None, version: int) -> None:
    """NFR-DI-04: when the client sends If-Match, a stale version is a 409."""
    if if_match is None:
        return
    if if_match.strip().strip('"') != str(version):
        raise AppError(409, "version_conflict", "The record was modified by someone else.")


def require_fields(data: dict[str, Any], *names: str) -> None:
    """Reject explicit nulls for NOT NULL columns in PATCH bodies."""
    for name in names:
        if name in data and data[name] is None:
            raise validation_error(name, "Cannot be null.")
