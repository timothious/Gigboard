"""Analytics and dashboard read models (FR-001..007, FR-100..108). Money is in the base currency from the
rates stored on each row; every result states its formula (FR-109a)."""

import statistics
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.modules.activity.models import Activity
from app.modules.analytics.schemas import (
    Breakdown,
    BreakdownItem,
    Categories,
    CategoryRow,
    Conversion,
    DashboardSummary,
    HoursReport,
    HoursRow,
    Kpis,
    PlatformValue,
    ProjectValues,
    Retention,
    RevenuePerHour,
    TaskRates,
    YieldRow,
)
from app.modules.clients.models import Client
from app.modules.finance import calc, invoices, revenue
from app.modules.finance.models import Payment
from app.modules.finance.schemas import RevenueRow
from app.modules.integrations.models import PendingRecord
from app.modules.projects.models import Project
from app.modules.proposals.models import Proposal
from app.modules.reference.models import Platform, ServiceCategory
from app.modules.tasks.models import Task
from app.modules.time.models import TimeEntry

ALL_TIME = (date.min, date.max)
PENDING_PROPOSALS = ("submitted", "viewed", "interviewing", "negotiating")
RECEIVED = Payment.status == "received"
UNCATEGORISED = "Uncategorised"


def _local_day(column: Any, tz: str) -> Any:
    return cast(func.timezone(tz, column), Date)


def _ratio(part: int | Decimal, whole: int | Decimal, digits: int = 4) -> float | None:
    return round(float(part / whole), digits) if whole else None


def _yield(revenue_: Decimal, hours: float) -> Decimal | None:
    return calc.money(revenue_ / Decimal(str(hours))) if hours else None


async def _hours_by_project(session: AsyncSession, tz: str, start: date, end: date) -> dict[Any, float]:
    stmt = (
        select(TimeEntry.project_id, func.sum(TimeEntry.duration_seconds))
        .where(TimeEntry.ended_at.is_not(None), _local_day(TimeEntry.started_at, tz).between(start, end))
        .group_by(TimeEntry.project_id)
    )
    return {r[0]: (r[1] or 0) / 3600 for r in (await session.execute(stmt)).all()}


async def _revenue_by_project(session: AsyncSession, start: date, end: date) -> dict[Any, Decimal]:
    stmt = (
        select(Payment.project_id, func.sum(Payment.base_amount))
        .where(RECEIVED, Payment.project_id.is_not(None), Payment.received_date.between(start, end))
        .group_by(Payment.project_id)
    )
    return {r[0]: r[1] for r in (await session.execute(stmt)).all()}


# --- revenue ------------------------------------------------------------------------------------


async def breakdown(
    session: AsyncSession, *, group_by: str, start: date, end: date, top: int, currency: str
) -> Breakdown:
    """FR-101: the top N groups by revenue plus one 'Other' row."""
    summary = await revenue.summary(
        session, start=start, end=end, basis="cash", group_by=group_by, currency=currency
    )
    ranked = sorted(summary.rows, key=lambda r: r.amount, reverse=True)
    shown, rest = ranked[:top], ranked[top:]
    if rest:
        shown.append(RevenueRow(key="other", label="Other", amount=sum((r.amount for r in rest), calc.ZERO)))
    return Breakdown(
        currency=currency, formula=f"{revenue.CASH_FORMULA} Grouped by {group_by}; top {top} plus Other.",
        total=summary.total,
        items=[BreakdownItem(**r.model_dump(), share=_ratio(r.amount, summary.total) or 0.0) for r in shown],
    )  # fmt: skip


# --- projects, clients, tasks -------------------------------------------------------------------


