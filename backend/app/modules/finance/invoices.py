import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any

from fastapi import UploadFile
from sqlalchemy import Select, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.entities import ENTITIES
from app.core.errors import conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.auth.models import User
from app.modules.clients.models import Client
from app.modules.files import service as files
from app.modules.finance import calc, pdf, rates
from app.modules.finance.models import Invoice, InvoiceItem, Payment
from app.modules.finance.schemas import (
    InvoiceCreate,
    InvoiceIssue,
    InvoiceItemIn,
    InvoiceItemOut,
    InvoiceOut,
    InvoicePatch,
)
from app.modules.projects.models import Milestone, Project
from app.modules.reference import service as reference
from app.modules.settings import service as settings_service

OPEN = ("sent", "partially_paid")


async def get(session: AsyncSession, invoice_id: uuid.UUID, *, lock: bool = False) -> Invoice:
    stmt = select(Invoice).where(Invoice.id == invoice_id)
    if lock:
        stmt = stmt.with_for_update()
    invoice = (await session.execute(stmt)).scalar_one_or_none()
    if invoice is None:
        raise not_found("Invoice")
    return invoice


async def _items(session: AsyncSession, invoice_id: uuid.UUID) -> list[InvoiceItem]:
    stmt = select(InvoiceItem).where(InvoiceItem.invoice_id == invoice_id).order_by(InvoiceItem.position)
    return list((await session.execute(stmt)).scalars())


