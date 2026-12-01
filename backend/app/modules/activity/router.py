import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.entities import get_entity
from app.modules.activity import notes, service
from app.modules.activity.schemas import (
    ActivityOut,
    ActivityPage,
    NoteCreate,
    NoteOut,
    NotePatch,
)

router = APIRouter(tags=["activity"])


@router.get("/activities")
async def list_activities(
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
    date_from: Annotated[datetime | None, Query(alias="from")] = None,
    date_to: Annotated[datetime | None, Query(alias="to")] = None,
    entity_type__in: str | None = None,
    activity_type__in: str | None = None,
    entity_id: uuid.UUID | None = None,
    q: str | None = None,
) -> ActivityPage:
    rows, next_cursor = await service.list_activities(
        session,
        limit=limit,
        cursor=cursor,
        date_from=date_from,
        date_to=date_to,
        entity_types=entity_type__in.split(",") if entity_type__in else None,
        activity_types=activity_type__in.split(",") if activity_type__in else None,
        entity_id=entity_id,
        q=q,
    )
    return ActivityPage(items=[ActivityOut.model_validate(r) for r in rows], next_cursor=next_cursor)


@router.get("/{entity_type}/{entity_id}/activities")
async def entity_activities(
    entity_type: str,
    entity_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
) -> ActivityPage:
    entity, _ = await get_entity(session, entity_type, entity_id)
    # A project's history includes everything recorded against it (tasks, milestones, time).
    is_project = entity.type == "project"
    rows, next_cursor = await service.list_activities(
        session, limit=limit, cursor=cursor,
        project_id=entity_id if is_project else None, entity_id=None if is_project else entity_id,
    )  # fmt: skip
    return ActivityPage(items=[ActivityOut.model_validate(r) for r in rows], next_cursor=next_cursor)


@router.get("/{entity_type}/{entity_id}/notes")
async def list_notes(
    entity_type: str, entity_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)]
) -> list[NoteOut]:
    entity, _ = await get_entity(session, entity_type, entity_id)
    return [NoteOut.model_validate(n) for n in await notes.list_notes(session, entity, entity_id)]


@router.post("/{entity_type}/{entity_id}/notes", status_code=201)
async def create_note(
    entity_type: str,
    entity_id: uuid.UUID,
    body: NoteCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> NoteOut:
    entity, parent = await get_entity(session, entity_type, entity_id)
    return NoteOut.model_validate(await notes.add_note(session, entity, parent, body))


@router.patch("/notes/{note_id}")
async def patch_note(
    note_id: uuid.UUID, body: NotePatch, session: Annotated[AsyncSession, Depends(get_session)]
) -> NoteOut:
    return NoteOut.model_validate(
        await notes.update_note(session, note_id, body.model_dump(exclude_unset=True))
    )


@router.delete("/notes/{note_id}", status_code=204)
async def delete_note(note_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)]) -> None:
    await notes.delete_note(session, note_id)
