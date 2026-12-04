"""CSV import with column mapping, a dry-run preview and an idempotent commit (FR-129, AC-INT-14).
Rows go through the normal services, so every rule that applies to manual entry applies here too."""

import csv
import io
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base
from app.core.errors import AppError, validation_error
from app.core.http import Money
from app.modules.clients import service as clients_service
from app.modules.clients.models import Client
from app.modules.clients.schemas import ClientCreate
from app.modules.finance import expenses as expenses_service
from app.modules.finance import payments as payments_service
from app.modules.finance.models import Expense, Payment
from app.modules.finance.schemas import ExpenseCreate, PaymentCreate
from app.modules.leads import service as leads_service
from app.modules.leads.models import Lead
from app.modules.leads.schemas import LeadCreate
from app.modules.projects.models import Project
from app.modules.proposals import service as proposals_service
from app.modules.proposals.models import Proposal
from app.modules.proposals.schemas import ProposalCreate
from app.modules.reference.models import ExpenseCategory, Platform

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000
PREVIEW_ROWS = 25

# entity -> (required fields, optional fields); the mapping sends each field's CSV column name.
FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "clients": (("name",), ("company", "country", "website")),
    "leads": (
        ("title", "platform"),
        ("company", "contact_name", "contact_email", "description", "external_id", "external_url"),
    ),
    "proposals": (
        ("job_title", "platform", "cover_letter"),
        ("client", "amount", "currency", "status", "submitted_at", "external_id", "external_url"),
    ),
    "payments": (
        ("amount", "currency", "received_date"),
        (
            "client",
            "project",
            "platform",
            "platform_fee",
            "method",
            "reference",
            "external_id",
            "fx_rate_to_base",
        ),
    ),
    "expenses": (
        ("category", "amount", "currency", "expense_date"),
        ("vendor", "description", "project", "fx_rate_to_base"),
    ),
}


@dataclass
class Lookups:
    platforms: dict[str, Any]
    clients: dict[str, Any]
    projects: dict[str, Any]
    categories: dict[str, Any]
    base_currency: str
    ttl_days: int


@dataclass
class Row:
    number: int
    status: str  # new, duplicate or error
    errors: list[dict[str, str]]
    model: BaseModel | None = None


