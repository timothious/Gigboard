from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.errors import AppError, not_found
from app.modules.analytics import reports, service
from app.modules.analytics.schemas import (
    Breakdown,
    Categories,
    DashboardSummary,
    HoursReport,
    ProjectValues,
    ReportInfo,
    ReportTable,
    Retention,
    RevenuePerHour,
    TaskRates,
)
from app.modules.auth.deps import CurrentAuthDep
from app.modules.finance import revenue
from app.modules.finance.display import DisplayDep
from app.modules.finance.schemas import RevenueSummary
from app.modules.settings import service as settings_service

router = APIRouter(tags=["analytics"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class Settings:
    """The owner's base currency and timezone, read once per request."""

    def __init__(self, currency: str, tz: str) -> None:
        self.currency, self.tz = currency, tz


async def _settings(session: SessionDep, auth: CurrentAuthDep) -> Settings:
    values = await settings_service.get_all(session, auth.user)
    return Settings(str(values["base_currency"]), str(values["timezone"]))


class Period:
    """?from=&to= (inclusive dates). Left out, a period means all time."""

    def __init__(
        self,
        date_from: Annotated[date | None, Query(alias="from")] = None,
        date_to: Annotated[date | None, Query(alias="to")] = None,
    ) -> None:
        if date_from and date_to and date_to < date_from:
            raise AppError(400, "bad_request", "'from' must not be after 'to'.")
        self.start, self.end = date_from or service.ALL_TIME[0], date_to or service.ALL_TIME[1]


SettingsDep = Annotated[Settings, Depends(_settings)]
PeriodDep = Annotated[Period, Depends()]


def _trailing_year(period: Period, cfg: Settings) -> tuple[date, date]:
    """Revenue charts default to the last 12 months instead of all time."""
    today = clock.today(cfg.tz)
    first = service.months_back(today, 12)
    return (
        first if period.start == service.ALL_TIME[0] else period.start,
        today if period.end == service.ALL_TIME[1] else period.end,
    )


@router.get("/dashboard/summary")
async def dashboard_summary(
    session: SessionDep,
    cfg: SettingsDep,
    shown: DisplayDep,
    period: Literal["month", "quarter", "year"] = "month",
) -> DashboardSummary:
    return shown.apply(await service.dashboard(session, period=period, tz=cfg.tz, currency=cfg.currency))


@router.get("/analytics/revenue")
async def revenue_series(
    session: SessionDep,
    cfg: SettingsDep,
    period: PeriodDep,
    shown: DisplayDep,
    granularity: Literal["month", "year"] = "month",
) -> RevenueSummary:
    start, end = _trailing_year(period, cfg)
    summary = await revenue.summary(
        session, start=start, end=end, basis="cash", group_by=granularity, currency=cfg.currency
    )
    return shown.apply(summary)


@router.get("/analytics/revenue-by-platform")
async def revenue_by_platform(
    session: SessionDep,
    cfg: SettingsDep,
    period: PeriodDep,
    shown: DisplayDep,
    top: Annotated[int, Query(ge=1, le=20)] = 5,
) -> Breakdown:
    start, end = _trailing_year(period, cfg)
    result = await service.breakdown(
        session, group_by="platform", start=start, end=end, top=top, currency=cfg.currency
    )
    return shown.apply(result)


@router.get("/analytics/revenue-by-client")
async def revenue_by_client(
    session: SessionDep,
    cfg: SettingsDep,
    period: PeriodDep,
    shown: DisplayDep,
    top: Annotated[int, Query(ge=1, le=20)] = 5,
) -> Breakdown:
    start, end = _trailing_year(period, cfg)
    result = await service.breakdown(
        session, group_by="client", start=start, end=end, top=top, currency=cfg.currency
    )
    return shown.apply(result)


@router.get("/analytics/project-values")
async def project_values(
    session: SessionDep, cfg: SettingsDep, period: PeriodDep, shown: DisplayDep
) -> ProjectValues:
    values = await service.project_values(
        session, start=period.start, end=period.end, tz=cfg.tz, currency=cfg.currency
    )
    return shown.apply(values)


@router.get("/analytics/retention")
async def retention(session: SessionDep, churn_months: Annotated[int, Query(ge=1, le=60)] = 6) -> Retention:
    return await service.retention(session, churn_months=churn_months)


@router.get("/analytics/tasks")
async def task_rates(session: SessionDep, cfg: SettingsDep, period: PeriodDep) -> TaskRates:
    return await service.task_rates(session, start=period.start, end=period.end, tz=cfg.tz)


@router.get("/analytics/hours")
async def hours(
    session: SessionDep, cfg: SettingsDep, group_by: Literal["project", "category"] = "project"
) -> HoursReport:
    return await service.hours(session, group_by=group_by, tz=cfg.tz)


@router.get("/analytics/revenue-per-hour")
async def revenue_per_hour(
    session: SessionDep, cfg: SettingsDep, period: PeriodDep, shown: DisplayDep
) -> RevenuePerHour:
    result = await service.revenue_per_hour(
        session, start=period.start, end=period.end, tz=cfg.tz, currency=cfg.currency
    )
    return shown.apply(result)


@router.get("/analytics/categories")
async def categories(
    session: SessionDep, cfg: SettingsDep, period: PeriodDep, shown: DisplayDep
) -> Categories:
    result = await service.categories(
        session, start=period.start, end=period.end, tz=cfg.tz, currency=cfg.currency
    )
    return shown.apply(result)


@router.get("/reports")
async def list_reports() -> list[ReportInfo]:
    return reports.listing()


@router.get("/reports/{key}", response_model=ReportTable)
async def run_report(
    key: str,
    session: SessionDep,
    cfg: SettingsDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    format: Literal["json", "csv", "pdf"] = "json",
) -> ReportTable | Response:
    if key not in reports.REPORTS:
        raise not_found("Report")
    if date_to < date_from:
        raise AppError(400, "bad_request", "'from' must not be after 'to'.")
    report = await reports.run(session, key, date_from, date_to, cfg.currency)
    name = f"{key}-{date_from}-{date_to}"
    if format == "csv":
        return Response(
            reports.to_csv(report), media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
        )  # fmt: skip
    if format == "pdf":
        return Response(
            reports.to_pdf(report, date_from, date_to), media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
        )  # fmt: skip
    return report
