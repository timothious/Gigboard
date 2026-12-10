import uuid
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import AppError, conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, money_out, require_fields
from app.modules.activity import service as activity
from app.modules.clients.models import Client
from app.modules.finance.models import InvoiceItem
from app.modules.projects.models import Milestone, Project
from app.modules.projects.schemas import (
    FromProposalIn,
    MilestoneCreate,
    MilestoneOut,
    MilestonePatch,
    Progress,
    ProjectCreate,
    ProjectOut,
    ProjectPatch,
)
from app.modules.proposals.models import Proposal
from app.modules.reference.models import Currency, Platform, ServiceCategory
from app.modules.tasks import service as tasks
from app.modules.time import service as time_service

CLOSED = ("completed", "cancelled")


# --- projects -----------------------------------------------------------------------------------


async def get(session: AsyncSession, project_id: uuid.UUID, *, lock: bool = False) -> Project:
    stmt = select(Project).where(Project.id == project_id)
    if lock:
        stmt = stmt.with_for_update()
    project = (await session.execute(stmt)).scalar_one_or_none()
    if project is None:
        raise not_found("Project")
    return project


async def to_out(session: AsyncSession, projects: list[Project]) -> list[ProjectOut]:
    """Builds outputs for many projects with two grouped queries, not two per project."""
    ids = [p.id for p in projects]
    stats = await tasks.stats(session, "project", ids)
    seconds = await time_service.seconds_by_project(session, ids)
    result = []
    for p in projects:
        s, actual = stats[p.id], seconds[p.id] / 3600
        estimated = float(s.estimated)
        variance = round(100 * (actual - estimated) / estimated, 1) if estimated > 0 else None
        data = {f: getattr(p, f) for f in ProjectOut.model_fields if f not in ("budget", "progress")}
        result.append(
            ProjectOut(
                **data,
                budget=money_out(p.budget, p.currency),
                progress=Progress(
                    percent=s.percent,
                    tasks_total=s.total,
                    tasks_completed=s.completed,
                    estimated_hours=estimated,
                    actual_hours=round(actual, 2),
                    variance_percent=variance,
                ),
            )  # fmt: skip
        )
    return result


async def _check_refs(session: AsyncSession, data: dict[str, Any]) -> None:
    await ensure_exists(session, Client, data.get("client_id"), "client_id")
    await ensure_exists(session, Platform, data.get("platform_id"), "platform_id")
    await ensure_exists(session, ServiceCategory, data.get("service_category_id"), "service_category_id")
    await ensure_exists(session, Currency, data.get("currency"), "currency")


def _fold_budget(data: dict[str, Any]) -> None:
    """API {budget: {amount, currency}} -> budget + currency columns."""
    money = data.get("budget")
    if money is not None:
        if data.get("currency") not in (None, money["currency"]):
            raise validation_error("currency", "Does not match budget.currency.")
        data["budget"], data["currency"] = money["amount"], money["currency"]
    elif data.get("currency") is None:
        data.pop("currency", None)


async def create(session: AsyncSession, body: ProjectCreate, *, base_currency: str) -> Project:
    data = body.model_dump()
    _fold_budget(data)
    data.setdefault("currency", base_currency)
    await _check_refs(session, data)
    if data["external_id"] and data["platform_id"]:
        await _raise_if_duplicate(session, data["platform_id"], data["external_id"])
    project = Project(**data)
    session.add(project)
    await session.flush()
    _record(session, project, "created", f"Project created: {project.name}")
    await _commit_unique(session)
    return project


async def _raise_if_duplicate(session: AsyncSession, platform_id: uuid.UUID, external_id: str) -> None:
    existing = (
        await session.execute(
            select(Project.id).where(Project.platform_id == platform_id, Project.external_id == external_id)
        )
    ).scalar_one_or_none()
    if existing:
        raise conflict(
            "duplicate", "A project with this platform and external id exists.",
            [{"field": "external_id", "code": "duplicate", "existing_id": str(existing)}],
        )  # fmt: skip


async def _commit_unique(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "duplicate", "A project with the same unique value already exists.") from exc


def _record(
    session: AsyncSession, project: Project, activity_type: str, summary: str, changes: Any = None
) -> None:
    activity.record(
        session, entity_type="project", entity_id=project.id, activity_type=activity_type,
        summary=summary, changes=changes, client_id=project.client_id, project_id=project.id,
    )  # fmt: skip