async def project_values(
    session: AsyncSession, *, start: date, end: date, tz: str, currency: str
) -> ProjectValues:
    """FR-103: value of a project = net payments received for it, all time."""
    stmt = (
        select(Project.id, Platform.code, Platform.name)
        .outerjoin(Platform, Platform.id == Project.platform_id)
        .where(Project.status == "completed", _local_day(Project.completed_at, tz).between(start, end))
    )
    projects = (await session.execute(stmt)).all()
    earned = await _revenue_by_project(session, *ALL_TIME)
    values = [(code or "", name or "No platform", earned.get(pid, calc.ZERO)) for pid, code, name in projects]
    grouped: dict[tuple[str, str], list[Decimal]] = defaultdict(list)
    for code, name, value in values:
        grouped[(code, name)].append(value)
    amounts = [v for _, _, v in values]
    return ProjectValues(
        currency=currency,
        formula="Completed projects in the period; value = net payments received for the project.",
        count=len(amounts),
        average=calc.money(sum(amounts, calc.ZERO) / len(amounts)) if amounts else None,
        median=calc.money(statistics.median(amounts)) if amounts else None,
        by_platform=[
            PlatformValue(key=code, label=name, count=len(v), average=calc.money(sum(v, calc.ZERO) / len(v)))
            for (code, name), v in sorted(grouped.items())
        ],
    )  # fmt: skip


async def retention(session: AsyncSession, *, churn_months: int) -> Retention:
    """FR-104. Clients are those with at least one project."""
    counts = dict(
        (await session.execute(select(Project.client_id, func.count()).group_by(Project.client_id))).all()
    )
    repeat = {c for c, n in counts.items() if n >= 2}
    earned = dict(
        (
            await session.execute(
                select(Payment.client_id, func.sum(Payment.base_amount))
                .where(RECEIVED)
                .group_by(Payment.client_id)
            )
        ).all()
    )
    total = sum(earned.values(), calc.ZERO)
    repeat_revenue = sum((v for c, v in earned.items() if c in repeat), calc.ZERO)
    cutoff = clock.now() - timedelta(days=30 * churn_months)
    last_seen = dict(
        (
            await session.execute(
                select(Activity.client_id, func.max(Activity.occurred_at))
                .where(Activity.client_id.in_(counts))
                .group_by(Activity.client_id)
            )
        ).all()
    )
    live = set(
        (
            await session.execute(
                select(Client.id).where(Client.id.in_(counts), Client.archived_at.is_(None))
            )
        ).scalars()
    )
    churned = [c for c in live if last_seen.get(c) is None or last_seen[c] < cutoff]
    return Retention(
        formula=(
            "repeat rate = clients with 2+ projects / clients with a project; repeat revenue share = revenue "
            f"from those clients / all revenue; churned = active clients idle for {churn_months} months."
        ),
        clients=len(counts), repeat_clients=len(repeat), repeat_rate=_ratio(len(repeat), len(counts)),
        repeat_revenue_share=_ratio(repeat_revenue, total), churn_months=churn_months,
        churned_clients=len(churned),
    )  # fmt: skip


async def task_rates(session: AsyncSession, *, start: date, end: date, tz: str) -> TaskRates:
    """FR-105: tasks with a due date inside the period."""
    done = Task.status == "completed"
    stmt = select(
        func.count(),
        func.count().filter(done),
        func.count().filter(done, _local_day(Task.completed_at, tz) <= Task.due_date),
    ).where(Task.deleted_at.is_(None), Task.due_date.between(start, end))
    due, completed, on_time = (await session.execute(stmt)).one()
    return TaskRates(
        formula="completion rate = completed / due; on-time rate = completed by the due date / completed.",
        due=due, completed=completed, on_time=on_time,
        completion_rate=_ratio(completed, due), on_time_rate=_ratio(on_time, completed),
    )  # fmt: skip


# --- hours --------------------------------------------------------------------------------------


