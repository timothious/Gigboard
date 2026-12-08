import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field

from app.core.http import RequestModel, ResponseModel


class BackupIn(RequestModel):
    encrypt: bool | None = None  # None: follow the "encrypt backups" setting


class BackupStarted(ResponseModel):
    status: Literal["running"]


class Verification(ResponseModel):
    verified_at: datetime
    ok: bool
    problems: list[str]


class BackupOut(ResponseModel):
    id: str
    status: str  # ready, running or incomplete
    created_at: datetime | None = None
    trigger: str | None = None
    schema_revision: str | None = None
    encrypted: bool = False
    size_bytes: int | None = None
    attachments: int = 0
    verification: Verification | None = None


class RestoreIn(RequestModel):
    confirm_phrase: str


class RestoreOut(ResponseModel):
    restored: str
    snapshot: str
    missing_attachments: int


class WipeIn(RequestModel):
    confirm_phrase: str
    password: Annotated[str, Field(max_length=256)]


class WipeOut(ResponseModel):
    snapshot: str


class AuditOut(ResponseModel):
    id: uuid.UUID
    occurred_at: datetime
    event: str
    ip: str | None
    user_agent: str | None
    details: dict[str, Any] | None