def list_stmt(
    *, q: str | None, status: str | None, client_id: uuid.UUID | None, platform_id: uuid.UUID | None,
    proposal_id: uuid.UUID | None, deadline_lte: date | None, include_archived: bool,
) -> Any:  # fmt: skip
    stmt = select(Project)
    if not include_archived:
        stmt = stmt.where(Project.archived_at.is_(None))
    if status:
        stmt = stmt.where(Project.status.in_(status.split(",")))
    for column, value in (
        (Project.client_id, client_id),
        (Project.platform_id, platform_id),
        (Project.proposal_id, proposal_id),
    ):
        if value:
            stmt = stmt.where(column == value)
    if deadline_lte:
        stmt = stmt.where(Project.deadline <= deadline_lte)
    if q:
        stmt = stmt.where(Project.name.ilike(like_pattern(q)))
    return stmt


async def update(
    session: AsyncSession, project: Project, body: ProjectPatch, if_match: str | None
) -> Project:
    check_if_match(if_match, project.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "name", "pricing_model")
    _fold_budget(changes)
    await _check_refs(session, changes)
    start = changes.get("start_date", project.start_date)
    end = changes.get("deadline", project.deadline)
    if start and end and end < start:
        raise validation_error("deadline", "Must not be before start_date.")
    old = activity.snapshot(project, changes.keys())
    for key, value in changes.items():
        setattr(project, key, value)
    diff = activity.diff(old, activity.snapshot(project, changes.keys()))
    if diff:
        project.touch()
        _record(session, project, "updated", f"Project updated: {project.name}", diff)
    await session.commit()
    return project


async def change_status(
    session: AsyncSession, project_id: uuid.UUID, to_status: str, *, override: bool
) -> Project:
    project = await get(session, project_id, lock=True)
    if to_status == project.status:
        return project
    if to_status == "completed" and not override:  # BR-20
        open_work = await tasks.open_work_count(session, project.id)
        if open_work:
            raise conflict(
                "needs_override",
                f"{open_work} tasks are still in progress or in review. Confirm to complete anyway.",
                [{"open_tasks": open_work}],
            )
    old = project.status
    project.status = to_status
    project.completed_at = clock.now() if to_status == "completed" else None
    project.touch()
    reopened = old in CLOSED and to_status not in CLOSED
    _record(
        session, project, "reopened" if reopened else "status_changed",
        f"Project {old} → {to_status}: {project.name}", {"status": {"old": old, "new": to_status}},
    )  # fmt: skip
    await session.commit()
    return project


async def set_archived(session: AsyncSession, project: Project, archived: bool) -> Project:
    if archived == (project.archived_at is not None):
        return project
    project.archived_at = clock.now() if archived else None
    project.touch()
    _record(session, project, "archived" if archived else "unarchived",
            f"Project {'archived' if archived else 'restored'}: {project.name}")  # fmt: skip
    await session.commit()
    return project


async def create_from_proposal(
    session: AsyncSession, proposal_id: uuid.UUID, body: FromProposalIn
) -> Project:
    """FR-035 / BR-03: one project per accepted proposal, copying client, title, budget and platform."""
    proposal = (
        await session.execute(select(Proposal).where(Proposal.id == proposal_id).with_for_update(of=Proposal))
    ).scalar_one_or_none()
    if proposal is None:
        raise not_found("Proposal")
    if proposal.status != "accepted":
        raise conflict("invalid_state", "Only an accepted proposal can become a project.")
    if proposal.client_id is None:
        raise validation_error("client_id", "Link the proposal to a client before creating a project.")
    if (await session.execute(select(Project.id).where(Project.proposal_id == proposal.id))).first():
        raise conflict("duplicate", "A project already exists for this proposal.")
    project = Project(
        client_id=proposal.client_id, proposal_id=proposal.id, platform_id=proposal.platform_id,
        service_category_id=proposal.service_category_id, name=body.name or proposal.job_title,
        pricing_model=proposal.pricing_type, budget=proposal.proposed_amount,
        hourly_rate=proposal.hourly_rate, currency=proposal.currency,
        start_date=body.start_date, deadline=body.deadline,
    )  # fmt: skip
    session.add(project)
    await session.flush()
    for order, seed in enumerate(body.milestones, start=1):
        session.add(
            Milestone(project_id=project.id, title=seed.title, due_date=seed.due_date, sort_order=order)
        )
    _record(session, project, "created", f"Project created from proposal: {project.name}",
            {"proposal_id": {"old": None, "new": str(proposal.id)}})  # fmt: skip
    await _commit_unique(session)
    return project


# --- milestones ---------------------------------------------------------------------------------


async def get_milestone(session: AsyncSession, milestone_id: uuid.UUID) -> Milestone:
    milestone = await session.get(Milestone, milestone_id)
    if milestone is None:
        raise not_found("Milestone")
    return milestone


async def milestone_outs(
    session: AsyncSession, milestones: list[Milestone], today: date
) -> list[MilestoneOut]:
    stats = await tasks.stats(session, "milestone", [m.id for m in milestones])
    return [
        MilestoneOut(
            **{
                f: getattr(m, f)
                for f in MilestoneOut.model_fields
                if f not in ("overdue", "progress_percent", "tasks_total", "tasks_completed")
            },
            overdue=m.due_date is not None and m.due_date < today and m.status != "completed",
            progress_percent=stats[m.id].percent,
            tasks_total=stats[m.id].total,
            tasks_completed=stats[m.id].completed,
        )  # fmt: skip
        for m in milestones
    ]


