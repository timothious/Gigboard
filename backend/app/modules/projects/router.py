import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.http import Page, PageParams, apply_sort, paginate, set_etag
from app.modules.auth.deps import CurrentAuthDep
from app.modules.projects import service
from app.modules.projects.models import Project
from app.modules.projects.schemas import (
    FromProposalIn,
    MilestoneCreate,
    MilestoneOut,
    MilestonePatch,
    ProjectCreate,
    ProjectOut,
    ProjectPatch,
    ReorderIn,
    StatusIn,
)
from app.modules.settings import service as settings_service

router = APIRouter(tags=["projects"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]

SORTABLE = {
    "name": Project.name,
    "status": Project.status,
    "deadline": Project.deadline,
    "start_date": Project.start_date,
    "created_at": Project.created_at,
    "updated_at": Project.updated_at,
}


async def _one(session: AsyncSession, project: Project) -> ProjectOut:
    return (await service.to_out(session, [project]))[0]


async def _today(session: AsyncSession, auth: CurrentAuthDep) -> date:
    return clock.today(await settings_service.get_value(session, auth.user, "timezone"))


@router.get("/projects")
async def list_projects(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    platform_id: uuid.UUID | None = None,
    proposal_id: uuid.UUID | None = None,
    deadline__lte: date | None = None,
    include_archived: bool = False,
) -> Page[ProjectOut]:
    stmt = service.list_stmt(
        q=q, status=status, client_id=client_id, platform_id=platform_id, proposal_id=proposal_id,
        deadline_lte=deadline__lte, include_archived=include_archived,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, SORTABLE, (Project.created_at.desc(), Project.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=await service.to_out(session, [r[0] for r in rows]),
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/projects", status_code=201)
async def create_project(
    body: ProjectCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> ProjectOut:
    base = await settings_service.get_value(session, auth.user, "base_currency")
    project = await service.create(session, body, base_currency=base)
    response.headers["Location"] = f"/api/v1/projects/{project.id}"
    return await _one(session, project)


@router.post("/proposals/{proposal_id}/create-project", status_code=201)
async def create_from_proposal(
    proposal_id: uuid.UUID, response: Response, session: SessionDep, body: FromProposalIn | None = None
) -> ProjectOut:
    project = await service.create_from_proposal(session, proposal_id, body or FromProposalIn())
    response.headers["Location"] = f"/api/v1/projects/{project.id}"
    return await _one(session, project)


@router.get("/projects/{project_id}")
async def get_project(project_id: uuid.UUID, response: Response, session: SessionDep) -> ProjectOut:
    project = await service.get(session, project_id)
    set_etag(response, project.version)
    return await _one(session, project)


@router.patch("/projects/{project_id}")
async def patch_project(
    project_id: uuid.UUID,
    body: ProjectPatch,
    response: Response,
    session: SessionDep,
    if_match: IfMatch = None,
) -> ProjectOut:
    project = await service.get(session, project_id)
    await service.update(session, project, body, if_match)
    set_etag(response, project.version)
    return await _one(session, project)


@router.post("/projects/{project_id}/status")
async def change_status(project_id: uuid.UUID, body: StatusIn, session: SessionDep) -> ProjectOut:
    project = await service.change_status(session, project_id, body.to_status, override=body.override)
    return await _one(session, project)


@router.post("/projects/{project_id}/archive")
async def archive_project(project_id: uuid.UUID, session: SessionDep) -> ProjectOut:
    return await _one(
        session, await service.set_archived(session, await service.get(session, project_id), True)
    )


@router.post("/projects/{project_id}/unarchive")
async def unarchive_project(project_id: uuid.UUID, session: SessionDep) -> ProjectOut:
    return await _one(
        session, await service.set_archived(session, await service.get(session, project_id), False)
    )


@router.get("/projects/{project_id}/milestones")
async def list_milestones(
    project_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep
) -> list[MilestoneOut]:
    await service.get(session, project_id)
    milestones = await service.list_milestones(session, project_id)
    return await service.milestone_outs(session, milestones, await _today(session, auth))


@router.post("/projects/{project_id}/milestones", status_code=201)
async def create_milestone(
    project_id: uuid.UUID, body: MilestoneCreate, session: SessionDep, auth: CurrentAuthDep
) -> MilestoneOut:
    milestone = await service.add_milestone(session, project_id, body)
    return (await service.milestone_outs(session, [milestone], await _today(session, auth)))[0]


@router.post("/projects/{project_id}/milestones/reorder", status_code=204)
async def reorder_milestones(project_id: uuid.UUID, body: ReorderIn, session: SessionDep) -> None:
    await service.reorder_milestones(session, project_id, body.ordered_ids)


@router.get("/milestones/{milestone_id}")
async def get_milestone(milestone_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep) -> MilestoneOut:
    milestone = await service.get_milestone(session, milestone_id)
    return (await service.milestone_outs(session, [milestone], await _today(session, auth)))[0]


@router.patch("/milestones/{milestone_id}")
async def patch_milestone(
    milestone_id: uuid.UUID, body: MilestonePatch, session: SessionDep, auth: CurrentAuthDep
) -> MilestoneOut:
    milestone = await service.update_milestone(
        session, await service.get_milestone(session, milestone_id), body
    )
    return (await service.milestone_outs(session, [milestone], await _today(session, auth)))[0]


@router.delete("/milestones/{milestone_id}", status_code=204)
async def delete_milestone(milestone_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete_milestone(session, await service.get_milestone(session, milestone_id))
