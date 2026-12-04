from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.modules.finance import calc

cents = st.decimals(min_value=0, max_value=10**9, places=2)
quantities = st.decimals(min_value="0.01", max_value=10**4, places=2)
rates = st.decimals(min_value="0.00000001", max_value=10**4, places=8)
percents = st.decimals(min_value=0, max_value=100, places=2)


def test_rounding_is_half_even_and_known_values() -> None:
    assert calc.money(Decimal("2.665")) == Decimal("2.66")
    assert calc.money(Decimal("2.675")) == Decimal("2.68")
    assert calc.line_amount(Decimal("1.5"), Decimal("19.99")) == Decimal("29.98")
    assert calc.to_base(Decimal("810.00"), Decimal("0.92000000")) == Decimal("745.20")
    totals = calc.invoice_totals([Decimal("1000.00"), Decimal("800.00")], Decimal("100.00"), Decimal("7.5"))
    assert (totals.subtotal, totals.tax, totals.total) == (
        Decimal("1800.00"), Decimal("127.50"), Decimal("1827.50"),
    )  # fmt: skip


def test_invalid_amounts_are_rejected() -> None:
    with pytest.raises(ValueError):
        calc.invoice_totals([Decimal("10.00")], Decimal("10.01"), Decimal(0))
    with pytest.raises(ValueError):
        calc.net_amount(Decimal("10.00"), Decimal("10.01"))


@given(st.lists(cents, max_size=20), cents, percents)
def test_totals_always_add_up(amounts: list[Decimal], discount: Decimal, tax_percent: Decimal) -> None:
    subtotal = sum(amounts, calc.ZERO)
    if discount > subtotal:
        with pytest.raises(ValueError):
            calc.invoice_totals(amounts, discount, tax_percent)
        return
    t = calc.invoice_totals(amounts, discount, tax_percent)
    assert t.total == t.subtotal - t.discount + t.tax  # DB: total = subtotal - discount + tax
    assert t.tax == calc.money(t.tax) and 0 <= t.tax <= t.subtotal - t.discount
    assert t.total.as_tuple().exponent == -2


@given(quantities, cents)
def test_line_amount_is_within_half_a_cent(quantity: Decimal, price: Decimal) -> None:
    assert abs(calc.line_amount(quantity, price) - quantity * price) <= Decimal("0.005")  # DB amount check


@given(cents, cents)
def test_net_plus_fee_is_gross(gross: Decimal, fee: Decimal) -> None:
    if fee > gross:
        with pytest.raises(ValueError):
            calc.net_amount(gross, fee)
    else:
        assert calc.net_amount(gross, fee) + fee == gross


@given(cents, rates)
def test_base_amount_is_monotonic_and_identity_at_rate_one(amount: Decimal, rate: Decimal) -> None:
    assert calc.to_base(amount, Decimal(1)) == amount
    assert calc.to_base(amount, rate) <= calc.to_base(amount + Decimal("0.01"), rate)


@given(cents, cents)
def test_status_and_balance_follow_payments(total: Decimal, paid: Decimal) -> None:
    status = calc.invoice_status(total, paid)
    left = calc.balance(total, paid)
    assert left >= 0 and left + min(paid, total) == total
    assert (status == "paid") == (paid >= total)
    assert (status == "sent") == (paid == 0 and total > 0)
    assert (status == "partially_paid") == (0 < paid < total)
