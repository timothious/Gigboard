import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.projects.models import Milestone, Project
from app.modules.tasks.models import TASK_STATUSES, Task, TaskHistory
from app.modules.tasks.schemas import MoveIn, StatusIn, TaskCreate, TaskOut, TaskPatch
from app.modules.time.models import TimeEntry

POSITION_STEP = Decimal(1000)
OPEN_WORK = ("in_progress", "in_review")  # BR-20: blocks completing a project without override
SECTIONS = ("overdue", "today", "upcoming", "no_date", "recent")


def _actual_seconds() -> Any:
    """FR-076: actual hours are derived from time entries, never typed in."""
    return (
        select(func.coalesce(func.sum(TimeEntry.duration_seconds), 0))
        .where(TimeEntry.task_id == Task.id)
        .scalar_subquery()
    )


def _select() -> Any:
    return select(Task, _actual_seconds().label("actual_seconds")).where(Task.deleted_at.is_(None))


def to_out(row: Any, today: date) -> TaskOut:
    task, seconds = row
    return TaskOut(
        **{
            f: getattr(task, f)
            for f in TaskOut.model_fields
            if f not in ("estimated_hours", "actual_hours", "overdue")
        },
        estimated_hours=float(task.estimated_hours) if task.estimated_hours is not None else None,
        actual_hours=round(int(seconds) / 3600, 2),
        overdue=is_overdue(task, today),
    )


def is_overdue(task: Task, today: date) -> bool:
    """BR-27: derived at query time, in the owner's timezone (FR-075)."""
    return task.due_date is not None and task.due_date < today and task.status != "completed"


async def get_row(session: AsyncSession, task_id: uuid.UUID, *, lock: bool = False) -> Any:
    stmt = _select().where(Task.id == task_id)
    if lock:
        stmt = stmt.with_for_update(of=Task)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise not_found("Task")
    return row


async def get(session: AsyncSession, task_id: uuid.UUID) -> Task:
    task: Task = (await get_row(session, task_id))[0]
    return task


async def _check_refs(
    session: AsyncSession, project_id: uuid.UUID | None, milestone_id: uuid.UUID | None
) -> None:
    await ensure_exists(session, Project, project_id, "project_id")
    if milestone_id is not None:
        milestone = await session.get(Milestone, milestone_id)
        if milestone is None:
            raise validation_error("milestone_id", "Referenced record does not exist.")
        if milestone.project_id != project_id:  # BR-05
            raise validation_error("milestone_id", "The milestone belongs to a different project.")


async def _next_position(session: AsyncSession, status: str) -> Decimal:
    top = (await session.execute(select(func.max(Task.board_position)).where(Task.status == status))).scalar()
    return (top or Decimal(0)) + POSITION_STEP


def _scope(task: Task) -> dict[str, Any]:
    return {"project_id": task.project_id}


async def create(session: AsyncSession, body: TaskCreate) -> Task:
    data = body.model_dump()
    await _check_refs(session, data["project_id"], data["milestone_id"])
    task = Task(**data, board_position=await _next_position(session, "todo"))
    session.add(task)
    await session.flush()
    activity.record(
        session, entity_type="task", entity_id=task.id, activity_type="created",
        summary=f"Task created: {task.title}", **_scope(task),
    )  # fmt: skip
    await session.commit()
    return task


def list_stmt(
    *,
    today: date,
    q: str | None,
    project_id: uuid.UUID | None,
    milestone_id: uuid.UUID | None,
    statuses: list[str] | None,
    priorities: list[str] | None,
    due_lte: date | None,
    due_gte: date | None,
    overdue: bool,
    section: str | None,
) -> Any:
    stmt = _select()
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if milestone_id:
        stmt = stmt.where(Task.milestone_id == milestone_id)
    if statuses:
        stmt = stmt.where(Task.status.in_(statuses))
    if priorities:
        stmt = stmt.where(Task.priority.in_(priorities))
    if due_lte:
        stmt = stmt.where(Task.due_date <= due_lte)
    if due_gte:
        stmt = stmt.where(Task.due_date >= due_gte)
    if overdue or section == "overdue":
        stmt = stmt.where(Task.due_date < today, Task.status != "completed")
    if q:
        stmt = stmt.where(Task.title.ilike(like_pattern(q)))
    open_ = Task.status != "completed"
    if section == "today":
        stmt = stmt.where(Task.due_date == today, open_)
    elif section == "upcoming":
        stmt = stmt.where(Task.due_date > today, Task.due_date <= today + timedelta(days=7), open_)
    elif section == "no_date":
        stmt = stmt.where(Task.due_date.is_(None), open_)
    elif section == "recent":
        stmt = stmt.where(Task.status == "completed", Task.completed_at >= clock.now() - timedelta(days=7))
    return stmt


