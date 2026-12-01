import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field

from app.core.http import RequestModel, ResponseModel


class ActivityOut(ResponseModel):
    id: uuid.UUID
    occurred_at: datetime
    entity_type: str
    entity_id: uuid.UUID
    activity_type: str
    summary: str
    changes: dict[str, Any] | None
    actor: str
    client_id: uuid.UUID | None
    project_id: uuid.UUID | None


class ActivityPage(ResponseModel):
    items: list[ActivityOut]
    next_cursor: str | None


class NoteCreate(RequestModel):
    body: Annotated[str, Field(min_length=1, max_length=20000)]
    note_type: Literal["note", "call", "email", "meeting", "message"] = "note"
    occurred_at: AwareDatetime | None = None


class NotePatch(RequestModel):
    body: Annotated[str, Field(min_length=1, max_length=20000)] | None = None
    note_type: Literal["note", "call", "email", "meeting", "message"] | None = None
    occurred_at: AwareDatetime | None = None
    is_pinned: bool | None = None


class NoteOut(ResponseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    note_type: str
    body: str
    occurred_at: datetime
    is_pinned: bool
    edit_count: int
    created_at: datetime
    updated_at: datetime
