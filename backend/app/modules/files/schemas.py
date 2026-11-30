import uuid
from datetime import datetime

from app.core.http import ResponseModel


class AttachmentOut(ResponseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    original_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    created_at: datetime
