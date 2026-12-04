import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator

from app.core.http import RequestModel, ResponseModel

# Events whose accept needs no extra choice from the owner; payments always need a project or invoice.
AUTO_ACCEPTABLE = ("new_enquiry", "proposal_viewed", "invite", "offer", "hired", "declined")
Names = Annotated[list[Annotated[str, Field(min_length=1, max_length=100)]], Field(max_length=20)]


class IntegrationConfig(RequestModel):
    """Non-secret settings. Gmail needs the OAuth client id from the owner's own Google Cloud project."""

    client_id: Annotated[str, Field(max_length=300)] | None = None
    labels: Names | None = None
    senders: Names | None = None
    store_body: bool | None = None


class IntegrationPatch(RequestModel):
    is_enabled: bool | None = None
    config: IntegrationConfig | None = None
    client_secret: Annotated[str, Field(min_length=1, max_length=300)] | None = None  # write-only
    sync_interval_minutes: Annotated[int, Field(ge=5, le=1440)] | None = None
    auto_accept: dict[str, bool] | None = None

    @field_validator("auto_accept")
    @classmethod
    def _known_events(cls, v: dict[str, bool] | None) -> dict[str, bool] | None:
        if v and not set(v) <= set(AUTO_ACCEPTABLE):
            raise ValueError(f"Only these events can be auto-accepted: {', '.join(AUTO_ACCEPTABLE)}.")
        return v


class DisconnectIn(RequestModel):
    delete_payloads: bool = False


class IntegrationOut(ResponseModel):
    id: uuid.UUID
    provider: str
    name: str
    is_enabled: bool
    status: str
    connected: bool
    has_client_secret: bool
    config: dict[str, Any]
    auto_accept: dict[str, Any]
    sync_interval_minutes: int
    last_sync_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    consecutive_failures: int
    paused_until: datetime | None
    queue_size: int
    redirect_uri: str


class TestOut(ResponseModel):
    ok: bool
    detail: str


class SyncStarted(ResponseModel):
    job_id: uuid.UUID
    status: str


class SyncLogOut(ResponseModel):
    id: uuid.UUID
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    items_fetched: int
    items_created: int
    items_skipped: int
    items_failed: int
    error_message: str | None


class AuthorizationOut(ResponseModel):
    authorization_url: str


class SourceOut(ResponseModel):
    sender: str
    subject: str
    snippet: str | None
    received_at: datetime
    event_type: str


class PendingOut(ResponseModel):
    id: uuid.UUID
    integration_id: uuid.UUID
    target_type: str
    action: str
    confidence: float
    matched_entity_id: uuid.UUID | None
    match_candidates: list[dict[str, Any]]
    proposed_data: dict[str, Any]
    source: SourceOut | None
    status: str
    resolved_at: datetime | None
    resulting_entity_id: uuid.UUID | None
    created_at: datetime


class AcceptIn(RequestModel):
    overrides: dict[str, Any] = {}
    link_to_id: uuid.UUID | None = None


class BulkIn(RequestModel):
    ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)]
    action: Literal["accept", "reject", "ignore"]


class BulkOut(ResponseModel):
    done: int
    failed: list[uuid.UUID]


class EmailEventOut(ResponseModel):
    id: uuid.UUID
    integration_id: uuid.UUID
    received_at: datetime
    from_address: str
    subject: str
    snippet: str | None
    event_type: str
    confidence: float
    extracted: dict[str, Any] | None
    processing_status: str
    error_count: int
