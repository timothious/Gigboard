"""Link a platform event to an existing proposal (FR-133): by external id, by job URL, then by similar
title. Candidates are always shown; nothing is linked automatically below the threshold."""

import uuid
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.proposals.models import Proposal

THRESHOLD = 0.9
MIN_SCORE = 0.6
MAX_CANDIDATES = 3
SCAN_LIMIT = 300


def _score(proposal: Proposal, extracted: dict[str, Any]) -> tuple[float, str] | None:
    external_id, url, title = extracted.get("external_id"), extracted.get("url"), extracted.get("job_title")
    if external_id and external_id == proposal.external_id:
        return 1.0, "external_id match"
    if url and url in (proposal.external_url, proposal.job_url):
        return 1.0, "job_url match"
    if title:
        ratio = round(SequenceMatcher(None, title.lower(), proposal.job_title.lower()).ratio(), 2)
        if ratio >= MIN_SCORE:
            return ratio, "title similarity"
    return None


async def candidates(
    session: AsyncSession, platform_id: uuid.UUID, extracted: dict[str, Any]
) -> list[dict[str, Any]]:
    stmt = (
        select(Proposal)
        .where(Proposal.platform_id == platform_id, Proposal.archived_at.is_(None))
        .order_by(Proposal.created_at.desc())
        .limit(SCAN_LIMIT)
    )
    scored: list[dict[str, Any]] = []
    for proposal in (await session.execute(stmt)).scalars():
        found = _score(proposal, extracted)
        if found:
            scored.append(
                {"id": str(proposal.id), "title": proposal.job_title, "score": found[0], "reason": found[1]}
            )
    return sorted(scored, key=lambda c: float(c["score"]), reverse=True)[:MAX_CANDIDATES]
