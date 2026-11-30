import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.http import ResponseModel
from app.modules.search import service

router = APIRouter(tags=["search"])


class SearchHit(ResponseModel):
    type: str
    id: uuid.UUID
    title: str
    subtitle: str | None


@router.get("/search")
async def global_search(
    session: Annotated[AsyncSession, Depends(get_session)],
    q: Annotated[str, Query(min_length=1, max_length=100)],
    types: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[SearchHit]:
    hits = await service.search(session, q, types.split(",") if types else None, limit)
    return [SearchHit.model_validate(h) for h in hits]
