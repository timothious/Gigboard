from decimal import Decimal

from app.core.http import ResponseModel
from app.modules.finance.schemas import RevenueRow


class BreakdownItem(RevenueRow):
    share: float


class Breakdown(ResponseModel):
    currency: str
    formula: str
    total: Decimal
    items: list[BreakdownItem]


class PlatformValue(ResponseModel):
    key: str
    label: str
    count: int
    average: Decimal


class ProjectValues(ResponseModel):
    currency: str
    formula: str
    count: int
    average: Decimal | None
    median: Decimal | None
    by_platform: list[PlatformValue]


class Retention(ResponseModel):
    formula: str
    clients: int
    repeat_clients: int
    repeat_rate: float | None
    repeat_revenue_share: float | None
    churn_months: int
    churned_clients: int


class TaskRates(ResponseModel):
    formula: str
    due: int
    completed: int
    on_time: int
    completion_rate: float | None
    on_time_rate: float | None


class HoursRow(ResponseModel):
    key: str
    label: str
    estimated_hours: float
    actual_hours: float
    variance_percent: float | None


class HoursReport(ResponseModel):
    formula: str
    rows: list[HoursRow]


class YieldRow(ResponseModel):
    key: str
    label: str
    revenue: Decimal
    hours: float
    hourly_rate: Decimal | None


class RevenuePerHour(ResponseModel):
    currency: str
    formula: str
    revenue: Decimal
    hours: float
    hourly_rate: Decimal | None
    rows: list[YieldRow]


class CategoryRow(ResponseModel):
    key: str
    label: str
    projects: int
    revenue: Decimal
    hours: float
    hourly_yield: Decimal | None
    proposals_submitted: int
    proposals_accepted: int
    win_rate: float | None


class Categories(ResponseModel):
    currency: str
    formula: str
    rows: list[CategoryRow]


class Kpis(ResponseModel):
    total_clients: int
    active_projects: int
    pending_proposals: int
    accepted_proposals: int
    completed_projects: int
    pending_tasks: int
    overdue_tasks: int
    monthly_revenue: Decimal
    outstanding: Decimal
    pending_review: int


class Conversion(ResponseModel):
    submitted: int
    accepted: int
    rate: float | None
    formula: str


class DashboardSummary(ResponseModel):
    currency: str
    period_start: str
    period_end: str
    kpis: Kpis
    revenue_trend: list[RevenueRow]
    conversion: Conversion
    revenue_by_platform: list[RevenueRow]


class ReportInfo(ResponseModel):
    key: str
    title: str
    description: str


class ReportTable(ResponseModel):
    key: str
    title: str
    columns: list[str]
    rows: list[list[str]]
