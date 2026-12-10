import uuid
from datetime import date
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import AppError, conflict, not_found, validation_error
from app.modules.activity import service as activity
from app.modules.clients.models import Client
from app.modules.finance import calc, invoices, rates
from app.modules.finance.models import Payment
from app.modules.finance.schemas import PaymentCreate, RecalculateIn
from app.modules.projects.models import Project
from app.modules.reference.models import Platform


async def get(session: AsyncSession, payment_id: uuid.UUID, *, lock: bool = False) -> Payment:
    stmt = select(Payment).where(Payment.id == payment_id)
    if lock:
        stmt = stmt.with_for_update()
    payment = (await session.execute(stmt)).scalar_one_or_none()
    if payment is None:
        raise not_found("Payment")
    return payment


def _record(session: AsyncSession, payment: Payment, kind: str, summary: str) -> None:
    activity.record(
        session, entity_type="payment", entity_id=payment.id, activity_type=kind, summary=summary,
        client_id=payment.client_id, project_id=payment.project_id,
    )  # fmt: skip


async def create(session: AsyncSession, body: PaymentCreate, *, base_currency: str) -> Payment:
    """FR-090..092: the payment, its invoice status and its activity commit together (NFR-DI-03)."""
    amount, currency = body.amount.amount, body.amount.currency
    invoice = None
    if body.invoice_id:
        invoice = await invoices.get(session, body.invoice_id, lock=True)
        if invoice.status not in (*invoices.OPEN, "paid"):
            raise conflict(
                "invalid_state", "Payments can only be recorded against an issued, non-void invoice."
            )
        if currency != invoice.currency:
            raise validation_error("amount.currency", "Must match the invoice currency.")
    project = await session.get(Project, body.project_id) if body.project_id else None
    if body.project_id and project is None:
        raise validation_error("project_id", "Referenced record does not exist.")
    if invoice and project and invoice.project_id not in (None, project.id):
        raise validation_error("project_id", "Does not match the invoice's project.")
    derived = invoice.client_id if invoice else (project.client_id if project else None)
    if body.client_id and derived and body.client_id != derived:
        raise validation_error("client_id", "Does not match the invoice or project.")
    client_id = body.client_id or derived
    if client_id is None:
        raise validation_error("client_id", "Required when no invoice or project is given.")
    await ensure_exists(session, Client, client_id, "client_id")
    await ensure_exists(session, Platform, body.platform_id, "platform_id")
    project_id = body.project_id or (invoice.project_id if invoice else None)
    if project is None and project_id:
        project = await session.get(Project, project_id)
    platform_id = body.platform_id or (project.platform_id if project else None)
    rate = await rates.resolve(
        session, currency=currency, base=base_currency, on=body.received_date,
        supplied=body.fx_rate_to_base, field="amount.currency",
    )  # fmt: skip
    try:
        net = calc.net_amount(amount, body.platform_fee)
    except ValueError as exc:
        raise validation_error("platform_fee", str(exc)) from exc
    payment = Payment(
        invoice_id=body.invoice_id, project_id=project_id, client_id=client_id, platform_id=platform_id,
        amount=amount, platform_fee=body.platform_fee, net_amount=net, currency=currency,
        fx_rate_to_base=rate, base_amount=calc.to_base(net, rate), received_date=body.received_date,
        method=body.method, reference=body.reference, external_id=body.external_id,
    )  # fmt: skip
    session.add(payment)
    await session.flush()
    if invoice:
        paid = (await invoices.paid_by_invoice(session, [invoice.id]))[invoice.id]
        invoices.refresh_status(session, invoice, paid)
    _record(session, payment, "payment_received", f"Payment received: {currency} {amount}")
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            409, "duplicate", "A payment with this platform and external id already exists."
        ) from exc
    return payment


async def reverse(session: AsyncSession, payment_id: uuid.UUID, reason: str) -> Payment:
    """BR-13: payments are never deleted. A reversed payment stops counting everywhere."""
    payment = await get(session, payment_id, lock=True)
    if payment.status == "reversed":
        raise conflict("invalid_state", "The payment is already reversed.")
    payment.status, payment.reversed_at, payment.reversal_reason = "reversed", clock.now(), reason
    await session.flush()
    if payment.invoice_id:
        invoice = await invoices.get(session, payment.invoice_id, lock=True)
        paid = (await invoices.paid_by_invoice(session, [invoice.id]))[invoice.id]
        invoices.refresh_status(session, invoice, paid)
    _record(
        session,
        payment,
        "payment_reversed",
        f"Payment reversed: {payment.currency} {payment.amount}: {reason}",
    )
    await session.commit()
    return payment


def list_stmt(
    *, invoice_id: uuid.UUID | None, project_id: uuid.UUID | None, client_id: uuid.UUID | None,
    platform_id: uuid.UUID | None, status: str | None, date_from: date | None, date_to: date | None,
) -> Select[Any]:  # fmt: skip
    stmt = select(Payment)
    for column, value in (
        (Payment.invoice_id, invoice_id),
        (Payment.project_id, project_id),
        (Payment.client_id, client_id),
        (Payment.platform_id, platform_id),
        (Payment.status, status),
    ):
        if value:
            stmt = stmt.where(column == value)
    if date_from:
        stmt = stmt.where(Payment.received_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.received_date <= date_to)
    return stmt


async def recalculate(
    session: AsyncSession, payment_id: uuid.UUID, body: RecalculateIn, *, base_currency: str
) -> Payment:
    """BR-07: the stored rate changes only through this explicit, logged action."""
    payment = await get(session, payment_id, lock=True)
    if payment.status != "received":
        raise conflict("invalid_state", "A reversed payment cannot be recalculated.")
    if payment.currency == base_currency:
        raise validation_error("fx_rate_to_base", "A payment in the base currency has no exchange rate.")
    old_rate, old_base = payment.fx_rate_to_base, payment.base_amount
    payment.fx_rate_to_base = body.fx_rate_to_base.quantize(rates.RATE_STEP)
    payment.base_amount = calc.to_base(payment.net_amount, body.fx_rate_to_base)
    activity.record(
        session, entity_type="payment", entity_id=payment.id, activity_type="rate_recalculated",
        summary=f"Exchange rate changed to {body.fx_rate_to_base}: {body.reason}",
        changes={
            "fx_rate_to_base": {"old": str(old_rate), "new": str(payment.fx_rate_to_base)},
            "base_amount": {"old": str(old_base), "new": str(payment.base_amount)},
        },
        client_id=payment.client_id, project_id=payment.project_id,
    )  # fmt: skip
    await session.commit()
    return payment
