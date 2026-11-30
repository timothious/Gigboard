from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import CurrentAuthDep
from app.modules.settings import service
from app.modules.settings.schemas import BusinessProfile, BusinessProfileOut, SettingsPatch

router = APIRouter(prefix="/settings", tags=["settings"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def get_settings(auth: CurrentAuthDep, session: SessionDep) -> dict[str, Any]:
    return await service.get_all(session, auth.user)


@router.patch("")
async def patch_settings(body: SettingsPatch, auth: CurrentAuthDep, session: SessionDep) -> dict[str, Any]:
    return await service.update(session, auth.user, body)


@router.get("/business-profile")
async def get_business_profile(auth: CurrentAuthDep, session: SessionDep) -> BusinessProfileOut:
    return BusinessProfileOut.model_validate(
        (await service.get_business_profile(session, auth.user)).model_dump()
    )


@router.put("/business-profile")
async def put_business_profile(
    body: BusinessProfile, auth: CurrentAuthDep, session: SessionDep
) -> BusinessProfileOut:
    saved = await service.put_business_profile(session, auth.user, body)
    return BusinessProfileOut.model_validate(saved.model_dump())
