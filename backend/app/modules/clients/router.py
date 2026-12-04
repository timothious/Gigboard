import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.http import Page, PageParams, apply_sort, paginate, set_etag
from app.modules.activity import service as activity
from app.modules.activity.schemas import ActivityOut, ActivityPage
from app.modules.clients import service
from app.modules.clients.models import Client, Contact
from app.modules.clients.schemas import (
    ClientCreate,
    ClientDetail,
    ClientOut,
    ClientPatch,
    ClientRow,
    ContactCreate,
    ContactOut,
    ContactPatch,
)
from app.modules.finance import revenue

router = APIRouter(tags=["clients"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]

SORTABLE = {
    "name": Client.name,
    "company": Client.company,
    "created_at": Client.created_at,
    "updated_at": Client.updated_at,
}


async def _rows(session: AsyncSession, clients: list[Client]) -> list[ClientRow]:
    financials = await revenue.client_financials(session, [c.id for c in clients])
    return [
        ClientRow(**ClientOut.model_validate(c).model_dump(), **financials[c.id].model_dump())
        for c in clients
    ]


async def _detail(session: AsyncSession, client: Client) -> ClientDetail:
    contacts = await service.list_contacts(session, client.id)
    return ClientDetail(
        **(await _rows(session, [client]))[0].model_dump(),
        contacts=[ContactOut.model_validate(c) for c in contacts],
    )


@router.get("/clients")
async def list_clients(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    status: str | None = None,
    acquisition_platform_id: uuid.UUID | None = None,
    include_archived: bool = False,
) -> Page[ClientRow]:
    stmt = service.list_stmt(
        q=q, status=status, platform_id=acquisition_platform_id, include_archived=include_archived
    )
    stmt = apply_sort(stmt, params.sort, SORTABLE, (Client.name, Client.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=await _rows(session, [r[0] for r in rows]),
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/clients", status_code=201)
async def create_client(body: ClientCreate, response: Response, session: SessionDep) -> ClientDetail:
    client = await service.create(session, body)
    response.headers["Location"] = f"/api/v1/clients/{client.id}"
    set_etag(response, client.version)
    return await _detail(session, client)


@router.get("/clients/{client_id}")
async def get_client(client_id: uuid.UUID, response: Response, session: SessionDep) -> ClientDetail:
    client = await service.get(session, client_id)
    set_etag(response, client.version)
    return await _detail(session, client)


@router.patch("/clients/{client_id}")
async def patch_client(
    client_id: uuid.UUID, body: ClientPatch, response: Response, session: SessionDep, if_match: IfMatch = None
) -> ClientDetail:
    client = await service.get(session, client_id)
    await service.update(session, client, body.model_dump(exclude_unset=True), if_match)
    set_etag(response, client.version)
    return await _detail(session, client)


@router.post("/clients/{client_id}/archive")
async def archive_client(client_id: uuid.UUID, session: SessionDep, force: bool = False) -> ClientOut:
    client = await service.get(session, client_id)
    return ClientOut.model_validate(await service.set_archived(session, client, True, force=force))


@router.post("/clients/{client_id}/unarchive")
async def unarchive_client(client_id: uuid.UUID, session: SessionDep) -> ClientOut:
    client = await service.get(session, client_id)
    return ClientOut.model_validate(await service.set_archived(session, client, False))


@router.get("/clients/{client_id}/timeline")
async def client_timeline(
    client_id: uuid.UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
) -> ActivityPage:
    await service.get(session, client_id)
    rows, next_cursor = await activity.list_activities(
        session, limit=limit, cursor=cursor, client_id=client_id
    )
    return ActivityPage(items=[ActivityOut.model_validate(r) for r in rows], next_cursor=next_cursor)


@router.get("/clients/{client_id}/contacts")
async def list_contacts(client_id: uuid.UUID, session: SessionDep) -> list[ContactOut]:
    await service.get(session, client_id)
    return [ContactOut.model_validate(c) for c in await service.list_contacts(session, client_id)]


@router.post("/clients/{client_id}/contacts", status_code=201)
async def create_contact(client_id: uuid.UUID, body: ContactCreate, session: SessionDep) -> ContactOut:
    client = await service.get(session, client_id)
    return ContactOut.model_validate(await service.add_contact(session, client, body))


@router.patch("/contacts/{contact_id}")
async def patch_contact(contact_id: uuid.UUID, body: ContactPatch, session: SessionDep) -> ContactOut:
    contact: Contact = await service.get_contact(session, contact_id)
    updated = await service.update_contact(session, contact, body.model_dump(exclude_unset=True))
    return ContactOut.model_validate(updated)


@router.delete("/contacts/{contact_id}", status_code=204)
async def delete_contact(contact_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete_contact(session, await service.get_contact(session, contact_id))
