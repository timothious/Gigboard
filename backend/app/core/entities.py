"""Registry of entities that support the generic notes, attachments, tags and activity routes."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base
from app.core.errors import not_found
from app.modules.clients.models import Client
from app.modules.finance.models import Expense, Invoice
from app.modules.leads.models import Lead
from app.modules.projects.models import Project
from app.modules.proposals.models import Proposal
from app.modules.reminders.models import Reminder
from app.modules.tasks.models import Task

ModelClass = type[Base]


@dataclass(frozen=True)
class Entity:
    type: str  # singular name stored in activities.entity_type
    model: ModelClass
    client_id_of: Callable[[Any], uuid.UUID | None]  # denormalised client for the timeline
    project_id_of: Callable[[Any], uuid.UUID | None]  # denormalised project for the timeline


ENTITIES: dict[str, Entity] = {
    "leads": Entity("lead", Lead, lambda o: o.client_id, lambda o: None),
    "clients": Entity("client", Client, lambda o: o.id, lambda o: None),
    "proposals": Entity("proposal", Proposal, lambda o: o.client_id, lambda o: None),
    "projects": Entity("project", Project, lambda o: o.client_id, lambda o: o.id),
    "tasks": Entity("task", Task, lambda o: None, lambda o: o.project_id),
    "invoices": Entity("invoice", Invoice, lambda o: o.client_id, lambda o: o.project_id),
    "expenses": Entity("expense", Expense, lambda o: None, lambda o: o.project_id),
    "reminders": Entity("reminder", Reminder, lambda o: None, lambda o: None),
}
BY_TYPE = {e.type: e for e in ENTITIES.values()}


async def get_entity(session: AsyncSession, plural: str, entity_id: uuid.UUID) -> tuple[Entity, Any]:
    """Resolves a path like /leads/{id}; unknown types and missing rows are both 404."""
    entity = ENTITIES.get(plural)
    row = await session.get(entity.model, entity_id) if entity else None
    if entity is None or row is None:
        raise not_found()
    return entity, row
