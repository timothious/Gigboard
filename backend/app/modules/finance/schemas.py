import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, Field

from app.core.http import CurrencyCode, Money, MoneyAmount, MoneyOut, RequestModel, ResponseModel

Rate = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=8)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Reason = Annotated[str, Field(min_length=1, max_length=500)]


def _positive(money: Money) -> Money:
    if money.amount <= 0:
        raise ValueError("Must be greater than zero.")
    return money


PositiveMoney = Annotated[Money, AfterValidator(_positive)]


# --- invoices -----------------------------------------------------------------------------------


class InvoiceItemIn(RequestModel):
    description: Annotated[str, Field(min_length=1, max_length=1000)]
    quantity: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] = Decimal(1)
    unit_price: MoneyAmount
    milestone_id: uuid.UUID | None = None  # bills a milestone of the invoice's project (FR-064)


class InvoiceCreate(RequestModel):
    client_id: uuid.UUID
    project_id: uuid.UUID | None = None
    currency: CurrencyCode | None = None
    items: list[InvoiceItemIn] = []
    discount_amount: MoneyAmount = Decimal(0)
    tax_percent: Percent = Decimal(0)
    notes: str | None = None


class InvoicePatch(RequestModel):
    """Only notes may change once an invoice is issued (BR-15)."""

    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    currency: CurrencyCode | None = None
    items: list[InvoiceItemIn] | None = None
    discount_amount: MoneyAmount | None = None
    tax_percent: Percent | None = None
    notes: str | None = None


class InvoiceIssue(RequestModel):
    issue_date: date | None = None
    due_date: date | None = None
    fx_rate_to_base: Rate | None = None


class VoidIn(RequestModel):
    reason: Reason


class RecalculateIn(RequestModel):
    """Corrects the exchange rate stored on a payment or expense. The change is logged (BR-07)."""

    fx_rate_to_base: Rate
    reason: Reason


class InvoiceItemOut(ResponseModel):
    position: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    milestone_id: uuid.UUID | None
    milestone_title: str | None = None


class InvoiceOut(ResponseModel):
    id: uuid.UUID
    number: str | None
    client_id: uuid.UUID
    client_name: str
    project_id: uuid.UUID | None
    status: str
    overdue: bool
    issue_date: date | None
    due_date: date | None
    currency: str
    subtotal: Decimal
    discount_amount: Decimal
    tax_percent: Decimal
    tax_amount: Decimal
    total: Decimal
    paid: Decimal
    balance: Decimal
    overpaid: bool
    fx_rate_to_base: Decimal | None
    base_total: Decimal | None
    notes: str | None
    pdf_attachment_id: uuid.UUID | None
    voided_at: datetime | None
    void_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    items: list[InvoiceItemOut]


# --- payments -----------------------------------------------------------------------------------


class PaymentCreate(RequestModel):
    invoice_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    platform_id: uuid.UUID | None = None
    amount: PositiveMoney
    platform_fee: MoneyAmount = Decimal(0)
    received_date: date
    method: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    reference: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    fx_rate_to_base: Rate | None = None


class PaymentOut(ResponseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID | None
    project_id: uuid.UUID | None
    client_id: uuid.UUID
    platform_id: uuid.UUID | None
    amount: Decimal
    platform_fee: Decimal
    net_amount: Decimal
    currency: str
    fx_rate_to_base: Decimal
    base_amount: Decimal
    received_date: date
    method: str | None
    reference: str | None
    external_id: str | None
    status: str
    reversed_at: datetime | None
    reversal_reason: str | None
    created_at: datetime


# --- expenses -----------------------------------------------------------------------------------


class ExpenseCreate(RequestModel):
    category_id: uuid.UUID
    project_id: uuid.UUID | None = None
    vendor: Annotated[str, Field(min_length=1, max_length=160)] | None = None
    description: str | None = None
    amount: PositiveMoney
    expense_date: date
    is_billable: bool = False
    fx_rate_to_base: Rate | None = None


class ExpensePatch(RequestModel):
    """The amount and currency are fixed at entry; void and re-enter to correct them."""

    category_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    vendor: Annotated[str, Field(min_length=1, max_length=160)] | None = None
    description: str | None = None
    expense_date: date | None = None
    is_billable: bool | None = None


class ExpenseOut(ResponseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    project_id: uuid.UUID | None
    vendor: str | None
    description: str | None
    amount: Decimal
    currency: str
    fx_rate_to_base: Decimal
    base_amount: Decimal
    expense_date: date
    is_billable: bool
    status: str
    voided_at: datetime | None
    void_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime


# --- revenue and financials ---------------------------------------------------------------------


class RevenueRow(ResponseModel):
    key: str
    label: str
    amount: Decimal


class RevenueSummary(ResponseModel):
    basis: str
    group_by: str
    currency: str
    total: Decimal
    fees: Decimal
    formula: str
    rows: list[RevenueRow]


class ProjectFinancials(ResponseModel):
    currency: str
    budget: MoneyOut | None
    invoiced: Decimal
    paid: Decimal
    fees: Decimal
    expenses: Decimal
    profit: Decimal
    margin_percent: float | None
    outstanding: Decimal
    hours: float
    revenue_per_hour: Decimal | None
    formula: str


class ClientFinancials(ResponseModel):
    total_revenue: Decimal
    outstanding: Decimal
    project_count: int
