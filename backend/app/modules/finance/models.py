import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, VersionMixin

INVOICE_STATUSES = ("draft", "sent", "partially_paid", "paid", "void")
RATE = Numeric(18, 8)


class Invoice(IdMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "invoices"

    number: Mapped[str | None] = mapped_column(String(40), unique=True)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'draft'"))
    issue_date: Mapped[date | None]
    due_date: Mapped[date | None]
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    subtotal: Mapped[Decimal] = mapped_column(server_default=text("0"))
    discount_amount: Mapped[Decimal] = mapped_column(server_default=text("0"))
    tax_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default=text("0"))
    tax_amount: Mapped[Decimal] = mapped_column(server_default=text("0"))
    total: Mapped[Decimal] = mapped_column(server_default=text("0"))
    fx_rate_to_base: Mapped[Decimal | None] = mapped_column(RATE)  # snapshot taken at issue (BR-07)
    base_total: Mapped[Decimal | None]
    notes: Mapped[str | None] = mapped_column(Text)
    pdf_attachment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attachments.id"))
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in INVOICE_STATUSES)})", name="status"),
        CheckConstraint(
            "due_date IS NULL OR issue_date IS NULL OR due_date >= issue_date", name="due_after_issue"
        ),
        CheckConstraint("tax_percent BETWEEN 0 AND 100", name="tax_percent"),
        CheckConstraint("discount_amount >= 0 AND discount_amount <= subtotal", name="discount"),
        CheckConstraint("total = subtotal - discount_amount + tax_amount", name="total"),
        CheckConstraint(
            "status = 'draft' OR (number IS NOT NULL AND issue_date IS NOT NULL AND due_date IS NOT NULL "
            "AND fx_rate_to_base IS NOT NULL AND base_total IS NOT NULL)",
            name="issued_is_complete",
        ),
        CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)", name="void_matches_status"),
        Index("ix_invoices_client_id", "client_id"),
        Index("ix_invoices_project_id", "project_id"),
        Index("ix_invoices_status_due", "status", "due_date"),
    )


class InvoiceItem(IdMixin, Base):
    __tablename__ = "invoice_items"

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    position: Mapped[int]
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default=text("1"))
    unit_price: Mapped[Decimal]
    amount: Mapped[Decimal]
    # Optional link for milestone billing (FR-064). RESTRICT: an invoiced milestone cannot be deleted,
    # because the items of an issued invoice are frozen and cannot be cleared.
    milestone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("milestones.id", ondelete="RESTRICT"))

    __table_args__ = (
        UniqueConstraint("invoice_id", "position"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("unit_price >= 0", name="unit_price"),
        # Half-even rounding in the app can differ from PostgreSQL's round() on exact ties.
        CheckConstraint("abs(amount - quantity * unit_price) <= 0.005", name="amount"),
    )


class Payment(IdMixin, TimestampMixin, Base):
    __tablename__ = "payments"

    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"))
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"))
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"))
    platform_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platforms.id"))
    amount: Mapped[Decimal]  # gross
    platform_fee: Mapped[Decimal] = mapped_column(server_default=text("0"))
    net_amount: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    fx_rate_to_base: Mapped[Decimal] = mapped_column(RATE, server_default=text("1"))
    base_amount: Mapped[Decimal]  # net x rate
    received_date: Mapped[date]
    method: Mapped[str | None] = mapped_column(String(40))
    reference: Mapped[str | None] = mapped_column(String(200))
    external_id: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(Text, server_default=text("'received'"))
    reversed_at: Mapped[datetime | None]
    reversal_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("status IN ('received', 'reversed')", name="status"),
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("platform_fee >= 0 AND platform_fee <= amount", name="platform_fee"),
        CheckConstraint("net_amount = amount - platform_fee", name="net_amount"),
        CheckConstraint("fx_rate_to_base > 0", name="fx_rate"),
        CheckConstraint("(status = 'reversed') = (reversed_at IS NOT NULL)", name="reversed_matches_status"),
        Index(
            "uq_payments_platform_external",
            "platform_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index("ix_payments_project_id", "project_id"),
        Index("ix_payments_client_id", "client_id"),
        Index("ix_payments_invoice_id", "invoice_id"),
        Index("ix_payments_received_date", "received_date", postgresql_where=text("status = 'received'")),
    )


class Expense(IdMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "expenses"

    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"))
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("expense_categories.id"))
    vendor: Mapped[str | None] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    fx_rate_to_base: Mapped[Decimal] = mapped_column(RATE, server_default=text("1"))
    base_amount: Mapped[Decimal]
    expense_date: Mapped[date]
    is_billable: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'recorded'"))
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("status IN ('recorded', 'void')", name="status"),
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("fx_rate_to_base > 0", name="fx_rate"),
        CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)", name="void_matches_status"),
        Index("ix_expenses_project_id", "project_id"),
        Index("ix_expenses_expense_date", "expense_date"),
        Index("ix_expenses_category_id", "category_id"),
    )