async def paid_by_invoice(session: AsyncSession, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Gross amount received per invoice, in the invoice's own currency (BR-06)."""
    stmt = (
        select(Payment.invoice_id, func.sum(Payment.amount))
        .where(Payment.invoice_id.in_(invoice_ids), Payment.status == "received")
        .group_by(Payment.invoice_id)
    )
    found = {r[0]: r[1] for r in (await session.execute(stmt)).all()}
    return {i: found.get(i, calc.ZERO) for i in invoice_ids}


async def to_out(session: AsyncSession, invoices: list[Invoice], today: date) -> list[InvoiceOut]:
    """Builds outputs for many invoices with three grouped queries."""
    ids = [i.id for i in invoices]
    paid = await paid_by_invoice(session, ids)
    client_ids = {i.client_id for i in invoices}
    names = dict(
        (await session.execute(select(Client.id, Client.name).where(Client.id.in_(client_ids)))).all()
    )
    items: dict[uuid.UUID, list[InvoiceItemOut]] = defaultdict(list)
    stmt = (
        select(InvoiceItem, Milestone.title)
        .outerjoin(Milestone, Milestone.id == InvoiceItem.milestone_id)
        .where(InvoiceItem.invoice_id.in_(ids))
        .order_by(InvoiceItem.position)
    )
    for item, milestone_title in (await session.execute(stmt)).all():
        items[item.invoice_id].append(
            InvoiceItemOut.model_validate(item).model_copy(update={"milestone_title": milestone_title})
        )
    computed = {"client_name", "overdue", "paid", "balance", "overpaid", "items"}
    return [
        InvoiceOut(
            **{f: getattr(i, f) for f in InvoiceOut.model_fields if f not in computed},
            client_name=names[i.client_id],
            overdue=i.status in OPEN and i.due_date is not None and i.due_date < today,
            paid=paid[i.id],
            balance=calc.balance(i.total, paid[i.id]),
            overpaid=paid[i.id] > i.total,
            items=items[i.id],
        )  # fmt: skip
        for i in invoices
    ]


def _record(session: AsyncSession, invoice: Invoice, kind: str, summary: str, changes: Any = None) -> None:
    activity.record(
        session, entity_type="invoice", entity_id=invoice.id, activity_type=kind, summary=summary,
        changes=changes, client_id=invoice.client_id, project_id=invoice.project_id,
    )  # fmt: skip


def _label(invoice: Invoice) -> str:
    return invoice.number or "draft"


async def _check_parties(session: AsyncSession, client_id: uuid.UUID, project_id: uuid.UUID | None) -> None:
    await ensure_exists(session, Client, client_id, "client_id")
    if project_id is not None:
        project = await session.get(Project, project_id)
        if project is None or project.client_id != client_id:
            raise validation_error("project_id", "The project must exist and belong to the invoice's client.")


async def _check_milestones(
    session: AsyncSession, project_id: uuid.UUID | None, milestone_ids: list[uuid.UUID]
) -> None:
    """A line can bill a milestone only of the invoice's own project."""
    if not milestone_ids:
        return
    if project_id is None:
        raise validation_error("items", "Choose the invoice's project to bill a milestone.")
    found = set(
        (await session.execute(select(Milestone.id).where(Milestone.project_id == project_id))).scalars()
    )
    if not set(milestone_ids) <= found:
        raise validation_error("items", "A line refers to a milestone that is not in the invoice's project.")


def _new_rows(invoice_id: uuid.UUID, items: list[InvoiceItemIn]) -> list[InvoiceItem]:
    return [
        InvoiceItem(
            invoice_id=invoice_id,
            position=n,
            description=i.description,
            quantity=i.quantity,
            unit_price=i.unit_price,
            amount=calc.line_amount(i.quantity, i.unit_price),
            milestone_id=i.milestone_id,
        )  # fmt: skip
        for n, i in enumerate(items, start=1)
    ]


def _set_totals(invoice: Invoice, amounts: list[Decimal], discount: Decimal, tax_percent: Decimal) -> None:
    try:
        totals = calc.invoice_totals(amounts, discount, tax_percent)
    except ValueError as exc:
        raise validation_error("discount_amount", str(exc)) from exc
    invoice.subtotal, invoice.discount_amount = totals.subtotal, totals.discount
    invoice.tax_percent, invoice.tax_amount, invoice.total = tax_percent, totals.tax, totals.total


async def _check_currency(session: AsyncSession, code: str) -> None:
    if not await reference.currency_enabled(session, code):
        raise validation_error("currency", "Currency is not enabled.")


async def create(session: AsyncSession, body: InvoiceCreate, *, base_currency: str) -> Invoice:
    await _check_parties(session, body.client_id, body.project_id)
    project = await session.get(Project, body.project_id) if body.project_id else None
    client = await session.get(Client, body.client_id)
    assert client is not None
    currency = body.currency or (project.currency if project else None) or client.default_currency
    currency = currency or base_currency  # BR-24: project, then client, then the base currency
    await _check_currency(session, currency)
    await _check_milestones(session, body.project_id, [i.milestone_id for i in body.items if i.milestone_id])
    invoice = Invoice(
        client_id=body.client_id, project_id=body.project_id, currency=currency, notes=body.notes
    )
    session.add(invoice)
    await session.flush()
    rows = _new_rows(invoice.id, body.items)
    session.add_all(rows)
    _set_totals(invoice, [r.amount for r in rows], body.discount_amount, body.tax_percent)
    _record(session, invoice, "created", f"Invoice draft created: {invoice.currency} {invoice.total}")
    await session.commit()
    return invoice


async def update(
    session: AsyncSession, invoice: Invoice, body: InvoicePatch, if_match: str | None
) -> Invoice:
    check_if_match(if_match, invoice.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "client_id", "currency", "items", "discount_amount", "tax_percent")
    if invoice.status != "draft" and set(changes) - {"notes"}:  # BR-15 (the database also enforces it)
        raise conflict(
            "invoice_locked", "An issued invoice can only change its notes. Void it and issue a new one."
        )
    tracked = ("client_id", "project_id", "currency", "discount_amount", "tax_percent", "notes", "total")
    old = activity.snapshot(invoice, tracked)
    if invoice.status == "draft":
        await _check_parties(
            session,
            changes.get("client_id", invoice.client_id),
            changes.get("project_id", invoice.project_id),
        )
        if "currency" in changes:
            await _check_currency(session, changes["currency"])
        final_project = changes.get("project_id", invoice.project_id)
        if "items" in changes:
            await _check_milestones(
                session, final_project, [i.milestone_id for i in body.items or [] if i.milestone_id]
            )
            await session.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id == invoice.id))
            rows = _new_rows(invoice.id, body.items or [])
            session.add_all(rows)
            amounts = [r.amount for r in rows]
        else:
            existing = await _items(session, invoice.id)
            if "project_id" in changes:  # the billed milestones must belong to the new project too
                await _check_milestones(
                    session, final_project, [i.milestone_id for i in existing if i.milestone_id]
                )
            amounts = [i.amount for i in existing]
        for key in ("client_id", "project_id", "currency"):
            if key in changes:
                setattr(invoice, key, changes[key])
        _set_totals(
            invoice, amounts,
            changes.get("discount_amount", invoice.discount_amount),
            changes.get("tax_percent", invoice.tax_percent),
        )  # fmt: skip
    if "notes" in changes:
        invoice.notes = changes["notes"]
    diff = activity.diff(old, activity.snapshot(invoice, tracked))
    if diff or "items" in changes:
        invoice.touch()
        _record(session, invoice, "updated", f"Invoice updated: {_label(invoice)}", diff)
    await session.commit()
    return invoice