async def hours(session: AsyncSession, *, group_by: str, tz: str) -> HoursReport:
    """FR-106: estimated hours (task estimates) against tracked hours, all time."""
    estimates = dict(
        (
            await session.execute(
                select(Task.project_id, func.sum(Task.estimated_hours))
                .where(Task.deleted_at.is_(None), Task.project_id.is_not(None))
                .group_by(Task.project_id)
            )
        ).all()
    )
    actual = await _hours_by_project(session, tz, *ALL_TIME)
    stmt = select(Project.id, Project.name, ServiceCategory.name).outerjoin(
        ServiceCategory, ServiceCategory.id == Project.service_category_id
    )
    totals: dict[str, list[Any]] = defaultdict(lambda: [0.0, 0.0])
    for pid, name, category in (await session.execute(stmt)).all():
        key = name if group_by == "project" else category or UNCATEGORISED
        totals[key][0] += float(estimates.get(pid) or 0)
        totals[key][1] += actual.get(pid, 0.0)
    rows = [
        HoursRow(
            key=key,
            label=key,
            estimated_hours=round(est, 2),
            actual_hours=round(act, 2),
            variance_percent=round(100 * (act - est) / est, 1) if est else None,
        )  # fmt: skip
        for key, (est, act) in sorted(totals.items())
        if est or act
    ]
    return HoursReport(
        formula="variance % = (actual - estimated) / estimated; actual = tracked time entries.", rows=rows
    )


async def revenue_per_hour(
    session: AsyncSession, *, start: date, end: date, tz: str, currency: str
) -> RevenuePerHour:
    """FR-107: net revenue received in the period divided by hours tracked in the period."""
    earned = await _revenue_by_project(session, start, end)
    worked = await _hours_by_project(session, tz, start, end)
    names = dict((await session.execute(select(Project.id, Project.name))).all())
    total_revenue = (
        await session.execute(
            select(func.coalesce(func.sum(Payment.base_amount), 0)).where(
                RECEIVED, Payment.received_date.between(start, end)
            )
        )
    ).scalar_one()
    total_hours = sum(worked.values())
    rows = [
        YieldRow(
            key=str(pid),
            label=names[pid],
            revenue=earned.get(pid, calc.ZERO),
            hours=round(worked.get(pid, 0.0), 2),
            hourly_rate=_yield(earned.get(pid, calc.ZERO), worked.get(pid, 0.0)),
        )  # fmt: skip
        for pid in sorted(set(earned) | set(worked), key=lambda p: names[p])
    ]
    return RevenuePerHour(
        currency=currency, formula="hourly rate = net payments received / hours tracked.",
        revenue=total_revenue, hours=round(total_hours, 2),
        hourly_rate=_yield(total_revenue, total_hours), rows=rows,
    )  # fmt: skip


async def categories(session: AsyncSession, *, start: date, end: date, tz: str, currency: str) -> Categories:
    """FR-108: per service category, revenue and hours in the period and the proposal win rate."""
    stmt = select(Project.id, Project.service_category_id)
    earned = await _revenue_by_project(session, start, end)
    worked = await _hours_by_project(session, tz, start, end)
    proposals = (
        await session.execute(
            select(
                Proposal.service_category_id, func.count(), func.count().filter(Proposal.status == "accepted")
            )
            .where(
                Proposal.submitted_at.is_not(None), _local_day(Proposal.submitted_at, tz).between(start, end)
            )
            .group_by(Proposal.service_category_id)
        )
    ).all()
    stats: dict[Any, dict[str, Any]] = defaultdict(
        lambda: {"projects": 0, "revenue": calc.ZERO, "hours": 0.0, "submitted": 0, "accepted": 0}
    )
    for pid, category_id in (await session.execute(stmt)).all():
        s = stats[category_id]
        s["projects"] += 1
        s["revenue"] += earned.get(pid, calc.ZERO)
        s["hours"] += worked.get(pid, 0.0)
    for category_id, submitted, accepted in proposals:
        stats[category_id]["submitted"] += submitted
        stats[category_id]["accepted"] += accepted
    names = dict((await session.execute(select(ServiceCategory.id, ServiceCategory.name))).all())
    rows = [
        CategoryRow(
            key=str(cid or ""),
            label=names.get(cid, UNCATEGORISED),
            projects=s["projects"],
            revenue=s["revenue"],
            hours=round(s["hours"], 2),
            hourly_yield=_yield(s["revenue"], s["hours"]),
            proposals_submitted=s["submitted"],
            proposals_accepted=s["accepted"],
            win_rate=_ratio(s["accepted"], s["submitted"]),
        )  # fmt: skip
        for cid, s in stats.items()
    ]
    return Categories(
        currency=currency,
        formula="hourly yield = net payments / hours tracked; win rate = accepted / submitted proposals.",
        rows=sorted(rows, key=lambda r: r.revenue, reverse=True),
    )


