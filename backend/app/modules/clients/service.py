import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import conflict, not_found
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.clients.models import Client, Contact
from app.modules.clients.schemas import ClientCreate, ContactCreate
from app.modules.projects.models import Project
from app.modules.reference.models import Currency, Platform


async def get(session: AsyncSession, client_id: uuid.UUID) -> Client:
    client = await session.get(Client, client_id)
    if client is None:
        raise not_found("Client")
    return client


async def _check_refs(session: AsyncSession, data: dict[str, Any]) -> None:
    await ensure_exists(session, Platform, data.get("acquisition_platform_id"), "acquisition_platform_id")
    await ensure_exists(session, Currency, data.get("default_currency"), "default_currency")


def new_client(data: dict[str, Any]) -> Client:
    return Client(**data)


async def create(session: AsyncSession, body: ClientCreate) -> Client:
    data = body.model_dump()
    await _check_refs(session, data)
    client = new_client(data)
    session.add(client)
    await session.flush()
    record_created(session, client)
    await session.commit()
    return client


def record_created(session: AsyncSession, client: Client, summary: str | None = None) -> None:
    activity.record(
        session, entity_type="client", entity_id=client.id, activity_type="created",
        summary=summary or f"Client created: {client.name}", client_id=client.id,
    )  # fmt: skip


def list_stmt(
    *, q: str | None, status: str | None, platform_id: uuid.UUID | None, include_archived: bool
) -> Any:
    stmt = select(Client)
    if not include_archived:
        stmt = stmt.where(Client.archived_at.is_(None))
    if status:
        stmt = stmt.where(Client.status == status)
    if platform_id:
        stmt = stmt.where(Client.acquisition_platform_id == platform_id)
    if q:
        pattern = like_pattern(q)
        stmt = stmt.where(Client.name.ilike(pattern) | Client.company.ilike(pattern))
    return stmt


async def update(
    session: AsyncSession, client: Client, changes: dict[str, Any], if_match: str | None
) -> Client:
    check_if_match(if_match, client.version)
    require_fields(changes, "name", "status")
    await _check_refs(session, changes)
    old = activity.snapshot(client, changes.keys())
    for key, value in changes.items():
        setattr(client, key, value)
    diff = activity.diff(old, activity.snapshot(client, changes.keys()))
    if diff:
        client.touch()
        activity.record(
            session, entity_type="client", entity_id=client.id, activity_type="updated",
            summary=f"Client updated: {client.name}", changes=diff, client_id=client.id,
        )  # fmt: skip
    await session.commit()
    return client


async def set_archived(
    session: AsyncSession, client: Client, archived: bool, *, force: bool = False
) -> Client:
    if archived == (client.archived_at is not None):
        return client
    if archived and not force:  # BR-16: confirm first; the projects themselves are never archived
        open_projects = (
            await session.execute(
                select(func.count()).where(
                    Project.client_id == client.id,
                    Project.archived_at.is_(None),
                    Project.status.in_(("planned", "active", "on_hold")),
                )
            )
        ).scalar_one()
        if open_projects:
            raise conflict(
                "confirmation_required",
                f"This client has {open_projects} open projects. Archiving the client keeps them active.",
                [{"open_projects": open_projects}],
            )
    client.archived_at = clock.now() if archived else None
    client.touch()
    activity.record(
        session, entity_type="client", entity_id=client.id,
        activity_type="archived" if archived else "unarchived",
        summary=f"Client {'archived' if archived else 'restored'}: {client.name}", client_id=client.id,
    )  # fmt: skip
    await session.commit()
    return client


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    pattern = like_pattern(q)
    stmt = (
        select(Client)
        .where(Client.archived_at.is_(None), Client.name.ilike(pattern) | Client.company.ilike(pattern))
        .order_by(Client.name)
        .limit(limit)
    )
    return [
        {"type": "client", "id": c.id, "title": c.name, "subtitle": c.company}
        for c in (await session.execute(stmt)).scalars()
    ]


# --- contacts ------------------------------------------------------------------------------


async def list_contacts(session: AsyncSession, client_id: uuid.UUID) -> list[Contact]:
    stmt = (
        select(Contact)
        .where(Contact.client_id == client_id)
        .order_by(Contact.is_primary.desc(), Contact.full_name)
    )
    return list((await session.execute(stmt)).scalars())


async def _unset_primary(session: AsyncSession, client_id: uuid.UUID, except_id: uuid.UUID | None) -> None:
    for other in await list_contacts(session, client_id):
        if other.is_primary and other.id != except_id:
            other.is_primary = False
    await session.flush()


async def add_contact(
    session: AsyncSession, client: Client, body: ContactCreate | dict[str, Any], *, commit: bool = True
) -> Contact:
    data = body if isinstance(body, dict) else body.model_dump()
    if data.get("is_primary"):
        await _unset_primary(session, client.id, None)
    contact = Contact(client_id=client.id, **data)
    session.add(contact)
    await session.flush()
    activity.record(
        session, entity_type="contact", entity_id=contact.id, activity_type="created",
        summary=f"Contact added: {contact.full_name}", client_id=client.id,
    )  # fmt: skip
    if commit:
        await session.commit()
    return contact


async def get_contact(session: AsyncSession, contact_id: uuid.UUID) -> Contact:
    contact = await session.get(Contact, contact_id)
    if contact is None:
        raise not_found("Contact")
    return contact


async def update_contact(session: AsyncSession, contact: Contact, changes: dict[str, Any]) -> Contact:
    require_fields(changes, "full_name", "is_primary")
    old = activity.snapshot(contact, changes.keys())
    if changes.get("is_primary"):
        await _unset_primary(session, contact.client_id, contact.id)
    for key, value in changes.items():
        setattr(contact, key, value)
    diff = activity.diff(old, activity.snapshot(contact, changes.keys()))
    if diff:
        activity.record(
            session, entity_type="contact", entity_id=contact.id, activity_type="updated",
            summary=f"Contact updated: {contact.full_name}", changes=diff, client_id=contact.client_id,
        )  # fmt: skip
    await session.commit()
    return contact


async def delete_contact(session: AsyncSession, contact: Contact) -> None:
    activity.record(
        session, entity_type="contact", entity_id=contact.id, activity_type="deleted",
        summary=f"Contact removed: {contact.full_name}", client_id=contact.client_id,
    )  # fmt: skip
    await session.delete(contact)
    await session.commit()