async def update(session: AsyncSession, task: Task, body: TaskPatch, if_match: str | None) -> Task:
    check_if_match(if_match, task.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "title", "priority")
    project_id = changes.get("project_id", task.project_id)
    milestone_id = changes.get("milestone_id", task.milestone_id)
    if "project_id" in changes and changes["project_id"] != task.project_id and "milestone_id" not in changes:
        milestone_id = None  # moving to another project drops the old milestone
        changes["milestone_id"] = None
    await _check_refs(session, project_id, milestone_id)
    start, due = changes.get("start_date", task.start_date), changes.get("due_date", task.due_date)
    if start and due and due < start:
        raise validation_error("due_date", "Must not be before start_date.")
    old = activity.snapshot(task, changes.keys())
    for key, value in changes.items():
        setattr(task, key, value)
    diff = activity.diff(old, activity.snapshot(task, changes.keys()))
    if diff:
        task.touch()
        activity.record(
            session, entity_type="task", entity_id=task.id, activity_type="updated",
            summary=f"Task updated: {task.title}", changes=diff, **_scope(task),
        )  # fmt: skip
    await session.commit()
    return task


def _apply_status(session: AsyncSession, task: Task, body: StatusIn) -> TaskHistory | None:
    """Writes the status, its side effects and the history row. None when nothing changed."""
    if body.to_status == task.status:
        return None
    if body.to_status == "blocked" and not body.blocked_reason:
        raise validation_error("blocked_reason", "A reason is required when a task is blocked.")
    old = task.status
    task.status = body.to_status
    task.blocked_reason = body.blocked_reason if body.to_status == "blocked" else None
    task.completed_at = clock.now() if body.to_status == "completed" else None  # AC-TSK-09
    task.touch()
    entry = TaskHistory(task_id=task.id, from_value=old, to_value=body.to_status, note=body.note)
    session.add(entry)
    activity.record(
        session, entity_type="task", entity_id=task.id, activity_type="status_changed",
        summary=f"Task {old} → {body.to_status}: {task.title}",
        changes={"status": {"old": old, "new": body.to_status}}, **_scope(task),
    )  # fmt: skip
    return entry


async def change_status(
    session: AsyncSession, task_id: uuid.UUID, body: StatusIn
) -> tuple[Any, TaskHistory | None]:
    task = (await get_row(session, task_id, lock=True))[0]
    entry = _apply_status(session, task, body)
    await session.commit()
    return await get_row(session, task_id), entry


async def move(session: AsyncSession, task_id: uuid.UUID, body: MoveIn) -> Any:
    """Drag-and-drop (FR-073): fractional board position between the two neighbours."""
    task = (await get_row(session, task_id, lock=True))[0]
    neighbours: dict[str, Decimal | None] = {"after": None, "before": None}
    for key, neighbour_id in (("after", body.after_id), ("before", body.before_id)):
        if neighbour_id is not None:
            other = await get(session, neighbour_id)
            if other.status != body.status:
                raise validation_error(f"{key}_id", "That task is in a different column.")
            neighbours[key] = other.board_position
    above, below = neighbours["after"], neighbours["before"]
    if above is not None and below is not None:
        position = (above + below) / 2
    elif above is not None:
        position = above + POSITION_STEP
    elif below is not None:
        position = below - POSITION_STEP
    else:
        position = await _next_position(session, body.status)
    _apply_status(session, task, StatusIn(to_status=body.status))
    task.board_position = position
    await session.commit()
    return await get_row(session, task_id)