async def delete_draft(session: AsyncSession, invoice: Invoice) -> None:
    if invoice.status != "draft":
        raise conflict("invoice_locked", "Only a draft can be deleted. Void an issued invoice instead.")
    _record(session, invoice, "deleted", "Invoice draft deleted")
    await session.delete(invoice)
    await session.commit()


async def issue(
    session: AsyncSession,
    invoice_id: uuid.UUID,
    body: InvoiceIssue,
    *,
    user: User,
    tz: str,
    base_currency: str,
) -> Invoice:
    """Allocates the number, freezes the invoice and stores its PDF in one transaction (FR-094..096)."""
    invoice = await get(session, invoice_id, lock=True)
    if invoice.status != "draft":
        raise conflict("invalid_state", "Only a draft can be issued.")
    items = await _items(session, invoice.id)
    if not items or invoice.total <= 0:
        raise validation_error("items", "Add at least one line with an amount above zero.")
    profile = await settings_service.get_business_profile(session, user)
    issue_date = body.issue_date or clock.today(tz)
    due_date = body.due_date or issue_date + timedelta(days=profile.default_payment_terms_days)
    if due_date < issue_date:
        raise validation_error("due_date", "Must not be before issue_date.")
    rate = await rates.resolve(
        session, currency=invoice.currency, base=base_currency, on=issue_date,
        supplied=body.fx_rate_to_base, field="currency",
    )  # fmt: skip
    invoice.number = await settings_service.allocate_invoice_number(session, user, issue_date.year)
    invoice.issue_date, invoice.due_date, invoice.fx_rate_to_base = issue_date, due_date, rate
    invoice.base_total = calc.to_base(invoice.total, rate)
    invoice.status = "sent"
    invoice.touch()
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict(
            "duplicate", "That invoice number was already used. Raise the next invoice number in Settings."
        ) from exc
    client = await session.get(Client, invoice.client_id)
    assert client is not None
    document = UploadFile(
        BytesIO(pdf.invoice_pdf(invoice, items, client, profile)), filename=f"{invoice.number}.pdf"
    )
    attachment = await files.store_upload(
        session, ENTITIES["invoices"], invoice, document, user, commit=False
    )
    invoice.pdf_attachment_id = attachment.id
    _record(
        session, invoice, "issued", f"Invoice {invoice.number} issued: {invoice.currency} {invoice.total}",
        {"status": {"old": "draft", "new": "sent"}},
    )  # fmt: skip
    await session.commit()
    return invoice


async def draft_preview(session: AsyncSession, invoice: Invoice, user: User) -> bytes:
    client = await session.get(Client, invoice.client_id)
    assert client is not None
    profile = await settings_service.get_business_profile(session, user)
    return pdf.invoice_pdf(invoice, await _items(session, invoice.id), client, profile)