async def list_milestones(session: AsyncSession, project_id: uuid.UUID) -> list[Milestone]:
    stmt = (
        select(Milestone)
        .where(Milestone.project_id == project_id)
        .order_by(Milestone.sort_order, Milestone.created_at)
    )
    return list((await session.execute(stmt)).scalars())


def _milestone_activity(
    session: AsyncSession, project: Project, m: Milestone, kind: str, summary: str, changes: Any = None
) -> None:
    activity.record(
        session, entity_type="milestone", entity_id=m.id, activity_type=kind, summary=summary,
        changes=changes, client_id=project.client_id, project_id=project.id,
    )  # fmt: skip


async def add_milestone(session: AsyncSession, project_id: uuid.UUID, body: MilestoneCreate) -> Milestone:
    project = await get(session, project_id)
    top = (
        await session.execute(
            select(func.max(Milestone.sort_order)).where(Milestone.project_id == project_id)
        )
    ).scalar()
    milestone = Milestone(project_id=project_id, sort_order=(top or 0) + 1, **body.model_dump())
    session.add(milestone)
    await session.flush()
    _milestone_activity(session, project, milestone, "created", f"Milestone added: {milestone.title}")
    await session.commit()
    return milestone


async def update_milestone(session: AsyncSession, milestone: Milestone, body: MilestonePatch) -> Milestone:
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "title", "status")
    project = await get(session, milestone.project_id)
    old = activity.snapshot(milestone, changes.keys())
    for key, value in changes.items():
        setattr(milestone, key, value)
    if "status" in changes:
        milestone.completed_at = clock.now() if milestone.status == "completed" else None
    diff = activity.diff(old, activity.snapshot(milestone, changes.keys()))
    if diff:
        kind = "status_changed" if "status" in diff else "updated"
        _milestone_activity(session, project, milestone, kind, f"Milestone updated: {milestone.title}", diff)
    await session.commit()
    return milestone


async def delete_milestone(session: AsyncSession, milestone: Milestone) -> None:
    """AC-MIL-05: its tasks keep existing; the foreign key clears their milestone."""
    project = await get(session, milestone.project_id)
    billed = (
        await session.execute(select(func.count()).where(InvoiceItem.milestone_id == milestone.id))
    ).scalar_one()
    if billed:  # the items of an issued invoice are frozen, so the link cannot be cleared
        raise conflict("milestone_invoiced", "This milestone is on an invoice and cannot be deleted.")
    _milestone_activity(session, project, milestone, "deleted", f"Milestone deleted: {milestone.title}")
    await session.delete(milestone)
    await session.commit()


async def reorder_milestones(
    session: AsyncSession, project_id: uuid.UUID, ordered_ids: list[uuid.UUID]
) -> None:
    await get(session, project_id)
    milestones = {m.id: m for m in await list_milestones(session, project_id)}
    if sorted(ordered_ids) != sorted(milestones):
        raise validation_error("ordered_ids", "Must list every milestone of the project exactly once.")
    for position, milestone_id in enumerate(ordered_ids, start=1):
        milestones[milestone_id].sort_order = position
    await session.commit()


# --- calendar and search ------------------------------------------------------------------------


async def calendar_items(session: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    milestones = (
        select(Milestone, Project.name)
        .join(Project)
        .where(
            Milestone.status != "completed",
            Milestone.due_date.between(start, end),
            Project.archived_at.is_(None),
        )
    )
    deadlines = select(Project).where(
        Project.status.in_(("planned", "active", "on_hold")), Project.archived_at.is_(None),
        Project.deadline.between(start, end),
    )  # fmt: skip
    items = [
        {"type": "milestone", "entity_type": "milestone", "id": m.id, "title": f"{m.title} ({name})",
         "date": m.due_date, "status": m.status, "project_id": m.project_id}
        for m, name in (await session.execute(milestones)).all()
    ]  # fmt: skip
    items += [
        {"type": "project", "entity_type": "project", "id": p.id, "title": f"{p.name} deadline",
         "date": p.deadline, "status": p.status, "project_id": p.id}
        for p in (await session.execute(deadlines)).scalars()
    ]  # fmt: skip
    return items


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    stmt = (
        select(Project)
        .where(Project.archived_at.is_(None), Project.name.ilike(like_pattern(q)))
        .order_by(Project.updated_at.desc())
        .limit(limit)
    )
    return [
        {"type": "project", "id": p.id, "title": p.name, "subtitle": p.status}
        for p in (await session.execute(stmt)).scalars()
    ]
