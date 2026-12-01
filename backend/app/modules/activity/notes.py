import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.entities import BY_TYPE, Entity
from app.core.errors import not_found
from app.core.http import require_fields
from app.modules.activity import service as activity
from app.modules.activity.models import Note
from app.modules.activity.schemas import NoteCreate


async def list_notes(session: AsyncSession, entity: Entity, entity_id: uuid.UUID) -> list[Note]:
    stmt = (
        select(Note)
        .where(Note.entity_type == entity.type, Note.entity_id == entity_id, Note.deleted_at.is_(None))
        .order_by(Note.is_pinned.desc(), Note.occurred_at.desc(), Note.id.desc())
    )
    return list((await session.execute(stmt)).scalars())


async def add_note(session: AsyncSession, entity: Entity, parent: Any, body: NoteCreate) -> Note:
    note = Note(
        entity_type=entity.type, entity_id=parent.id, note_type=body.note_type, body=body.body,
        occurred_at=body.occurred_at or clock.now(),
    )  # fmt: skip
    session.add(note)
    await session.flush()
    activity.record(
        session, entity_type="note", entity_id=note.id, activity_type="created",
        summary=f"{body.note_type.capitalize()} added to {entity.type}",
        changes={"parent": {"old": None, "new": f"{entity.type}:{parent.id}"}},
        client_id=entity.client_id_of(parent),
        project_id=entity.project_id_of(parent),
    )  # fmt: skip
    await session.commit()
    return note


async def _get(session: AsyncSession, note_id: uuid.UUID) -> Note:
    note = await session.get(Note, note_id)
    if note is None or note.deleted_at is not None:
        raise not_found("Note")
    return note


async def _scope(session: AsyncSession, note: Note) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """The (client, project) the note's parent belongs to, for the activity timelines."""
    entity = BY_TYPE[note.entity_type]
    parent = await session.get(entity.model, note.entity_id)
    if parent is None:
        return None, None
    return entity.client_id_of(parent), entity.project_id_of(parent)


async def update_note(session: AsyncSession, note_id: uuid.UUID, changes: dict[str, Any]) -> Note:
    """CLI-05: an edit bumps edit_count, keeps the prior body and logs the diff."""
    note = await _get(session, note_id)
    require_fields(changes, "body", "note_type", "occurred_at", "is_pinned")
    diff: dict[str, Any] = {}
    if "body" in changes and changes["body"] != note.body:
        diff["body"] = {"old": note.body, "new": changes["body"]}
        note.previous_body = note.body
        note.edit_count += 1
    for key in ("note_type", "occurred_at", "is_pinned"):
        if key in changes and changes[key] != getattr(note, key):
            diff[key] = {
                "old": activity.jsonable(getattr(note, key)), "new": activity.jsonable(changes[key])
            }  # fmt: skip
    for key in ("body", "note_type", "occurred_at", "is_pinned"):
        if key in changes:
            setattr(note, key, changes[key])
    if diff:
        client_id, project_id = await _scope(session, note)
        activity.record(
            session, entity_type="note", entity_id=note.id, activity_type="updated",
            summary=f"Note edited on {note.entity_type}", changes=diff,
            client_id=client_id, project_id=project_id,
        )  # fmt: skip
    await session.commit()
    return note


async def delete_note(session: AsyncSession, note_id: uuid.UUID) -> None:
    note = await _get(session, note_id)
    note.deleted_at = clock.now()
    client_id, project_id = await _scope(session, note)
    activity.record(
        session, entity_type="note", entity_id=note.id, activity_type="deleted",
        summary=f"Note removed from {note.entity_type}", client_id=client_id, project_id=project_id,
    )  # fmt: skip
    await session.commit()
