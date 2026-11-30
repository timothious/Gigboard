from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def now() -> datetime:
    """Current UTC time. Tests monkeypatch this for deterministic behaviour."""
    return datetime.now(UTC)


def today(tz_name: str) -> date:
    """Current calendar date in the owner's timezone."""
    return now().astimezone(ZoneInfo(tz_name)).date()
