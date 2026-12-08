from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import validation_error
from app.modules.activity import service as activity
from app.modules.auth.models import User
from app.modules.reference import service as reference
from app.modules.settings.models import Setting
from app.modules.settings.schemas import BusinessProfile, SettingsPatch

DEFAULTS: dict[str, Any] = {
    "base_currency": "USD",
    "timezone": "UTC",
    "theme": "system",
    "date_format": "YYYY-MM-DD",
    "week_start": "monday",
    "proposal_ttl_days": 30,
    "backup_encrypt": False,
    "auto_lock_minutes": 0,
}
BUSINESS_PROFILE_KEY = "business_profile"


async def _rows(session: AsyncSession, user: User) -> dict[str, Setting]:
    result = await session.execute(select(Setting).where(Setting.user_id == user.id))
    return {s.key: s for s in result.scalars()}


async def get_all(session: AsyncSession, user: User) -> dict[str, Any]:
    rows = await _rows(session, user)
    return {k: rows[k].value if k in rows else default for k, default in DEFAULTS.items()}


async def get_value(session: AsyncSession, user: User, key: str) -> Any:
    return (await get_all(session, user))[key]


async def _upsert(
    session: AsyncSession, user: User, rows: dict[str, Setting], key: str, value: Any
) -> Setting:
    row = rows.get(key)
    if row is None:
        row = Setting(user_id=user.id, key=key, value=value)
        session.add(row)
        await session.flush()
        rows[key] = row
    else:
        row.value = value
    return row


async def update(session: AsyncSession, user: User, patch: SettingsPatch) -> dict[str, Any]:
    changes = patch.model_dump(exclude_none=True)
    if "base_currency" in changes and not await reference.currency_enabled(session, changes["base_currency"]):
        raise validation_error("base_currency", "Currency is not enabled.")
    old = await get_all(session, user)
    rows = await _rows(session, user)
    last: Setting | None = None
    for key, value in changes.items():
        last = await _upsert(session, user, rows, key, value)
    diff = activity.diff(old, changes)
    if last is not None and diff:
        activity.record(
            session, entity_type="setting", entity_id=last.id, activity_type="updated",
            summary="Settings updated", changes=diff,
        )  # fmt: skip
    await session.commit()
    return await get_all(session, user)


async def get_business_profile(session: AsyncSession, user: User) -> BusinessProfile:
    rows = await _rows(session, user)
    row = rows.get(BUSINESS_PROFILE_KEY)
    return BusinessProfile.model_validate(row.value) if row else BusinessProfile()


async def put_business_profile(
    session: AsyncSession, user: User, profile: BusinessProfile
) -> BusinessProfile:
    old = await get_business_profile(session, user)
    rows = await _rows(session, user)
    row = await _upsert(session, user, rows, BUSINESS_PROFILE_KEY, profile.model_dump())
    diff = activity.diff(old.model_dump(), profile.model_dump())
    if diff:
        activity.record(
            session, entity_type="setting", entity_id=row.id, activity_type="updated",
            summary="Business profile updated", changes=diff,
        )  # fmt: skip
    await session.commit()
    return profile


async def allocate_invoice_number(session: AsyncSession, user: User, year: int) -> str:
    """Next PREFIX-YYYY-NNNN. The counter row is locked until the issuing transaction ends, so
    concurrent issues cannot share a number and a rollback leaves no gap (BR-15)."""
    row = (
        await session.execute(
            select(Setting)
            .where(Setting.user_id == user.id, Setting.key == BUSINESS_PROFILE_KEY)
            .with_for_update()
        )
    ).scalar_one_or_none()
    profile = BusinessProfile.model_validate(row.value) if row else BusinessProfile()
    number = f"{profile.invoice_prefix}-{year}-{profile.invoice_next_seq:04d}"
    profile.invoice_next_seq += 1
    if row is None:
        session.add(Setting(user_id=user.id, key=BUSINESS_PROFILE_KEY, value=profile.model_dump()))
    else:
        row.value = profile.model_dump()
    return number
