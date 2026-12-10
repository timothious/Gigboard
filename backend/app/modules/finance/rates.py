from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import validation_error
from app.modules.reference import service as reference

RATE_STEP = Decimal("0.00000001")  # rates keep 8 decimals, as stored


async def resolve(
    session: AsyncSession, *, currency: str, base: str, on: date, supplied: Decimal | None, field: str
) -> Decimal:
    """The rate to base stored on a row (BR-07): 1 for the base currency, else the entered rate or the
    latest stored rate on or before the date. Never guessed."""
    if not await reference.currency_enabled(session, currency):
        raise validation_error(field, "Currency is not enabled.")
    if currency == base:
        if supplied not in (None, 1):
            raise validation_error("fx_rate_to_base", "Must be 1 for the base currency.")
        return Decimal(1)
    if supplied is not None:
        return supplied.quantize(RATE_STEP)
    suggestion = await reference.suggest_rate(session, currency, base, on)
    if suggestion is None:
        raise validation_error(
            "fx_rate_to_base", f"Enter a {currency} to {base} exchange rate; none is stored for this date."
        )
    return suggestion.rate