async def void(session: AsyncSession, invoice_id: uuid.UUID, reason: str) -> Invoice:
    invoice = await get(session, invoice_id, lock=True)
    if invoice.status == "draft":
        raise conflict("invalid_state", "A draft was never issued. Delete it instead.")
    if invoice.status == "void":
        raise conflict("invalid_state", "The invoice is already void.")
    if (await paid_by_invoice(session, [invoice.id]))[invoice.id] > 0:
        raise conflict(
            "has_payments", "Reverse the payments recorded against this invoice before voiding it."
        )
    old = invoice.status
    invoice.status, invoice.voided_at, invoice.void_reason = "void", clock.now(), reason
    invoice.touch()
    _record(
        session, invoice, "voided", f"Invoice {_label(invoice)} voided: {reason}",
        {"status": {"old": old, "new": "void"}},
    )  # fmt: skip
    await session.commit()
    return invoice


def refresh_status(session: AsyncSession, invoice: Invoice, paid: Decimal) -> None:
    """Re-derives the status from the payments in the caller's transaction (BR-06)."""
    if invoice.status not in (*OPEN, "paid"):
        return
    status = calc.invoice_status(invoice.total, paid)
    if status != invoice.status:
        old, invoice.status = invoice.status, status
        invoice.touch()
        _record(
            session, invoice, "status_changed", f"Invoice {invoice.number} is now {status}",
            {"status": {"old": old, "new": status}},
        )  # fmt: skip


def list_stmt(
    *, q: str | None, status: str | None, client_id: uuid.UUID | None, project_id: uuid.UUID | None,
    due_lte: date | None, overdue_on: date | None,
) -> Select[Any]:  # fmt: skip
    stmt = select(Invoice)
    if status:
        stmt = stmt.where(Invoice.status.in_(status.split(",")))
    if client_id:
        stmt = stmt.where(Invoice.client_id == client_id)
    if project_id:
        stmt = stmt.where(Invoice.project_id == project_id)
    if due_lte:
        stmt = stmt.where(Invoice.due_date <= due_lte)
    if overdue_on:
        stmt = stmt.where(Invoice.status.in_(OPEN), Invoice.due_date < overdue_on)
    if q:
        stmt = stmt.where(Invoice.number.ilike(like_pattern(q)))
    return stmt


def open_balances() -> Any:
    """(client_id, project_id, balance_base) for every issued invoice that is not fully paid."""
    paid = (
        select(Payment.invoice_id, func.sum(Payment.amount).label("paid"))
        .where(Payment.status == "received", Payment.invoice_id.is_not(None))
        .group_by(Payment.invoice_id)
        .subquery()
    )
    return (
        select(
            Invoice.client_id,
            Invoice.project_id,
            ((Invoice.total - func.coalesce(paid.c.paid, 0)) * Invoice.fx_rate_to_base).label("balance_base"),
        )
        .outerjoin(paid, paid.c.invoice_id == Invoice.id)
        .where(Invoice.status.in_(OPEN))
    )


async def calendar_items(session: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    stmt = (
        select(Invoice, Client.name)
        .join(Client, Client.id == Invoice.client_id)
        .where(Invoice.status.in_(OPEN), Invoice.due_date.between(start, end))
    )
    return [
        {"type": "invoice", "entity_type": "invoice", "id": i.id, "title": f"{i.number} due ({name})",
         "date": i.due_date, "status": i.status, "project_id": i.project_id}
        for i, name in (await session.execute(stmt)).all()
    ]  # fmt: skip


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    stmt = (
        select(Invoice, Client.name)
        .join(Client, Client.id == Invoice.client_id)
        .where(Invoice.number.ilike(like_pattern(q)))
        .order_by(Invoice.created_at.desc())
        .limit(limit)
    )
    return [
        {"type": "invoice", "id": i.id, "title": i.number, "subtitle": f"{name} · {i.status}"}
        for i, name in (await session.execute(stmt)).all()
    ]
