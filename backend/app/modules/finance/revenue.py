"""Revenue and profitability read models (FR-025, FR-097, FR-098). All figures are in the base currency
and come from the rates stored on each row (BR-07); reversed and void rows never count."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, String, cast, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.http import money_out
from app.modules.clients.models import Client
from app.modules.finance import calc, invoices
from app.modules.finance.models import Expense, Invoice, Payment
from app.modules.finance.schemas import ClientFinancials, ProjectFinancials, RevenueRow, RevenueSummary
from app.modules.projects.models import Project
from app.modules.reference.models import ExpenseCategory, Platform
from app.modules.time import service as time_service

CASH_FORMULA = "Sum of net payments received (amount - platform fee) x the rate stored on each payment."
ACCRUAL_FORMULA = "Sum of issued, non-void invoice totals x the rate stored at issue."
NO_PLATFORM = "No platform"


def _sum(column: Any) -> Any:
    return func.coalesce(func.sum(column), 0)


async def summary(
    session: AsyncSession, *, start: date, end: date, basis: str, group_by: str, currency: str
) -> RevenueSummary:
    day: Any
    value: Any
    base: Any
    if basis == "cash":
        day, value, base = Payment.received_date, Payment.base_amount, Payment
        scope: list[Any] = [Payment.status == "received", day.between(start, end)]
        client_key, platform_key = Payment.client_id, Payment.platform_id
        join_project = False
    else:
        day, value, base = Invoice.issue_date, Invoice.base_total, Invoice
        scope = [Invoice.status.in_(("sent", "partially_paid", "paid")), day.between(start, end)]
        client_key, platform_key = Invoice.client_id, Project.platform_id
        join_project = True

    key: Any
    label: Any
    if group_by in ("month", "year"):
        key = label = func.to_char(day, "YYYY-MM" if group_by == "month" else "YYYY")
    elif group_by == "platform":
        key, label = func.coalesce(Platform.code, ""), func.coalesce(Platform.name, NO_PLATFORM)
    else:
        key, label = cast(client_key, String), Client.name

    stmt: Any = select(key.label("key"), label.label("label"), _sum(value).label("amount"))
    stmt = stmt.select_from(base)
    if join_project:
        stmt = stmt.outerjoin(Project, Project.id == Invoice.project_id)
    if group_by == "platform":
        stmt = stmt.outerjoin(Platform, Platform.id == platform_key)
    elif group_by == "client":
        stmt = stmt.join(Client, Client.id == client_key)
    rows = (await session.execute(stmt.where(*scope).group_by(key, label).order_by(key))).all()
    fees = Decimal(0)
    if basis == "cash":
        fee_stmt = select(func.round(_sum(Payment.platform_fee * Payment.fx_rate_to_base), 2)).where(*scope)
        fees = (await session.execute(fee_stmt)).scalar_one()
    return RevenueSummary(
        basis=basis, group_by=group_by, currency=currency, total=sum((r.amount for r in rows), calc.ZERO),
        fees=fees, formula=CASH_FORMULA if basis == "cash" else ACCRUAL_FORMULA,
        rows=[RevenueRow(key=str(r.key), label=r.label, amount=r.amount) for r in rows],
    )  # fmt: skip


async def _one(session: AsyncSession, stmt: Select[Any]) -> Decimal:
    value: Decimal = (await session.execute(stmt)).scalar_one()
    return value


async def project_financials(
    session: AsyncSession, project: Project, base_currency: str
) -> ProjectFinancials:
    pay = [Payment.project_id == project.id, Payment.status == "received"]
    paid = await _one(session, select(_sum(Payment.base_amount)).where(*pay))
    fees = await _one(
        session, select(func.round(_sum(Payment.platform_fee * Payment.fx_rate_to_base), 2)).where(*pay)
    )
    spent = await _one(
        session,
        select(_sum(Expense.base_amount)).where(
            Expense.project_id == project.id, Expense.status == "recorded"
        ),
    )
    billed = await _one(
        session,
        select(_sum(Invoice.base_total)).where(
            Invoice.project_id == project.id, Invoice.status.in_(("sent", "partially_paid", "paid"))
        ),
    )
    open_stmt = invoices.open_balances().where(Invoice.project_id == project.id).subquery()
    owed = await _one(session, select(func.round(_sum(open_stmt.c.balance_base), 2)))
    hours = (await time_service.seconds_by_project(session, [project.id]))[project.id] / 3600
    profit = paid - spent
    return ProjectFinancials(
        currency=base_currency,
        budget=money_out(project.budget, project.currency),
        invoiced=billed, paid=paid, fees=fees, expenses=spent, profit=profit,
        margin_percent=round(float(100 * profit / paid), 1) if paid else None,
        outstanding=owed, hours=round(hours, 2),
        revenue_per_hour=calc.money(paid / Decimal(str(hours))) if hours else None,
        formula="profit = net payments received - recorded expenses; margin = profit / net payments; "
        "outstanding = unpaid balance of issued invoices; revenue per hour = net payments / tracked hours.",
    )  # fmt: skip


async def client_financials(
    session: AsyncSession, client_ids: list[uuid.UUID]
) -> dict[uuid.UUID, ClientFinancials]:
    revenue: dict[uuid.UUID, Decimal] = dict(
        (
            await session.execute(
                select(Payment.client_id, _sum(Payment.base_amount))
                .where(Payment.client_id.in_(client_ids), Payment.status == "received")
                .group_by(Payment.client_id)
            )
        ).all()
    )
    open_sq = invoices.open_balances().where(Invoice.client_id.in_(client_ids)).subquery()
    owed: dict[uuid.UUID, Decimal] = dict(
        (
            await session.execute(
                select(open_sq.c.client_id, func.round(_sum(open_sq.c.balance_base), 2)).group_by(
                    open_sq.c.client_id
                )
            )
        ).all()
    )
    projects: dict[uuid.UUID, int] = dict(
        (
            await session.execute(
                select(Project.client_id, func.count())
                .where(Project.client_id.in_(client_ids))
                .group_by(Project.client_id)
            )
        ).all()
    )
    return {
        c: ClientFinancials(
            total_revenue=revenue.get(c, calc.ZERO),
            outstanding=owed.get(c, calc.ZERO),
            project_count=projects.get(c, 0),
        )  # fmt: skip
        for c in client_ids
    }


async def tax_summary(session: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    """FR-099b, by month in the base currency, informational only: invoiced and tax charged by issue date,
    cash received by received date, expenses (and the share marked tax-deductible) by expense date."""
    def month(column: Any) -> Any:
        return func.to_char(column, literal_column("'YYYY-MM'"))  # inline, so GROUP BY matches SELECT

    issued = Invoice.status.in_(("sent", "partially_paid", "paid"))
    queries = {
        "invoiced": select(month(Invoice.issue_date), _sum(Invoice.base_total))
        .where(issued, Invoice.issue_date.between(start, end))
        .group_by(month(Invoice.issue_date)),
        "tax": select(
            month(Invoice.issue_date), func.round(_sum(Invoice.tax_amount * Invoice.fx_rate_to_base), 2)
        )
        .where(issued, Invoice.issue_date.between(start, end))
        .group_by(month(Invoice.issue_date)),
        "received": select(month(Payment.received_date), _sum(Payment.base_amount))
        .where(Payment.status == "received", Payment.received_date.between(start, end))
        .group_by(month(Payment.received_date)),
        "expenses": select(month(Expense.expense_date), _sum(Expense.base_amount))
        .where(Expense.status == "recorded", Expense.expense_date.between(start, end))
        .group_by(month(Expense.expense_date)),
        "deductible": select(month(Expense.expense_date), _sum(Expense.base_amount))
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .where(
            Expense.status == "recorded", ExpenseCategory.is_tax_deductible.is_(True),
            Expense.expense_date.between(start, end),
        )
        .group_by(month(Expense.expense_date)),
    }  # fmt: skip
    months: dict[str, dict[str, Decimal]] = {}
    for name, stmt in queries.items():
        for key, amount in (await session.execute(stmt)).all():
            months.setdefault(key, {})[name] = amount
    return [{"month": m, **{n: months[m].get(n, calc.ZERO) for n in queries}} for m in sorted(months)]
