import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.modules.integrations import sync as integrations
from app.modules.proposals import service as proposals
from app.modules.system import service as system

log = logging.getLogger("app.jobs")
EXPIRE_PROPOSALS_LOCK = 7_301_001  # pg advisory lock id: stops overlapping runs (D-8)


async def expire_proposals() -> None:
    async with SessionLocal() as session:
        locked = (
            await session.execute(select(func.pg_try_advisory_xact_lock(EXPIRE_PROPOSALS_LOCK)))
        ).scalar_one()
        if not locked:
            return
        expired = await proposals.expire_stale(session)  # commit releases the lock
        if expired:
            log.info("expired %d stale proposals", expired)


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(expire_proposals, "interval", hours=1, id="expire_proposals", coalesce=True)
    scheduler.add_job(
        integrations.poll_due, "interval", minutes=1, id="poll_integrations", coalesce=True, max_instances=1
    )
    scheduler.add_job(
        system.scheduled_backup, "interval", hours=1, id="scheduled_backup", coalesce=True, max_instances=1
    )
    return scheduler
