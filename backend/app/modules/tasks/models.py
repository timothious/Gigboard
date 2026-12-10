import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, VersionMixin

TASK_STATUSES = ("todo", "in_progress", "in_review", "blocked", "completed")
PRIORITIES = ("low", "medium", "high", "urgent")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Task(IdMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "tasks"

    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"))  # NULL = personal task
    milestone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("milestones.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(Text, server_default=text("'medium'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'todo'"))
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date | None]
    due_date: Mapped[date | None]
    estimated_hours: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    completed_at: Mapped[datetime | None]
    board_position: Mapped[Decimal] = mapped_column(Numeric(20, 10), server_default=text("0"))
    deleted_at: Mapped[datetime | None]
    # FR-078: one level of subtasks. A subtask always follows its parent's project and milestone.
    parent_task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    # FR-079: {"every": 1, "unit": "day"|"week"|"month"}; completing the task creates the next one.
    recurrence: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))

    __table_args__ = (
        CheckConstraint(_in("status", TASK_STATUSES), name="status"),
        CheckConstraint("parent_task_id IS NULL OR recurrence IS NULL", name="subtasks_do_not_recur"),
        Index("ix_tasks_parent", "parent_task_id"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority"),
        CheckConstraint("status <> 'blocked' OR blocked_reason IS NOT NULL", name="blocked_has_reason"),
        CheckConstraint(
            "due_date IS NULL OR start_date IS NULL OR due_date >= start_date", name="due_after_start"
        ),
        CheckConstraint("estimated_hours IS NULL OR estimated_hours >= 0", name="estimated_hours"),
        Index("ix_tasks_project_status", "project_id", "status"),
        Index("ix_tasks_milestone_id", "milestone_id"),
        Index(
            "ix_tasks_due_date",
            "due_date",
            postgresql_where=text("status <> 'completed' AND deleted_at IS NULL"),
        ),
        Index("ix_tasks_status_position", "status", "board_position"),
        Index(
            "ix_tasks_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}
        ),
    )


class TaskHistory(IdMixin, Base):
    """Append-only status log (BR-08, AC-TSK-02). A trigger blocks UPDATE and DELETE."""

    __tablename__ = "task_history"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(40), server_default=text("'status'"))
    from_value: Mapped[str | None] = mapped_column(Text)
    to_value: Mapped[str] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, server_default=text("'user'"))

    __table_args__ = (Index("ix_task_history_task", "task_id", text("changed_at DESC")),)


class ChecklistItem(IdMixin, Base):
    """A line on a task's checklist (FR-078). Light-weight: not a task, no history or time."""

    __tablename__ = "task_checklist_items"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    done: Mapped[bool] = mapped_column(server_default=text("false"))
    position: Mapped[int] = mapped_column(server_default=text("0"))

    __table_args__ = (Index("ix_task_checklist_task", "task_id", "position"),)
