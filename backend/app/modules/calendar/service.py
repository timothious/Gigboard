from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance import invoices
from app.modules.leads import service as leads
from app.modules.projects import service as projects
from app.modules.proposals import service as proposals
from app.modules.reminders import service as reminders
from app.modules.tasks import service as tasks

TYPES = ("task", "milestone", "project", "follow_up", "interview", "invoice", "reminder")


async def items(
    session: AsyncSession, start: date, end: date, tz: str, types: list[str] | None
) -> list[dict[str, Any]]:
    """FR-155: every dated thing in one feed. Each module supplies its own items."""
    zone = ZoneInfo(tz)
    want = set(types or TYPES)
    found: list[dict[str, Any]] = []
    if "task" in want:
        found += await tasks.calendar_items(session, start, end)
    if want & {"milestone", "project"}:
        found += await projects.calendar_items(session, start, end)
    if "reminder" in want:
        found += await reminders.calendar_items(session, start, end, tz)
    if "invoice" in want:
        found += await invoices.calendar_items(session, start, end)
    if "follow_up" in want:
        found += await leads.calendar_items(session, start, end)
    if "interview" in want:
        lo = datetime.combine(start, time.min, zone)
        hi = datetime.combine(end + timedelta(days=1), time.min, zone)
        found += await proposals.calendar_items(session, lo, hi)
    for item in found:
        if item.get("starts_at"):
            item["date"] = item["starts_at"].astimezone(zone).date()
    return sorted((i for i in found if i["type"] in want), key=lambda i: (i["date"], i["title"]))
