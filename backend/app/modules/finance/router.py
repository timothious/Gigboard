import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.errors import AppError
from app.core.http import Page, PageParams, apply_sort, paginate, set_etag
from app.modules.auth.deps import CurrentAuthDep
from app.modules.files import service as files
from app.modules.finance import expenses, invoices, payments, revenue
from app.modules.finance.display import DisplayDep
from app.modules.finance.models import Expense, Invoice, Payment
from app.modules.finance.schemas import (
    ExpenseCreate,
    ExpenseOut,
    ExpensePatch,
    InvoiceCreate,
    InvoiceIssue,
    InvoiceOut,
    InvoicePatch,
    PaymentCreate,
    PaymentOut,
    ProjectFinancials,
    RecalculateIn,
    RevenueSummary,
    VoidIn,
)
from app.modules.projects import service as projects
from app.modules.settings import service as settings_service

router = APIRouter(tags=["finance"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]
DateFrom = Annotated[date | None, Query(alias="from")]
DateTo = Annotated[date | None, Query(alias="to")]

INVOICE_SORT = {
    "number": Invoice.number,
    "status": Invoice.status,
    "issue_date": Invoice.issue_date,
    "due_date": Invoice.due_date,
    "total": Invoice.total,
    "created_at": Invoice.created_at,
}
PAYMENT_SORT = {
    "received_date": Payment.received_date,
    "amount": Payment.amount,
    "created_at": Payment.created_at,
}
EXPENSE_SORT = {
    "expense_date": Expense.expense_date,
    "amount": Expense.amount,
    "created_at": Expense.created_at,
}


async def _base(session: AsyncSession, auth: CurrentAuthDep) -> str:
    return str(await settings_service.get_value(session, auth.user, "base_currency"))


async def _today(session: AsyncSession, auth: CurrentAuthDep) -> date:
    return clock.today(await settings_service.get_value(session, auth.user, "timezone"))


async def _invoice_out(session: AsyncSession, auth: CurrentAuthDep, invoice: Invoice) -> InvoiceOut:
    return (await invoices.to_out(session, [invoice], await _today(session, auth)))[0]


# --- invoices -----------------------------------------------------------------------------------


@router.get("/invoices")
async def list_invoices(
    session: SessionDep,
    auth: CurrentAuthDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    due_date__lte: date | None = None,
    overdue: bool = False,
) -> Page[InvoiceOut]:
    today = await _today(session, auth)
    stmt = invoices.list_stmt(
        q=q, status=status, client_id=client_id, project_id=project_id, due_lte=due_date__lte,
        overdue_on=today if overdue else None,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, INVOICE_SORT, (Invoice.created_at.desc(), Invoice.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=await invoices.to_out(session, [r[0] for r in rows], today),
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/invoices", status_code=201)
async def create_invoice(
    body: InvoiceCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> InvoiceOut:
    invoice = await invoices.create(session, body, base_currency=await _base(session, auth))
    response.headers["Location"] = f"/api/v1/invoices/{invoice.id}"
    return await _invoice_out(session, auth, invoice)


@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: uuid.UUID, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> InvoiceOut:
    invoice = await invoices.get(session, invoice_id)
    set_etag(response, invoice.version)
    return await _invoice_out(session, auth, invoice)


@router.patch("/invoices/{invoice_id}")
async def patch_invoice(
    invoice_id: uuid.UUID,
    body: InvoicePatch,
    response: Response,
    session: SessionDep,
    auth: CurrentAuthDep,
    if_match: IfMatch = None,
) -> InvoiceOut:
    invoice = await invoices.update(session, await invoices.get(session, invoice_id), body, if_match)
    set_etag(response, invoice.version)
    return await _invoice_out(session, auth, invoice)


@router.delete("/invoices/{invoice_id}", status_code=204)
async def delete_invoice(invoice_id: uuid.UUID, session: SessionDep) -> None:
    await invoices.delete_draft(session, await invoices.get(session, invoice_id))


@router.post("/invoices/{invoice_id}/issue")
async def issue_invoice(
    invoice_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep, body: InvoiceIssue | None = None
) -> InvoiceOut:
    tz = await settings_service.get_value(session, auth.user, "timezone")
    invoice = await invoices.issue(
        session,
        invoice_id,
        body or InvoiceIssue(),
        user=auth.user,
        tz=tz,
        base_currency=await _base(session, auth),
    )
    return await _invoice_out(session, auth, invoice)


@router.post("/invoices/{invoice_id}/void")
async def void_invoice(
    invoice_id: uuid.UUID, body: VoidIn, session: SessionDep, auth: CurrentAuthDep
) -> InvoiceOut:
    return await _invoice_out(session, auth, await invoices.void(session, invoice_id, body.reason))


@router.get("/invoices/{invoice_id}/pdf", response_model=None)
async def invoice_pdf(invoice_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep) -> Response:
    """The PDF stored at issue time; a draft gets a live preview marked DRAFT."""
    invoice = await invoices.get(session, invoice_id)
    if invoice.pdf_attachment_id is not None:
        attachment = await files.get(session, invoice.pdf_attachment_id)
        return FileResponse(
            files.file_path(attachment), media_type=attachment.mime_type, filename=attachment.original_name
        )
    if invoice.status != "draft":
        raise AppError(404, "not_found", "This invoice has no stored PDF.")
    return Response(
        await invoices.draft_preview(session, invoice, auth.user),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="invoice-draft.pdf"'},
    )


# --- payments -----------------------------------------------------------------------------------


@router.get("/payments")
async def list_payments(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    invoice_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    platform_id: uuid.UUID | None = None,
    status: Literal["received", "reversed"] | None = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
) -> Page[PaymentOut]:
    stmt = payments.list_stmt(
        invoice_id=invoice_id, project_id=project_id, client_id=client_id, platform_id=platform_id,
        status=status, date_from=date_from, date_to=date_to,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, PAYMENT_SORT, (Payment.received_date.desc(), Payment.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[PaymentOut.model_validate(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/payments", status_code=201)
async def create_payment(
    body: PaymentCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> PaymentOut:
    payment = await payments.create(session, body, base_currency=await _base(session, auth))
    response.headers["Location"] = f"/api/v1/payments/{payment.id}"
    return PaymentOut.model_validate(payment)


@router.get("/payments/{payment_id}")
async def get_payment(payment_id: uuid.UUID, session: SessionDep) -> PaymentOut:
    return PaymentOut.model_validate(await payments.get(session, payment_id))


@router.post("/payments/{payment_id}/recalculate")
async def recalculate_payment(
    payment_id: uuid.UUID, body: RecalculateIn, session: SessionDep, auth: CurrentAuthDep
) -> PaymentOut:
    return PaymentOut.model_validate(
        await payments.recalculate(session, payment_id, body, base_currency=await _base(session, auth))
    )


@router.post("/payments/{payment_id}/reverse")
async def reverse_payment(payment_id: uuid.UUID, body: VoidIn, session: SessionDep) -> PaymentOut:
    return PaymentOut.model_validate(await payments.reverse(session, payment_id, body.reason))


# --- expenses -----------------------------------------------------------------------------------


@router.get("/expenses")
async def list_expenses(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    project_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    status: Literal["recorded", "void"] | None = None,
    billable: bool | None = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
) -> Page[ExpenseOut]:
    stmt = expenses.list_stmt(
        q=q, project_id=project_id, category_id=category_id, status=status, billable=billable,
        date_from=date_from, date_to=date_to,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, EXPENSE_SORT, (Expense.expense_date.desc(), Expense.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[ExpenseOut.model_validate(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/expenses", status_code=201)
async def create_expense(
    body: ExpenseCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> ExpenseOut:
    expense = await expenses.create(session, body, base_currency=await _base(session, auth))
    response.headers["Location"] = f"/api/v1/expenses/{expense.id}"
    return ExpenseOut.model_validate(expense)


@router.get("/expenses/{expense_id}")
async def get_expense(expense_id: uuid.UUID, response: Response, session: SessionDep) -> ExpenseOut:
    expense = await expenses.get(session, expense_id)
    set_etag(response, expense.version)
    return ExpenseOut.model_validate(expense)


@router.patch("/expenses/{expense_id}")
async def patch_expense(
    expense_id: uuid.UUID,
    body: ExpensePatch,
    response: Response,
    session: SessionDep,
    if_match: IfMatch = None,
) -> ExpenseOut:
    expense = await expenses.update(session, await expenses.get(session, expense_id), body, if_match)
    set_etag(response, expense.version)
    return ExpenseOut.model_validate(expense)


@router.post("/expenses/{expense_id}/recalculate")
async def recalculate_expense(
    expense_id: uuid.UUID, body: RecalculateIn, session: SessionDep, auth: CurrentAuthDep
) -> ExpenseOut:
    return ExpenseOut.model_validate(
        await expenses.recalculate(session, expense_id, body, base_currency=await _base(session, auth))
    )


@router.post("/expenses/{expense_id}/void")
async def void_expense(expense_id: uuid.UUID, body: VoidIn, session: SessionDep) -> ExpenseOut:
    return ExpenseOut.model_validate(await expenses.void(session, expense_id, body.reason))


# --- revenue and project financials -------------------------------------------------------------


@router.get("/revenue/summary")
async def revenue_summary(
    session: SessionDep,
    auth: CurrentAuthDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    shown: DisplayDep,
    basis: Literal["cash", "accrual"] = "cash",
    group_by: Literal["month", "platform", "client"] = "month",
) -> RevenueSummary:
    if date_to < date_from:
        raise AppError(400, "bad_request", "'from' must not be after 'to'.")
    summary = await revenue.summary(
        session,
        start=date_from,
        end=date_to,
        basis=basis,
        group_by=group_by,
        currency=await _base(session, auth),
    )
    return shown.apply(summary)


@router.get("/projects/{project_id}/financials")
async def project_financials(
    project_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep
) -> ProjectFinancials:
    project = await projects.get(session, project_id)
    return await revenue.project_financials(session, project, await _base(session, auth))