# --- dashboard ----------------------------------------------------------------------------------


def _period(today: date, period: str) -> tuple[date, date]:
    if period == "year":
        return date(today.year, 1, 1), today
    if period == "quarter":
        return date(today.year, 3 * ((today.month - 1) // 3) + 1, 1), today
    return today.replace(day=1), today


def months_back(today: date, count: int) -> date:
    index = today.year * 12 + today.month - 1 - (count - 1)
    return date(index // 12, index % 12 + 1, 1)


async def _count(session: AsyncSession, *conditions: Any, model: Any) -> int:
    return (await session.execute(select(func.count()).select_from(model).where(*conditions))).scalar_one()


async def dashboard(session: AsyncSession, *, period: str, tz: str, currency: str) -> DashboardSummary:
    """FR-001..007 in one call: tiles, a six month trend, conversion and revenue by platform."""
    today = clock.today(tz)
    start, end = _period(today, period)
    month_start, _ = _period(today, "month")
    open_work = Task.status != "completed", Task.deleted_at.is_(None)
    monthly = await revenue.summary(
        session, start=month_start, end=today, basis="cash", group_by="month", currency=currency
    )
    owed = invoices.open_balances().subquery()
    outstanding = (
        await session.execute(select(func.round(func.coalesce(func.sum(owed.c.balance_base), 0), 2)))
    ).scalar_one()
    kpis = Kpis(
        total_clients=await _count(session, Client.archived_at.is_(None), model=Client),
        active_projects=await _count(
            session, Project.status == "active", Project.archived_at.is_(None), model=Project
        ),
        pending_proposals=await _count(session, Proposal.status.in_(PENDING_PROPOSALS), model=Proposal),
        accepted_proposals=await _count(session, Proposal.status == "accepted", model=Proposal),
        completed_projects=await _count(session, Project.status == "completed", model=Project),
        pending_tasks=await _count(session, *open_work, model=Task),
        overdue_tasks=await _count(session, *open_work, Task.due_date < today, model=Task),
        monthly_revenue=monthly.total, outstanding=outstanding,
        pending_review=await _count(session, PendingRecord.status == "pending", model=PendingRecord),
    )  # fmt: skip
    trend = await revenue.summary(
        session, start=months_back(today, 6), end=today, basis="cash", group_by="month", currency=currency
    )
    by_month = {r.key: r.amount for r in trend.rows}
    months = [months_back(today, n).strftime("%Y-%m") for n in range(6, 0, -1)]
    submitted, accepted = (
        await session.execute(
            select(func.count(), func.count().filter(Proposal.status == "accepted")).where(
                Proposal.submitted_at.is_not(None), _local_day(Proposal.submitted_at, tz).between(start, end)
            )
        )
    ).one()
    platforms = await revenue.summary(
        session, start=start, end=end, basis="cash", group_by="platform", currency=currency
    )
    return DashboardSummary(
        currency=currency, period_start=start.isoformat(), period_end=end.isoformat(), kpis=kpis,
        revenue_trend=[RevenueRow(key=m, label=m, amount=by_month.get(m, calc.ZERO)) for m in months],
        conversion=Conversion(
            submitted=submitted, accepted=accepted, rate=_ratio(accepted, submitted),
            formula="accepted / submitted (proposals submitted in the period)",
        ),
        revenue_by_platform=sorted(platforms.rows, key=lambda r: r.amount, reverse=True),
    )  # fmt: skip