async def delete(session: AsyncSession, task_id: uuid.UUID, *, confirm: bool) -> None:
    """FR-079a: soft delete; a task with time entries needs confirmation and its entries stay."""
    task = await get(session, task_id)
    entries = (await session.execute(select(func.count()).where(TimeEntry.task_id == task.id))).scalar_one()
    if entries and not confirm:
        raise conflict(
            "confirmation_required",
            f"This task has {entries} time entries. They are kept; confirm to delete the task.",
            [{"time_entries": entries}],
        )
    task.deleted_at = clock.now()
    task.touch()
    activity.record(
        session, entity_type="task", entity_id=task.id, activity_type="deleted",
        summary=f"Task deleted: {task.title}", **_scope(task),
    )  # fmt: skip
    await session.commit()


async def history(session: AsyncSession, task_id: uuid.UUID) -> list[TaskHistory]:
    await get(session, task_id)
    stmt = (
        select(TaskHistory)
        .where(TaskHistory.task_id == task_id)
        .order_by(TaskHistory.changed_at, TaskHistory.id)
    )
    return list((await session.execute(stmt)).scalars())


async def board(session: AsyncSession, project_id: uuid.UUID | None) -> dict[str, list[Any]]:
    stmt = _select().order_by(Task.board_position, Task.id)
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    columns: dict[str, list[Any]] = {s: [] for s in TASK_STATUSES}
    for row in (await session.execute(stmt)).all():
        columns[row[0].status].append(row)
    return columns


# --- progress and project services' needs -----------------------------------------------------


@dataclass
class Stats:
    total: int
    completed: int
    estimated: Decimal
    estimated_done: Decimal
    all_estimated: bool

    @property
    def percent(self) -> int:
        """BR-17: weighted by estimated hours when every task has one, otherwise by task count."""
        if not self.total:
            return 0
        if self.all_estimated and self.estimated > 0:
            return round(100 * self.estimated_done / self.estimated)
        return round(100 * self.completed / self.total)


async def stats(session: AsyncSession, by: str, ids: list[uuid.UUID]) -> dict[uuid.UUID, Stats]:
    """Task progress per project (by='project') or milestone (by='milestone')."""
    key = Task.project_id if by == "project" else Task.milestone_id
    done = Task.status == "completed"
    stmt = (
        select(
            key,
            func.count(),
            func.count().filter(done),
            func.coalesce(func.sum(Task.estimated_hours), 0),
            func.coalesce(func.sum(Task.estimated_hours).filter(done), 0),
            func.bool_and(Task.estimated_hours.is_not(None)),
        )
        .where(key.in_(ids), Task.deleted_at.is_(None))
        .group_by(key)
    )
    found = {
        r[0]: Stats(r[1], r[2], Decimal(r[3]), Decimal(r[4]), bool(r[5]))
        for r in (await session.execute(stmt)).all()
    }
    return {i: found.get(i, Stats(0, 0, Decimal(0), Decimal(0), False)) for i in ids}


async def open_work_count(session: AsyncSession, project_id: uuid.UUID) -> int:
    stmt = select(func.count()).where(
        Task.project_id == project_id, Task.status.in_(OPEN_WORK), Task.deleted_at.is_(None)
    )
    return (await session.execute(stmt)).scalar_one()


async def calendar_items(session: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    stmt = select(Task).where(
        Task.deleted_at.is_(None), Task.status != "completed", Task.due_date.between(start, end)
    )
    return [
        {
            "type": "task",
            "entity_type": "task",
            "id": t.id,
            "title": t.title,
            "date": t.due_date,
            "status": t.status,
        }
        for t in (await session.execute(stmt)).scalars()
    ]


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    stmt = (
        select(Task)
        .where(Task.deleted_at.is_(None), Task.title.ilike(like_pattern(q)))
        .order_by(Task.updated_at.desc())
        .limit(limit)
    )
    return [
        {"type": "task", "id": t.id, "title": t.title, "subtitle": t.status}
        for t in (await session.execute(stmt)).scalars()
    ]
