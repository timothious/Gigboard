"""Showing analytics in another currency than the base one. Figures are always computed in the base
currency from the rates stored on each row; only the final totals are converted, with the latest stored
rate between the two currencies. Nothing is written."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.errors import validation_error
from app.modules.auth.deps import CurrentAuthDep
from app.modules.finance import calc
from app.modules.reference import service as reference
from app.modules.settings import service as settings_service


def convert[T](value: T, factor: Decimal, currency: str) -> T:
    """Scales every Decimal (all money in these responses) and relabels every 'currency' field."""
    if isinstance(value, BaseModel):
        update: dict[str, Any] = {}
        for name in type(value).model_fields:
            item = getattr(value, name)
            update[name] = (
                currency if name == "currency" and isinstance(item, str) else convert(item, factor, currency)
            )
        return value.model_copy(update=update)
    if isinstance(value, Decimal):
        return calc.money(value * factor)  # type: ignore[return-value]
    if isinstance(value, list):
        return [convert(v, factor, currency) for v in value]  # type: ignore[return-value]
    return value


class Display:
    def __init__(self, factor: Decimal, currency: str, base: str) -> None:
        self.factor, self.currency, self.base = factor, currency, base

    def apply[T](self, value: T) -> T:
        return value if self.currency == self.base else convert(value, self.factor, self.currency)


async def _factor(session: AsyncSession, base: str, shown: str, today: date) -> Decimal:
    """How many `shown` units one base unit is worth, from a stored rate in either direction."""
    inverse = await reference.suggest_rate(session, shown, base, today)  # 1 shown = rate base
    if inverse is not None:
        return Decimal(1) / inverse.rate
    direct = await reference.suggest_rate(session, base, shown, today)
    if direct is not None:
        return direct.rate
    raise validation_error(
        "currency", f"No exchange rate between {base} and {shown} is stored. Add one in Settings."
    )


async def resolve(
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: CurrentAuthDep,
    currency: Annotated[str | None, Query(pattern=r"^[A-Z]{3}$", description="Display currency")] = None,
) -> Display:
    values = await settings_service.get_all(session, auth.user)
    base = str(values["base_currency"])
    if currency is None or currency == base:
        return Display(Decimal(1), base, base)
    if not await reference.currency_enabled(session, currency):
        raise validation_error("currency", "Currency is not enabled.")
    return Display(
        await _factor(session, base, currency, clock.today(str(values["timezone"]))), currency, base
    )


DisplayDep = Annotated[Display, Depends(resolve)]
