"""Rate recalculation (BR-07), milestone-linked invoice lines (FR-064), the tax summary (FR-099b) and
analytics shown in another currency."""

from datetime import UTC, datetime

import httpx

from tests.conftest import BASE, make_client, make_project

TODAY = datetime.now(UTC).date().isoformat()


async def rate(api: httpx.AsyncClient, source: str, target: str, value: str, day: str = "2026-01-01") -> None:
    body = {"from_currency": source, "to_currency": target, "rate": value, "rate_date": day}
    assert (await api.post(f"{BASE}/exchange-rates", json=body)).status_code == 201


async def eur_payment(api: httpx.AsyncClient, client_id: str, **extra: object) -> dict:
    body = {
        "client_id": client_id, "amount": {"amount": "1000.00", "currency": "EUR"}, "platform_fee": "100.00",
        "received_date": "2026-12-01", "fx_rate_to_base": "1.10", **extra,
    }  # fmt: skip
    r = await api.post(f"{BASE}/payments", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_recalculating_a_payment_rate_is_explicit_and_logged(api: httpx.AsyncClient) -> None:
    client = await make_client(api)
    p = await eur_payment(api, client)
    assert p["base_amount"] == "990.00"  # (1000 - 100) x 1.10
    window = {"from": "2026-01-01", "to": "2026-12-31"}
    assert (await api.get(f"{BASE}/revenue/summary", params=window)).json()["total"] == "990.00"

    assert (
        await api.post(f"{BASE}/payments/{p['id']}/recalculate", json={"fx_rate_to_base": "1.20"})
    ).status_code == 422
    r = await api.post(
        f"{BASE}/payments/{p['id']}/recalculate",
        json={"fx_rate_to_base": "1.20", "reason": "Bank statement rate"},
    )
    assert r.status_code == 200 and (r.json()["fx_rate_to_base"], r.json()["base_amount"]) == (
        "1.20000000",
        "1080.00",
    )
    assert (await api.get(f"{BASE}/revenue/summary", params=window)).json()["total"] == "1080.00"
    log = (await api.get(f"{BASE}/activities", params={"entity_id": p["id"]})).json()["items"]
    entry = next(a for a in log if a["activity_type"] == "rate_recalculated")
    assert (
        entry["changes"]["base_amount"] == {"old": "990.00", "new": "1080.00"}
        and "Bank statement rate" in entry["summary"]
    )

    usd = (
        await api.post(
            f"{BASE}/payments",
            json={
                "client_id": client,
                "amount": {"amount": "50.00", "currency": "USD"},
                "received_date": "2026-12-02",
            },
        )
    ).json()
    assert (
        await api.post(
            f"{BASE}/payments/{usd['id']}/recalculate", json={"fx_rate_to_base": "2", "reason": "x"}
        )
    ).status_code == 422
    await api.post(f"{BASE}/payments/{p['id']}/reverse", json={"reason": "refund"})
    again = await api.post(
        f"{BASE}/payments/{p['id']}/recalculate", json={"fx_rate_to_base": "1.30", "reason": "x"}
    )
    assert again.status_code == 409


async def test_recalculating_an_expense_rate(api: httpx.AsyncClient) -> None:
    cat = (await api.get(f"{BASE}/expense-categories")).json()[0]["id"]
    e = (
        await api.post(
            f"{BASE}/expenses",
            json={
                "category_id": cat,
                "amount": {"amount": "200.00", "currency": "EUR"},
                "expense_date": "2026-12-01",
                "fx_rate_to_base": "1.10",
            },
        )
    ).json()
    assert e["base_amount"] == "220.00"
    r = await api.post(
        f"{BASE}/expenses/{e['id']}/recalculate", json={"fx_rate_to_base": "1.05", "reason": "Card statement"}
    )
    assert r.status_code == 200 and r.json()["base_amount"] == "210.00" and r.json()["version"] == 2
    log = (await api.get(f"{BASE}/expenses/{e['id']}/activities")).json()["items"]
    assert any(a["activity_type"] == "rate_recalculated" for a in log)
    await api.post(f"{BASE}/expenses/{e['id']}/void", json={"reason": "dup"})
    assert (
        await api.post(f"{BASE}/expenses/{e['id']}/recalculate", json={"fx_rate_to_base": "1", "reason": "x"})
    ).status_code == 409


async def test_invoice_lines_can_bill_milestones(api: httpx.AsyncClient) -> None:
    client = await make_client(api)
    project = await make_project(api, client)
    other = await make_project(api, client, name="Other")
    milestone = (
        await api.post(
            f"{BASE}/projects/{project['id']}/milestones",
            json={"title": "Design approval", "amount": "500.00"},
        )
    ).json()
    foreign = (
        await api.post(f"{BASE}/projects/{other['id']}/milestones", json={"title": "Elsewhere"})
    ).json()
    line = {
        "description": "Milestone: Design approval",
        "quantity": "1",
        "unit_price": "500.00",
        "milestone_id": milestone["id"],
    }

    no_project = await api.post(f"{BASE}/invoices", json={"client_id": client, "items": [line]})
    assert no_project.status_code == 422
    wrong = await api.post(
        f"{BASE}/invoices",
        json={
            "client_id": client,
            "project_id": project["id"],
            "items": [{**line, "milestone_id": foreign["id"]}],
        },
    )
    assert wrong.status_code == 422
    r = await api.post(
        f"{BASE}/invoices", json={"client_id": client, "project_id": project["id"], "items": [line]}
    )
    assert r.status_code == 201, r.text
    inv = r.json()
    assert (
        inv["items"][0]["milestone_id"] == milestone["id"]
        and inv["items"][0]["milestone_title"] == "Design approval"
    )

    other_project = await api.patch(f"{BASE}/invoices/{inv['id']}", json={"project_id": other["id"]})
    assert other_project.status_code == 422  # the billed milestone would no longer belong to it
    assert (await api.post(f"{BASE}/invoices/{inv['id']}/issue", json={})).status_code == 200
    blocked = await api.delete(f"{BASE}/milestones/{milestone['id']}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "milestone_invoiced"
    assert (await api.delete(f"{BASE}/milestones/{foreign['id']}")).status_code == 204  # unbilled ones can go


async def test_tax_summary_report(api: httpx.AsyncClient) -> None:
    client = await make_client(api)
    inv = (
        await api.post(
            f"{BASE}/invoices",
            json={
                "client_id": client,
                "tax_percent": "10",
                "items": [{"description": "Work", "quantity": "1", "unit_price": "1000.00"}],
            },
        )
    ).json()
    issued = (await api.post(f"{BASE}/invoices/{inv['id']}/issue", json={"issue_date": "2026-11-10"})).json()
    assert issued["tax_amount"] == "100.00"
    await api.post(
        f"{BASE}/payments",
        json={
            "invoice_id": inv["id"],
            "amount": {"amount": "600.00", "currency": "USD"},
            "received_date": "2026-12-05",
        },
    )
    cats = (await api.get(f"{BASE}/expense-categories")).json()
    deductible = next(c for c in cats if c["name"] == "Software")["id"]
    other = next(c for c in cats if c["name"] == "Taxes")["id"]
    await api.patch(f"{BASE}/expense-categories/{deductible}", json={"is_tax_deductible": True})
    for category, amount in ((deductible, "40.00"), (other, "10.00")):
        await api.post(
            f"{BASE}/expenses",
            json={
                "category_id": category,
                "amount": {"amount": amount, "currency": "USD"},
                "expense_date": "2026-12-06",
            },
        )
    report = (await api.get(f"{BASE}/reports/tax", params={"from": "2026-01-01", "to": "2026-12-31"})).json()
    assert report["columns"][:3] == ["Month", "Invoiced (USD)", "Tax charged"]
    assert report["rows"] == [
        ["2026-11", "1100.00", "100.00", "0.00", "0.00", "0.00"],
        ["2026-12", "0.00", "0.00", "600.00", "50.00", "40.00"],
        ["Total", "1100.00", "100.00", "600.00", "50.00", "40.00"],
    ]
    pdf = await api.get(
        f"{BASE}/reports/tax", params={"from": "2026-01-01", "to": "2026-12-31", "format": "pdf"}
    )
    assert pdf.content.startswith(b"%PDF-")
    assert "tax" in {r["key"] for r in (await api.get(f"{BASE}/reports")).json()}


async def test_analytics_in_another_currency(api: httpx.AsyncClient) -> None:
    client = await make_client(api)
    project = await make_project(api, client)
    await api.post(
        f"{BASE}/payments",
        json={
            "project_id": project["id"],
            "amount": {"amount": "1000.00", "currency": "USD"},
            "received_date": "2026-12-01",
        },
    )
    window = {"from": "2026-01-01", "to": "2026-12-31"}
    nothing = await api.get(f"{BASE}/revenue/summary", params={**window, "currency": "EUR"})
    assert nothing.status_code == 422  # no rate stored yet
    assert (await api.get(f"{BASE}/revenue/summary", params={**window, "currency": "usd"})).status_code == 422

    await rate(api, "EUR", "USD", "1.25")  # 1 EUR = 1.25 USD, so 1000 USD = 800 EUR
    eur = (await api.get(f"{BASE}/revenue/summary", params={**window, "currency": "EUR"})).json()
    assert (eur["currency"], eur["total"], eur["rows"][0]["amount"]) == ("EUR", "800.00", "800.00")
    base = (await api.get(f"{BASE}/revenue/summary", params=window)).json()
    assert (base["currency"], base["total"]) == ("USD", "1000.00")

    await rate(api, "USD", "PKR", "280")  # a direct rate in the other direction
    pkr = (
        await api.get(f"{BASE}/analytics/revenue", params={"currency": "PKR", "from": "2026-01-01"})
    ).json()
    assert (pkr["currency"], pkr["total"]) == ("PKR", "280000.00")
    by_platform = (
        await api.get(f"{BASE}/analytics/revenue-by-client", params={"currency": "EUR", "from": "2026-01-01"})
    ).json()
    assert (by_platform["currency"], by_platform["total"], by_platform["items"][0]["amount"]) == (
        "EUR",
        "800.00",
        "800.00",
    )
    assert by_platform["items"][0]["share"] == 1.0  # ratios are not scaled
    rph = (await api.get(f"{BASE}/analytics/revenue-per-hour", params={"currency": "EUR"})).json()
    assert (rph["currency"], rph["revenue"]) == ("EUR", "800.00")
    dash = (await api.get(f"{BASE}/dashboard/summary", params={"currency": "EUR", "period": "year"})).json()
    assert dash["currency"] == "EUR" and dash["kpis"]["pending_review"] == 0
    assert {r["amount"] for r in dash["revenue_by_platform"]} <= {"0.00", "800.00"}
    values = (await api.get(f"{BASE}/analytics/project-values", params={"currency": "EUR"})).json()
    assert values["currency"] == "EUR"
    cats = (await api.get(f"{BASE}/analytics/categories", params={"currency": "EUR"})).json()
    assert cats["currency"] == "EUR"

    await api.patch(f"{BASE}/currencies/GBP", json={"is_enabled": False})
    assert (await api.get(f"{BASE}/analytics/revenue", params={"currency": "GBP"})).status_code == 422
