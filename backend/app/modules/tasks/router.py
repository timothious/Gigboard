import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.errors import AppError
from app.core.http import Page, PageParams, apply_sort, paginate, set_etag
from app.modules.auth.deps import CurrentAuthDep
from app.modules.settings import service as settings_service
from app.modules.tasks import service
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import (
    BoardColumn,
    ChecklistItemCreate,
    ChecklistItemOut,
    ChecklistItemPatch,
    HistoryOut,
    MoveIn,
    StatusIn,
    TaskCreate,
    TaskOut,
    TaskPatch,
    TaskStatusOut,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]

SORTABLE = {
    "title": Task.title,
    "status": Task.status,
    "due_date": Task.due_date,
    "created_at": Task.created_at,
    "updated_at": Task.updated_at,
}


async def _today(session: AsyncSession, auth: CurrentAuthDep) -> date:
    return clock.today(await settings_service.get_value(session, auth.user, "timezone"))


@router.get("")
async def list_tasks(
    session: SessionDep,
    auth: CurrentAuthDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    project_id: uuid.UUID | None = None,
    milestone_id: uuid.UUID | None = None,
    parent_task_id: uuid.UUID | None = None,
    status__in: str | None = None,
    priority__in: str | None = None,
    due_date__lte: date | None = None,
    due_date__gte: date | None = None,
    overdue: bool = False,
    section: Annotated[str | None, Query(description="My Tasks: " + ", ".join(service.SECTIONS))] = None,
) -> Page[TaskOut]:
    if section is not None and section not in service.SECTIONS:
        raise AppError(400, "bad_request", f"Unknown section '{section}'.")
    today = await _today(session, auth)
    stmt = service.list_stmt(
        today=today, q=q, project_id=project_id, milestone_id=milestone_id,
        statuses=status__in.split(",") if status__in else None,
        priorities=priority__in.split(",") if priority__in else None,
        due_lte=due_date__lte, due_gte=due_date__gte, overdue=overdue, section=section,
        parent_task_id=parent_task_id,
    )  # fmt: skip
    stmt = apply_sort(
        stmt, params.sort, SORTABLE, (Task.due_date.asc().nulls_last(), Task.created_at, Task.id)
    )
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[service.to_out(r, today) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.get("/board")
async def board(
    session: SessionDep, auth: CurrentAuthDep, project_id: uuid.UUID | None = None
) -> list[BoardColumn]:
    today = await _today(session, auth)
    columns = await service.board(session, project_id)
    return [
        BoardColumn(status=s, tasks=[service.to_out(r, today) for r in rows]) for s, rows in columns.items()
    ]


@router.post("", status_code=201)
async def create_task(
    body: TaskCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> TaskOut:
    task = await service.create(session, body)
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return service.to_out(await service.get_row(session, task.id), await _today(session, auth))


@router.get("/{task_id}")
async def get_task(
    task_id: uuid.UUID, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> TaskOut:
    row = await service.get_row(session, task_id)
    set_etag(response, row[0].version)
    return service.to_out(row, await _today(session, auth))


@router.patch("/{task_id}")
async def patch_task(
    task_id: uuid.UUID,
    body: TaskPatch,
    response: Response,
    session: SessionDep,
    auth: CurrentAuthDep,
    if_match: IfMatch = None,
) -> TaskOut:
    task = await service.get(session, task_id)
    await service.update(session, task, body, if_match)
    set_etag(response, task.version)
    return service.to_out(await service.get_row(session, task_id), await _today(session, auth))


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: uuid.UUID, session: SessionDep, confirm: bool = False) -> None:
    await service.delete(session, task_id, confirm=confirm)


@router.post("/{task_id}/status")
async def change_status(
    task_id: uuid.UUID, body: StatusIn, session: SessionDep, auth: CurrentAuthDep
) -> TaskStatusOut:
    row, entry = await service.change_status(session, task_id, body)
    out = service.to_out(row, await _today(session, auth))
    return TaskStatusOut(
        **out.model_dump(), history_entry=HistoryOut.model_validate(entry) if entry else None
    )


@router.post("/{task_id}/move")
async def move_task(task_id: uuid.UUID, body: MoveIn, session: SessionDep, auth: CurrentAuthDep) -> TaskOut:
    return service.to_out(await service.move(session, task_id, body), await _today(session, auth))


@router.get("/{task_id}/history")
async def task_history(task_id: uuid.UUID, session: SessionDep) -> list[HistoryOut]:
    return [HistoryOut.model_validate(h) for h in await service.history(session, task_id)]


@router.get("/{task_id}/checklist")
async def get_checklist(task_id: uuid.UUID, session: SessionDep) -> list[ChecklistItemOut]:
    return [ChecklistItemOut.model_validate(i) for i in await service.checklist(session, task_id)]


@router.post("/{task_id}/checklist", status_code=201)
async def add_checklist_item(
    task_id: uuid.UUID, body: ChecklistItemCreate, session: SessionDep
) -> ChecklistItemOut:
    return ChecklistItemOut.model_validate(await service.add_checklist_item(session, task_id, body))


@router.patch("/{task_id}/checklist/{item_id}")
async def patch_checklist_item(
    task_id: uuid.UUID, item_id: uuid.UUID, body: ChecklistItemPatch, session: SessionDep
) -> ChecklistItemOut:
    item = await service.get_checklist_item(session, task_id, item_id)
    return ChecklistItemOut.model_validate(await service.update_checklist_item(session, item, body))


@router.delete("/{task_id}/checklist/{item_id}", status_code=204)
async def delete_checklist_item(task_id: uuid.UUID, item_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete_checklist_item(session, await service.get_checklist_item(session, task_id, item_id))