def read(content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    if len(content) > MAX_BYTES:
        raise AppError(413, "payload_too_large", "The file is larger than 5 MB.")
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig", "replace")))
    rows = []
    for raw in reader:
        rows.append({(k or "").strip(): (v or "").strip() for k, v in raw.items() if k})
        if len(rows) > MAX_ROWS:
            raise AppError(413, "payload_too_large", f"At most {MAX_ROWS} rows can be imported at once.")
    if not reader.fieldnames:
        raise validation_error("file", "The file has no header row.")
    return [h.strip() for h in reader.fieldnames], rows


def check_mapping(entity: str, mapping: dict[str, str], headers: list[str]) -> None:
    required, optional = FIELDS[entity]
    for field in required:
        if not mapping.get(field):
            raise validation_error("mapping", f"Map a column to '{field}'.")
    for field, column in mapping.items():
        if field not in required + optional:
            raise validation_error("mapping", f"'{field}' is not a field of {entity}.")
        if column and column not in headers:
            raise validation_error("mapping", f"The file has no column '{column}'.")


async def lookups(session: AsyncSession, base_currency: str, ttl_days: int) -> Lookups:
    async def names(model: type[Base], *columns: str) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for row in (await session.execute(select(model))).scalars():
            for column in columns:
                found[str(getattr(row, column)).lower()] = row.id  # type: ignore[attr-defined]
        return found

    return Lookups(
        await names(Platform, "code", "name"),
        await names(Client, "name"),
        await names(Project, "name"),
        await names(ExpenseCategory, "name"),
        base_currency,
        ttl_days,
    )


def _pick(table: dict[str, Any], value: str | None, field: str) -> Any:
    if not value:
        return None
    if value.lower() not in table:
        raise ValueError(f"{field}: '{value}' does not exist")
    return table[value.lower()]


def _when(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _build(entity: str, v: dict[str, str], ctx: Lookups) -> BaseModel:
    """Turns mapped CSV values into the same request model the API uses."""
    if entity == "clients":
        return ClientCreate(
            name=v["name"], company=v.get("company"), country=v.get("country"), website=v.get("website")
        )
    if entity == "leads":
        return LeadCreate(
            title=v["title"],
            platform_id=_pick(ctx.platforms, v["platform"], "platform"),
            company=v.get("company"),
            contact_name=v.get("contact_name"),
            contact_email=v.get("contact_email"),
            description=v.get("description"),
            external_id=v.get("external_id"),
            external_url=v.get("external_url"),
        )
    if entity == "proposals":
        status = v.get("status", "draft")
        return ProposalCreate(
            job_title=v["job_title"],
            platform_id=_pick(ctx.platforms, v["platform"], "platform"),
            client_id=_pick(ctx.clients, v.get("client"), "client"),
            cover_letter=v["cover_letter"],
            proposed_amount=Money(amount=Decimal(v["amount"]), currency=v["currency"])
            if v.get("amount") and v.get("currency")
            else None,
            status=status,
            submitted_at=_when(v["submitted_at"]) if v.get("submitted_at") else None,
            external_id=v.get("external_id"),
            external_url=v.get("external_url"),
        )
    if entity == "payments":
        return PaymentCreate(
            amount=Money(amount=Decimal(v["amount"]), currency=v["currency"]),
            received_date=date.fromisoformat(v["received_date"]),
            client_id=_pick(ctx.clients, v.get("client"), "client"),
            project_id=_pick(ctx.projects, v.get("project"), "project"),
            platform_id=_pick(ctx.platforms, v.get("platform"), "platform"),
            platform_fee=Decimal(v["platform_fee"]) if v.get("platform_fee") else Decimal(0),
            method=v.get("method"),
            reference=v.get("reference"),
            external_id=v.get("external_id"),
            fx_rate_to_base=Decimal(v["fx_rate_to_base"]) if v.get("fx_rate_to_base") else None,
        )
    return ExpenseCreate(
        category_id=_pick(ctx.categories, v["category"], "category"),
        amount=Money(amount=Decimal(v["amount"]), currency=v["currency"]),
        expense_date=date.fromisoformat(v["expense_date"]),
        vendor=v.get("vendor"),
        description=v.get("description"),
        project_id=_pick(ctx.projects, v.get("project"), "project"),
        fx_rate_to_base=Decimal(v["fx_rate_to_base"]) if v.get("fx_rate_to_base") else None,
    )


def _identity(model: BaseModel) -> tuple[type[Base], dict[str, Any]] | None:
    """What makes a row 'the same' as one already stored, so a second import changes nothing."""
    if isinstance(model, ClientCreate):
        return Client, {"name": model.name.lower()}  # names match case-insensitively
    if isinstance(model, LeadCreate | ProposalCreate):
        table = Lead if isinstance(model, LeadCreate) else Proposal
        return (
            (table, {"platform_id": model.platform_id, "external_id": model.external_id})
            if model.external_id
            else None
        )
    if isinstance(model, PaymentCreate):
        if model.external_id and model.platform_id:
            return Payment, {"platform_id": model.platform_id, "external_id": model.external_id}
        return Payment, {
            "received_date": model.received_date,
            "amount": model.amount.amount,
            "currency": model.amount.currency,
            "reference": model.reference,
        }
    assert isinstance(model, ExpenseCreate)
    return Expense, {
        "expense_date": model.expense_date,
        "category_id": model.category_id,
        "amount": model.amount.amount,
        "currency": model.amount.currency,
        "vendor": model.vendor,
    }


async def _exists(session: AsyncSession, identity: tuple[type[Base], dict[str, Any]]) -> bool:
    table, fields = identity
    stmt = select(table.id).limit(1)  # type: ignore[attr-defined]
    for column, value in fields.items():
        attr = getattr(table, column)
        stmt = stmt.where(func.lower(attr) == value.lower() if column == "name" else attr == value)
    return (await session.execute(stmt)).first() is not None


def _errors(exc: Exception) -> list[dict[str, str]]:
    if isinstance(exc, ValidationError):
        return [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    if isinstance(exc, KeyError):
        return [{"field": str(exc.args[0]), "message": "is required"}]
    return [{"field": "", "message": str(exc)}]


async def analyse(
    session: AsyncSession, entity: str, rows: list[dict[str, str]], mapping: dict[str, str], ctx: Lookups
) -> list[Row]:
    """Validates every row and marks rows that already exist (in the database or earlier in the file)."""
    results, seen = [], set()
    for number, raw in enumerate(rows, start=2):  # row 1 is the header
        values = {f: raw[c] for f, c in mapping.items() if c and raw.get(c)}
        try:
            model = _build(entity, values, ctx)
        except (ValidationError, ValueError, ArithmeticError, KeyError) as exc:
            results.append(Row(number, "error", _errors(exc)))
            continue
        identity = _identity(model)
        marker = (
            (identity[0].__name__, tuple(sorted((k, str(v)) for k, v in identity[1].items())))
            if identity
            else None
        )
        duplicate = marker is not None and (marker in seen or await _exists(session, identity))  # type: ignore[arg-type]
        if marker is not None:
            seen.add(marker)
        results.append(Row(number, "duplicate" if duplicate else "new", [], model))
    return results


def sample(rows: list[Row]) -> list[Row]:
    """The rows worth showing: every problem (up to a limit) and the first few good rows."""
    problems = [r for r in rows if r.status == "error"][: 2 * PREVIEW_ROWS]
    return sorted(problems + [r for r in rows if r.status != "error"][:PREVIEW_ROWS], key=lambda r: r.number)


async def create(session: AsyncSession, model: BaseModel, ctx: Lookups) -> None:
    if isinstance(model, ClientCreate):
        await clients_service.create(session, model)
    elif isinstance(model, LeadCreate):
        await leads_service.create(session, model)
    elif isinstance(model, ProposalCreate):
        await proposals_service.create(session, model, base_currency=ctx.base_currency, ttl_days=ctx.ttl_days)
    elif isinstance(model, PaymentCreate):
        await payments_service.create(session, model, base_currency=ctx.base_currency)
    else:
        assert isinstance(model, ExpenseCreate)
        await expenses_service.create(session, model, base_currency=ctx.base_currency)


async def commit(session: AsyncSession, rows: list[Row], ctx: Lookups) -> dict[str, Any]:
    created, failed = 0, []
    for row in rows:
        if row.status != "new" or row.model is None:
            continue
        try:
            await create(session, row.model, ctx)
            created += 1
        except AppError as exc:
            await session.rollback()
            failed.append({"row": row.number, "errors": [{"field": "", "message": exc.message}]})
    return {
        "created": created,
        "skipped": sum(r.status == "duplicate" for r in rows),
        "invalid": sum(r.status == "error" for r in rows),
        "failed": failed,
    }
