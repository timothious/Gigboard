import uuid
from datetime import date, datetime

from app.core.http import ResponseModel


class CalendarItem(ResponseModel):
    type: str  # task, milestone, project, follow_up, interview, invoice, reminder
    entity_type: str
    id: uuid.UUID
    title: str
    date: date
    starts_at: datetime | None = None
    status: str | None = None
    project_id: uuid.UUID | None = None  # set for milestones, so the UI can link to the project
