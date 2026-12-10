"""Predefined reports (FR-109): the same table as JSON, CSV or PDF."""

import csv
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import StringIO

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.analytics.schemas import ReportInfo, ReportTable
from app.modules.clients.models import Client
from app.modules.finance import invoices, pdf, revenue
from app.modules.finance.models import Expense, Invoice, Payment
from app.modules.projects.models import Project
from app.modules.reference.models import ExpenseCategory
from app.modules.time.service import csv_cell

Builder = Callable[[AsyncSession, date, date, str], Awaitable[tuple[list[str], list[list[str]]]]]


@dataclass(frozen=True)
class Report:
    title: str
    description: str
    build: Builder


async def _revenue(
    session: AsyncSession, start: date, end: date, currency: str
) -> tuple[list[str], list[list[str]]]:
    summary = await revenue.summary(
        session, start=start, end=end, basis="cash", group_by="month", currency=currency
    )
    rows = [[r.label, f"{r.amount:.2f}"] for r in summary.rows]
    return ["Month", f"Net revenue ({currency})"], rows + [["Total", f"{summary.total:.2f}"]]


async def _payments(
    session: AsyncSession, start: date, end: date, currency: str
) -> tuple[list[str], list[list[str]]]:
    stmt = (
        select(Payment, Client.name, Invoice.number)
        .join(Client, Client.id == Payment.client_id)
        .outerjoin(Invoice, Invoice.id == Payment.invoice_id)
        .where(Payment.received_date.between(start, end))
        .order_by(Payment.received_date, Payment.created_at)
    )
    rows = [
        [str(p.received_date), client, number or "", p.status, p.currency, f"{p.amount:.2f}",
         f"{p.platform_fee:.2f}", f"{p.net_amount:.2f}", f"{p.base_amount:.2f}"]
        for p, client, number in (await session.execute(stmt)).all()
    ]  # fmt: skip
    return [
        "Date",
        "Client",
        "Invoice",
        "Status",
        "Currency",
        "Amount",
        "Fee",
        "Net",
        f"Net ({currency})",
    ], rows


async def _expenses(
    session: AsyncSession, start: date, end: date, currency: str
) -> tuple[list[str], list[list[str]]]:
    stmt = (
        select(Expense, ExpenseCategory.name, Project.name)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .outerjoin(Project, Project.id == Expense.project_id)
        .where(Expense.expense_date.between(start, end))
        .order_by(Expense.expense_date, Expense.created_at)
    )
    rows = [
        [str(e.expense_date), category, e.vendor or "", project or "", e.status, e.currency,
         f"{e.amount:.2f}", f"{e.base_amount:.2f}"]
        for e, category, project in (await session.execute(stmt)).all()
    ]  # fmt: skip
    return [
        "Date",
        "Category",
        "Vendor",
        "Project",
        "Status",
        "Currency",
        "Amount",
        f"Amount ({currency})",
    ], rows


async def _invoices(
    session: AsyncSession, start: date, end: date, currency: str
) -> tuple[list[str], list[list[str]]]:
    stmt = select(Invoice).where(Invoice.issue_date.between(start, end)).order_by(Invoice.number)
    rows = []
    for out in await invoices.to_out(session, list((await session.execute(stmt)).scalars()), date.min):
        rows.append(
            [out.number or "", out.client_name, str(out.issue_date), str(out.due_date), out.status,
             out.currency, f"{out.total:.2f}", f"{out.paid:.2f}", f"{out.balance:.2f}"]
        )  # fmt: skip
    return ["Number", "Client", "Issued", "Due", "Status", "Currency", "Total", "Paid", "Balance"], rows


async def _tax(
    session: AsyncSession, start: date, end: date, currency: str
) -> tuple[list[str], list[list[str]]]:
    months = await revenue.tax_summary(session, start, end)
    keys = ("invoiced", "tax", "received", "expenses", "deductible")
    rows = [[m["month"], *(f"{m[k]:.2f}" for k in keys)] for m in months]
    totals = [f"{sum((m[k] for m in months), Decimal(0)):.2f}" for k in keys]
    columns = [
        "Month",
        f"Invoiced ({currency})",
        "Tax charged",
        "Received (net)",
        "Expenses",
        "Tax-deductible expenses",
    ]
    return columns, rows + [["Total", *totals]]


REPORTS: dict[str, Report] = {
    "revenue": Report("Revenue by month", "Net payments received per month, in the base currency.", _revenue),
    "payments": Report(
        "Payments", "Every payment received in the period, including reversed ones.", _payments
    ),
    "expenses": Report("Expenses", "Every expense dated in the period, including void ones.", _expenses),
    "tax": Report(
        "Tax summary",
        "Tax charged on invoices, money received and expenses by month, in the base currency. "
        "Informational only; not tax advice.",
        _tax,
    ),
    "invoices": Report(
        "Invoices", "Invoices issued in the period with paid and outstanding amounts.", _invoices
    ),
}
# The first column or two are text; the rest are right-aligned numbers in the PDF.
NUMERIC_FROM = {"revenue": 1, "payments": 5, "expenses": 6, "invoices": 6, "tax": 1}


def listing() -> list[ReportInfo]:
    return [ReportInfo(key=k, title=r.title, description=r.description) for k, r in REPORTS.items()]


async def run(session: AsyncSession, key: str, start: date, end: date, currency: str) -> ReportTable:
    report = REPORTS[key]
    columns, rows = await report.build(session, start, end, currency)
    return ReportTable(key=key, title=report.title, columns=columns, rows=rows)


def to_csv(report: ReportTable) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(report.columns)
    writer.writerows([csv_cell(cell) for cell in row] for row in report.rows)
    return buffer.getvalue()


def to_pdf(report: ReportTable, start: date, end: date) -> bytes:
    return pdf.table_pdf(
        report.title, f"{start} to {end}", report.columns, report.rows, NUMERIC_FROM[report.key]
    )
