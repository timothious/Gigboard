from datetime import UTC, date, datetime

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import engine
from tests.conftest import BASE, make_client, make_project, platform

TODAY = datetime.now(UTC).date()
ITEMS = [
    {"description": "Design", "quantity": "10", "unit_price": "100.00"},
    {"description": "Build", "quantity": "8", "unit_price": "100.00"},
]


async def draft(api: httpx.AsyncClient, client_id: str | None = None, **extra: object) -> dict:
    body = {"client_id": client_id or await make_client(api), "items": ITEMS, **extra}
    r = await api.post(f"{BASE}/invoices", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def issued(api: httpx.AsyncClient, client_id: str | None = None, **extra: object) -> dict:
    d = await draft(api, client_id, **extra)
    r = await api.post(f"{BASE}/invoices/{d['id']}/issue", json={})
    assert r.status_code == 200, r.text
    return r.json()


async def pay(api: httpx.AsyncClient, invoice: dict, amount: str, **extra: object) -> httpx.Response:
    body = {
        "invoice_id": invoice["id"], "amount": {"amount": amount, "currency": invoice["currency"]},
        "received_date": TODAY.isoformat(), **extra,
    }  # fmt: skip
    return await api.post(f"{BASE}/payments", json=body)


async def test_draft_totals_and_validation(api: httpx.AsyncClient) -> None:
    d = await draft(api, discount_amount="100.00", tax_percent="7.50")
    assert (d["subtotal"], d["tax_amount"], d["total"]) == ("1800.00", "127.50", "1827.50")
    assert d["status"] == "draft" and d["number"] is None and d["currency"] == "USD"
    assert [i["amount"] for i in d["items"]] == ["1000.00", "800.00"]

    cid = d["client_id"]
    bad = await api.post(
        f"{BASE}/invoices", json={"client_id": cid, "items": ITEMS, "discount_amount": "5000.00"}
    )
    assert bad.status_code == 422
    other = await make_project(api, await make_client(api, "Other"))
    wrong = await api.post(f"{BASE}/invoices", json={"client_id": cid, "project_id": other["id"]})
    assert wrong.status_code == 422  # the project must belong to the client

    edit = await api.patch(f"{BASE}/invoices/{d['id']}", json={"items": ITEMS[:1], "tax_percent": "0"})
    assert edit.status_code == 200 and edit.json()["total"] == "900.00"  # discount stays at 100.00
    assert (await api.delete(f"{BASE}/invoices/{d['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/invoices/{d['id']}")).status_code == 404


async def test_currency_defaults_follow_the_project(api: httpx.AsyncClient) -> None:
    cid = await make_client(api)
    project = await make_project(api, cid, budget={"amount": "500.00", "currency": "EUR"})
    assert (await draft(api, cid, project_id=project["id"], items=[]))["currency"] == "EUR"  # BR-24


async def test_issue_numbers_locks_and_stores_a_pdf(api: httpx.AsyncClient) -> None:
    await api.put(
        f"{BASE}/settings/business-profile",
        json={
            "name": "Acme Freelance",
            "invoice_prefix": "ACM",
            "invoice_next_seq": 7,
            "default_payment_terms_days": 10,
        },
    )
    first, second = await issued(api), await issued(api)
    year = TODAY.year
    assert (first["number"], second["number"]) == (f"ACM-{year}-0007", f"ACM-{year}-0008")
    assert first["status"] == "sent"
    assert (date.fromisoformat(first["due_date"]) - date.fromisoformat(first["issue_date"])).days == 10

    pdf = await api.get(f"{BASE}/invoices/{first['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["content-disposition"].startswith("attachment")
    files = (await api.get(f"{BASE}/invoices/{first['id']}/attachments")).json()
    assert [f["original_name"] for f in files] == [f"ACM-{year}-0007.pdf"]
    assert (await api.get(f"{BASE}/settings/business-profile")).json()["invoice_next_seq"] == 9

    locked = await api.patch(f"{BASE}/invoices/{first['id']}", json={"discount_amount": "1.00"})
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "invoice_locked"
    notes = await api.patch(f"{BASE}/invoices/{first['id']}", json={"notes": "Thanks!"})
    assert notes.status_code == 200 and notes.json()["notes"] == "Thanks!"  # FR-096
    assert (await api.delete(f"{BASE}/invoices/{first['id']}")).status_code == 409
    assert (await api.post(f"{BASE}/invoices/{first['id']}/issue", json={})).status_code == 409


async def test_a_failed_issue_does_not_burn_a_number(api: httpx.AsyncClient) -> None:
    empty = await draft(api, items=[])
    assert (await api.post(f"{BASE}/invoices/{empty['id']}/issue", json={})).status_code == 422
    eur = await draft(api, currency="EUR")
    no_rate = await api.post(f"{BASE}/invoices/{eur['id']}/issue", json={})
    assert no_rate.status_code == 422 and no_rate.json()["error"]["details"][0]["field"] == "fx_rate_to_base"
    assert (await issued(api))["number"] == f"INV-{TODAY.year}-0001"  # gap-free (BR-15)


async def test_number_collision_is_a_conflict_not_a_reuse(api: httpx.AsyncClient) -> None:
    first = await issued(api)
    await api.put(f"{BASE}/settings/business-profile", json={"invoice_next_seq": 1})
    again = await draft(api)
    clash = await api.post(f"{BASE}/invoices/{again['id']}/issue", json={})
    assert first["number"] and clash.status_code == 409 and clash.json()["error"]["code"] == "duplicate"


async def test_fx_rate_is_snapshotted_at_issue(api: httpx.AsyncClient) -> None:
    await api.post(
        f"{BASE}/exchange-rates",
        json={"from_currency": "EUR", "to_currency": "USD", "rate": "1.10", "rate_date": "2026-01-01"},
    )
    suggested = await issued(api, currency="EUR")  # latest stored rate on or before the issue date
    assert suggested["fx_rate_to_base"] == "1.10000000" and suggested["base_total"] == "1980.00"
    d = await draft(api, currency="EUR")
    typed = await api.post(f"{BASE}/invoices/{d['id']}/issue", json={"fx_rate_to_base": "1.25"})
    assert typed.json()["base_total"] == "2250.00"
    usd = await draft(api)
    bad = await api.post(f"{BASE}/invoices/{usd['id']}/issue", json={"fx_rate_to_base": "2"})
    assert bad.status_code == 422  # the base currency is always 1


async def test_database_blocks_editing_an_issued_invoice(api: httpx.AsyncClient) -> None:
    inv = await issued(api)
    async with engine.connect() as conn:
        with pytest.raises(DBAPIError, match="immutable"):
            await conn.execute(
                text("UPDATE invoices SET total = 1, subtotal = 1 WHERE id = :i"), {"i": inv["id"]}
            )
        await conn.rollback()
        with pytest.raises(DBAPIError, match="immutable"):
            await conn.execute(
                text("UPDATE invoice_items SET description = 'x' WHERE invoice_id = :i"), {"i": inv["id"]}
            )
        await conn.rollback()
        with pytest.raises(DBAPIError, match="cannot be deleted"):
            await conn.execute(text("DELETE FROM invoices WHERE id = :i"), {"i": inv["id"]})


async def test_partial_payments_drive_status_and_balance(api: httpx.AsyncClient) -> None:
    inv = await issued(api)  # total 1800.00
    r = await pay(api, inv, "900.00", platform_fee="90.00", method="Upwork escrow")
    assert r.status_code == 201
    p = r.json()
    assert (p["net_amount"], p["base_amount"], p["status"]) == ("810.00", "810.00", "received")
    after = (await api.get(f"{BASE}/invoices/{inv['id']}")).json()
    assert (after["status"], after["paid"], after["balance"]) == ("partially_paid", "900.00", "900.00")

    await pay(api, inv, "900.00")
    done = (await api.get(f"{BASE}/invoices/{inv['id']}")).json()
    assert (done["status"], done["balance"], done["overpaid"]) == ("paid", "0.00", False)
    await pay(api, inv, "10.00")  # BR-06: an overpayment is a warning, not an error
    over = (await api.get(f"{BASE}/invoices/{inv['id']}")).json()
    assert over["overpaid"] is True and over["balance"] == "0.00" and over["status"] == "paid"


async def test_payment_rules(api: httpx.AsyncClient) -> None:
    d = await draft(api)
    assert (await pay(api, d, "10.00")).status_code == 409  # issue it first
    inv = await issued(api)
    wrong_currency = await api.post(
        f"{BASE}/payments",
        json={
            "invoice_id": inv["id"],
            "amount": {"amount": "5.00", "currency": "EUR"},
            "received_date": "2026-12-01",
        },
    )
    assert wrong_currency.status_code == 422
    assert (await pay(api, inv, "5.00", platform_fee="6.00")).status_code == 422
    assert (await pay(api, inv, "0.00")).status_code == 422
    loose = await api.post(
        f"{BASE}/payments",
        json={"amount": {"amount": "5.00", "currency": "USD"}, "received_date": "2026-12-01"},
    )
    assert loose.status_code == 422  # a client is needed when there is no invoice or project
    other = await make_client(api, "Someone else")
    mismatch = await pay(api, inv, "5.00", client_id=other)
    assert mismatch.status_code == 422


async def test_foreign_currency_payment_uses_the_stored_rate(api: httpx.AsyncClient) -> None:
    cid = await make_client(api)
    body = {
        "client_id": cid, "amount": {"amount": "1000.00", "currency": "EUR"}, "platform_fee": "100.00",
        "received_date": "2026-12-01",
    }  # fmt: skip
    assert (await api.post(f"{BASE}/payments", json=body)).status_code == 422  # no rate stored or typed
    r = await api.post(f"{BASE}/payments", json={**body, "fx_rate_to_base": "1.08"})
    assert r.status_code == 201 and r.json()["base_amount"] == "972.00"  # (1000 - 100) x 1.08
    await api.post(
        f"{BASE}/exchange-rates",
        json={"from_currency": "EUR", "to_currency": "USD", "rate": "1.20", "rate_date": "2026-11-01"},
    )
    suggested = await api.post(f"{BASE}/payments", json=body)
    assert (
        suggested.json()["fx_rate_to_base"] == "1.20000000" and suggested.json()["base_amount"] == "1080.00"
    )


async def test_reversal_and_voiding(api: httpx.AsyncClient) -> None:
    inv = await issued(api)
    p = (await pay(api, inv, "1800.00")).json()
    assert (
        await api.post(f"{BASE}/invoices/{inv['id']}/void", json={"reason": "Wrong client"})
    ).status_code == 409
    rev = await api.post(f"{BASE}/payments/{p['id']}/reverse", json={"reason": "Chargeback"})
    assert rev.status_code == 200 and rev.json()["status"] == "reversed"
    assert (await api.post(f"{BASE}/payments/{p['id']}/reverse", json={"reason": "again"})).status_code == 409
    back = (await api.get(f"{BASE}/invoices/{inv['id']}")).json()
    assert (back["status"], back["paid"]) == ("sent", "0.00")
    assert (
        await api.post(f"{BASE}/invoices/{inv['id']}/void", json={})
    ).status_code == 422  # reason required
    voided = await api.post(f"{BASE}/invoices/{inv['id']}/void", json={"reason": "Wrong client"})
    assert voided.status_code == 200 and voided.json()["status"] == "void"
    assert (await pay(api, inv, "1.00")).status_code == 409  # nothing can be paid against a void invoice
    assert (await api.get(f"{BASE}/invoices/{inv['id']}/pdf")).status_code == 200  # still downloadable


async def test_duplicate_external_payment_is_blocked(api: httpx.AsyncClient, platform_id: str) -> None:
    inv = await issued(api)
    first = await pay(api, inv, "10.00", platform_id=platform_id, external_id="TX-1")
    assert first.status_code == 201
    again = await pay(api, inv, "10.00", platform_id=platform_id, external_id="TX-1")
    assert again.status_code == 409 and again.json()["error"]["code"] == "duplicate"


async def test_expenses(api: httpx.AsyncClient) -> None:
    cats = (await api.get(f"{BASE}/expense-categories")).json()
    software = next(c["id"] for c in cats if c["name"] == "Software")
    project = await make_project(api)
    body = {
        "category_id": software, "project_id": project["id"], "vendor": "JetBrains",
        "amount": {"amount": "50.00", "currency": "USD"}, "expense_date": "2026-12-01", "is_billable": True,
    }  # fmt: skip
    r = await api.post(f"{BASE}/expenses", json=body)
    assert r.status_code == 201
    e = r.json()
    assert e["base_amount"] == "50.00" and e["status"] == "recorded"
    assert (
        await api.post(f"{BASE}/expenses", json={**body, "amount": {"amount": "0", "currency": "USD"}})
    ).status_code == 422
    assert (
        await api.post(f"{BASE}/expenses", json={**body, "category_id": project["id"]})
    ).status_code == 422
    patch = await api.patch(f"{BASE}/expenses/{e['id']}", json={"vendor": "Figma"})
    assert patch.status_code == 200 and patch.json()["vendor"] == "Figma"
    assert (
        await api.patch(f"{BASE}/expenses/{e['id']}", json={"amount": "1.00"})
    ).status_code == 422  # fixed at entry
    receipt = await api.post(
        f"{BASE}/expenses/{e['id']}/attachments", files={"file": ("receipt.pdf", b"%PDF-1.4 receipt")}
    )
    assert receipt.status_code == 201
    listed = await api.get(f"{BASE}/expenses", params={"project_id": project["id"], "q": "figma"})
    assert listed.json()["total"] == 1
    voided = await api.post(f"{BASE}/expenses/{e['id']}/void", json={"reason": "Duplicate"})
    assert voided.status_code == 200 and voided.json()["status"] == "void"
    assert (await api.patch(f"{BASE}/expenses/{e['id']}", json={"vendor": "x"})).status_code == 409


async def test_project_financials_and_client_totals(api: httpx.AsyncClient, platform_id: str) -> None:
    cid = await make_client(api)
    project = await make_project(
        api, cid, platform_id=platform_id, budget={"amount": "5000.00", "currency": "USD"}
    )
    inv = await issued(api, cid, project_id=project["id"])  # 1800.00
    await pay(api, inv, "900.00", platform_fee="90.00")
    cats = (await api.get(f"{BASE}/expense-categories")).json()
    await api.post(
        f"{BASE}/expenses",
        json={
            "category_id": cats[0]["id"], "project_id": project["id"],
            "amount": {"amount": "110.00", "currency": "USD"},
            "expense_date": "2026-12-01",
        },
    )  # fmt: skip
    f = (await api.get(f"{BASE}/projects/{project['id']}/financials")).json()
    assert f["budget"] == {"amount": "5000.00", "currency": "USD"}
    assert (f["invoiced"], f["paid"], f["fees"], f["expenses"]) == ("1800.00", "810.00", "90.00", "110.00")
    assert (f["profit"], f["margin_percent"], f["outstanding"]) == ("700.00", 86.4, "900.00")
    assert f["hours"] == 0 and f["revenue_per_hour"] is None

    stats = (await api.get(f"{BASE}/clients/{cid}")).json()
    assert (stats["total_revenue"], stats["outstanding"], stats["project_count"]) == ("810.00", "900.00", 1)
    rows = (await api.get(f"{BASE}/clients")).json()["items"]
    assert rows[0]["total_revenue"] == "810.00"


async def test_revenue_summary_cash_and_accrual(api: httpx.AsyncClient) -> None:
    upwork = await platform(api, "upwork")
    a, b = await make_client(api, "Alpha"), await make_client(api, "Beta")
    pa = await make_project(api, a, platform_id=upwork)
    inv = await issued(api, a, project_id=pa["id"])
    for amount, day, kwargs in (
        ("1000.00", "2026-10-15", {"platform_fee": "100.00"}),
        ("800.00", "2026-11-03", {}),
    ):
        r = await pay(api, inv, amount, received_date=day, **kwargs)
        assert r.status_code == 201, r.text
    loose = {"client_id": b, "amount": {"amount": "300.00", "currency": "USD"}, "received_date": "2026-11-20"}
    assert (await api.post(f"{BASE}/payments", json=loose)).status_code == 201
    reversed_ = (await api.post(f"{BASE}/payments", json={**loose, "received_date": "2026-11-21"})).json()
    await api.post(f"{BASE}/payments/{reversed_['id']}/reverse", json={"reason": "Refund"})

    def rows(summary: dict) -> dict[str, str]:
        return {r["key"]: r["amount"] for r in summary["rows"]}

    window = {"from": "2026-10-01", "to": "2026-11-30"}
    by_month = (await api.get(f"{BASE}/revenue/summary", params=window)).json()
    assert (by_month["total"], by_month["fees"], by_month["basis"]) == ("2000.00", "100.00", "cash")
    assert rows(by_month) == {"2026-10": "900.00", "2026-11": "1100.00"}  # reversed payments never count
    by_platform = (await api.get(f"{BASE}/revenue/summary", params={**window, "group_by": "platform"})).json()
    assert rows(by_platform) == {"upwork": "1700.00", "": "300.00"}
    assert {r["label"] for r in by_platform["rows"]} == {"Upwork", "No platform"}
    by_client = (await api.get(f"{BASE}/revenue/summary", params={**window, "group_by": "client"})).json()
    assert sorted(r["amount"] for r in by_client["rows"]) == ["1700.00", "300.00"]
    assert {r["label"] for r in by_client["rows"]} == {"Alpha", "Beta"}

    year = {"from": f"{TODAY.year}-01-01", "to": f"{TODAY.year}-12-31", "basis": "accrual"}
    accrual = (await api.get(f"{BASE}/revenue/summary", params=year)).json()
    assert accrual["total"] == "1800.00" and accrual["fees"] == "0"
    assert rows(
        (await api.get(f"{BASE}/revenue/summary", params={**year, "group_by": "platform"})).json()
    ) == {"upwork": "1800.00"}
    assert (
        await api.get(f"{BASE}/revenue/summary", params={"from": "2026-12-01", "to": "2026-11-01"})
    ).status_code == 400


async def test_invoices_show_in_calendar_and_search(api: httpx.AsyncClient) -> None:
    inv = await issued(api)
    cal = await api.get(
        f"{BASE}/calendar", params={"from": inv["issue_date"], "to": inv["due_date"], "types": "invoice"}
    )
    assert [i["id"] for i in cal.json()] == [inv["id"]] and cal.json()[0]["type"] == "invoice"
    found = (await api.get(f"{BASE}/search", params={"q": inv["number"][:8], "types": "invoice"})).json()
    assert [r["id"] for r in found] == [inv["id"]]
    overdue = await api.get(f"{BASE}/invoices", params={"overdue": "true"})
    assert overdue.json()["total"] == 0
    activity = (await api.get(f"{BASE}/invoices/{inv['id']}/activities")).json()
    assert "issued" in {a["activity_type"] for a in activity["items"]}
