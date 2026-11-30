from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.clients import service as clients
from app.modules.leads import service as leads
from app.modules.proposals import service as proposals

SEARCHERS = {
    "lead": leads.search,
    "client": clients.search,
    "proposal": proposals.search,
}


async def search(session: AsyncSession, q: str, types: list[str] | None, limit: int) -> list[dict[str, Any]]:
    selected = [t for t in SEARCHERS if not types or t in types]
    # One AsyncSession cannot run queries concurrently, so run them in sequence.
    results: list[dict[str, Any]] = []
    for name in selected:
        results.extend(await SEARCHERS[name](session, q, limit))
    return results
