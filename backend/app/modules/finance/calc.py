"""Pure money arithmetic (BR-06, BR-07, BR-15). Everything rounds half-even to cents, once per figure."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
HUNDRED = Decimal(100)


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_EVEN)


def line_amount(quantity: Decimal, unit_price: Decimal) -> Decimal:
    return money(quantity * unit_price)


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal


def invoice_totals(amounts: Iterable[Decimal], discount: Decimal, tax_percent: Decimal) -> Totals:
    """total = subtotal - discount + tax, where tax is charged on the discounted subtotal."""
    subtotal = sum(amounts, ZERO)
    if discount > subtotal:
        raise ValueError("The discount cannot exceed the subtotal.")
    taxable = subtotal - discount
    tax = money(taxable * tax_percent / HUNDRED)
    return Totals(subtotal, discount, tax, taxable + tax)


def net_amount(gross: Decimal, fee: Decimal) -> Decimal:
    if fee > gross:
        raise ValueError("The platform fee cannot exceed the amount.")
    return gross - fee


def to_base(amount: Decimal, rate: Decimal) -> Decimal:
    """Converts with the rate stored on the row (BR-07); the base currency itself uses rate 1."""
    return money(amount * rate)


def balance(total: Decimal, paid: Decimal) -> Decimal:
    """Money still owed; an overpayment is reported separately (BR-06), never as a negative balance."""
    return max(total - paid, ZERO)


def invoice_status(total: Decimal, paid: Decimal) -> str:
    """Status of an issued, non-void invoice from the gross payments received (BR-06)."""
    if paid >= total:
        return "paid"
    return "partially_paid" if paid > 0 else "sent"
