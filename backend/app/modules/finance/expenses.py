import uuid
from datetime import date
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.finance import calc, rates
from app.modules.finance.models import Expense
from app.modules.finance.schemas import ExpenseCreate, ExpensePatch, RecalculateIn
from app.modules.projects.models import Project
from app.modules.reference.models import ExpenseCategory


async def get(session: AsyncSession, expense_id: uuid.UUID) -> Expense:
    expense = await session.get(Expense, expense_id)
    if expense is None:
        raise not_found("Expense")
    return expense


async def _record(
    session: AsyncSession, expense: Expense, kind: str, summary: str, changes: Any = None
) -> None:
    project = await session.get(Project, expense.project_id) if expense.project_id else None
    activity.record(
        session, entity_type="expense", entity_id=expense.id, activity_type=kind, summary=summary,
        changes=changes, client_id=project.client_id if project else None, project_id=expense.project_id,
    )  # fmt: skip


async def _check_refs(session: AsyncSession, data: dict[str, Any]) -> None:
    await ensure_exists(session, ExpenseCategory, data.get("category_id"), "category_id")
    await ensure_exists(session, Project, data.get("project_id"), "project_id")


async def create(session: AsyncSession, body: ExpenseCreate, *, base_currency: str) -> Expense:
    await _check_refs(session, body.model_dump())
    amount, currency = body.amount.amount, body.amount.currency
    rate = await rates.resolve(
        session, currency=currency, base=base_currency, on=body.expense_date,
        supplied=body.fx_rate_to_base, field="amount.currency",
    )  # fmt: skip
    expense = Expense(
        category_id=body.category_id, project_id=body.project_id, vendor=body.vendor,
        description=body.description, amount=amount, currency=currency, fx_rate_to_base=rate,
        base_amount=calc.to_base(amount, rate), expense_date=body.expense_date, is_billable=body.is_billable,
    )  # fmt: skip
    session.add(expense)
    await session.flush()
    await _record(session, expense, "created", f"Expense recorded: {currency} {amount}")
    await session.commit()
    return expense


async def update(
    session: AsyncSession, expense: Expense, body: ExpensePatch, if_match: str | None
) -> Expense:
    check_if_match(if_match, expense.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "category_id", "expense_date", "is_billable")
    if expense.status == "void":
        raise conflict("invalid_state", "A void expense cannot be edited.")
    await _check_refs(session, changes)
    old = activity.snapshot(expense, changes.keys())
    for key, value in changes.items():
        setattr(expense, key, value)
    diff = activity.diff(old, activity.snapshot(expense, changes.keys()))
    if diff:
        expense.touch()
        await _record(session, expense, "updated", "Expense updated", diff)
    await session.commit()
    return expense


async def void(session: AsyncSession, expense_id: uuid.UUID, reason: str) -> Expense:
    expense = await get(session, expense_id)
    if expense.status == "void":
        raise conflict("invalid_state", "The expense is already void.")
    expense.status, expense.voided_at, expense.void_reason = "void", clock.now(), reason
    expense.touch()
    await _record(session, expense, "voided", f"Expense voided: {reason}")
    await session.commit()
    return expense


def list_stmt(
    *, q: str | None, project_id: uuid.UUID | None, category_id: uuid.UUID | None, status: str | None,
    date_from: date | None, date_to: date | None, billable: bool | None,
) -> Select[Any]:  # fmt: skip
    stmt = select(Expense)
    for column, value in (
        (Expense.project_id, project_id),
        (Expense.category_id, category_id),
        (Expense.status, status),
        (Expense.is_billable, billable),
    ):
        if value is not None:
            stmt = stmt.where(column == value)
    if date_from:
        stmt = stmt.where(Expense.expense_date >= date_from)
    if date_to:
        stmt = stmt.where(Expense.expense_date <= date_to)
    if q:
        stmt = stmt.where(Expense.vendor.ilike(like_pattern(q)) | Expense.description.ilike(like_pattern(q)))
    return stmt


async def recalculate(
    session: AsyncSession, expense_id: uuid.UUID, body: RecalculateIn, *, base_currency: str
) -> Expense:
    """BR-07: the stored rate changes only through this explicit, logged action."""
    expense = await get(session, expense_id)
    if expense.status == "void":
        raise conflict("invalid_state", "A void expense cannot be recalculated.")
    if expense.currency == base_currency:
        raise validation_error("fx_rate_to_base", "An expense in the base currency has no exchange rate.")
    old_rate, old_base = expense.fx_rate_to_base, expense.base_amount
    expense.fx_rate_to_base = body.fx_rate_to_base.quantize(rates.RATE_STEP)
    expense.base_amount = calc.to_base(expense.amount, body.fx_rate_to_base)
    expense.touch()
    await _record(
        session, expense, "rate_recalculated",
        f"Exchange rate changed to {body.fx_rate_to_base}: {body.reason}",
        {
            "fx_rate_to_base": {"old": str(old_rate), "new": str(expense.fx_rate_to_base)},
            "base_amount": {"old": str(old_base), "new": str(expense.base_amount)},
        },
    )  # fmt: skip
    await session.commit()
    return expense
