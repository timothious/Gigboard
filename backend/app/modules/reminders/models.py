from datetime import datetime

from sqlalchemy import Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class Reminder(IdMixin, TimestampMixin, Base):
    """A reminder the owner creates on the calendar (FR-014, FR-155). Follow-ups, due dates and
    interviews are shown on the calendar from their own records and need no reminder row."""

    __tablename__ = "reminders"

    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    remind_at: Mapped[datetime]
    all_day: Mapped[bool] = mapped_column(server_default=text("true"))
    done_at: Mapped[datetime | None]

    __table_args__ = (Index("ix_reminders_open", "remind_at", postgresql_where=text("done_at IS NULL")),)
