import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Computed, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class TimeEntry(IdMixin, TimestampMixin, Base):
    __tablename__ = "time_entries"

    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id"))
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]  # NULL while the timer runs
    duration_seconds: Mapped[int | None]
    is_running: Mapped[bool] = mapped_column(Computed("ended_at IS NULL", persisted=True))
    billable: Mapped[bool] = mapped_column(server_default=text("true"))
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ended_after_start"),
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="duration"),
        CheckConstraint("(ended_at IS NULL) = (duration_seconds IS NULL)", name="duration_matches_end"),
        Index("ix_time_entries_task_id", "task_id"),
        Index("ix_time_entries_project_started", "project_id", "started_at"),
        Index("ix_time_entries_started_at", "started_at"),
        # BR-18: the database allows at most one running timer, even under concurrent requests.
        Index(
            "uq_time_entries_one_running",
            text("(true)"),
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )
