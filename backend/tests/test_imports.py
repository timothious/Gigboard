"""CSV import: mapping, dry-run and idempotent commit (AC-INT-14)."""

import json

import httpx

from tests.conftest import BASE, make_client, make_project

LEADS = (
    "Title,Site,Company,Ref,Link\n"
    "Build a Stripe integration,upwork,Acme,J-1,https://upwork.example/j1\n"
    "Logo design,Fiverr,Studio,J-2,\n"
    "Broken row,nowhere,,J-3,\n"
    ",upwork,,J-4,\n"
)
LEAD_MAPPING = {
    "title": "Title",
    "platform": "Site",
    "company": "Company",
    "external_id": "Ref",
    "external_url": "Link",
}


async def post(api: httpx.AsyncClient, step: str, entity: str, csv: str, mapping: dict) -> httpx.Response:
    return await api.post(
        f"{BASE}/imports/csv/{step}",
        data={"entity": entity, "mapping": json.dumps(mapping)},
        files={"file": ("data.csv", csv.encode())},
    )


async def test_dry_run_reports_row_errors_and_writes_nothing(api: httpx.AsyncClient) -> None:
    r = await post(api, "preview", "leads", LEADS, LEAD_MAPPING)
    assert r.status_code == 200, r.text
    report = r.json()
    assert (report["dry_run"], report["total"], report["new"], report["invalid"], report["created"]) == (
        True,
        4,
        2,
        2,
        0,
    )
    errors = {row["row"]: row["errors"] for row in report["rows"] if row["status"] == "error"}
    assert "nowhere" in errors[4][0]["message"] and errors[5][0]["field"] == "title"
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 0


async def test_commit_twice_is_idempotent_by_external_id(api: httpx.AsyncClient) -> None:
    first = (await post(api, "commit", "leads", LEADS, LEAD_MAPPING)).json()
    assert (first["created"], first["duplicates"], first["invalid"]) == (2, 0, 2)
    leads = (await api.get(f"{BASE}/leads")).json()
    assert leads["total"] == 2 and {lead["external_id"] for lead in leads["items"]} == {"J-1", "J-2"}
    second = (await post(api, "commit", "leads", LEADS, LEAD_MAPPING)).json()
    assert (second["created"], second["duplicates"]) == (0, 2)
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 2


async def test_duplicates_inside_one_file_are_collapsed(api: httpx.AsyncClient) -> None:
    csv = "Title,Site,Ref\nA,upwork,X\nB,upwork,X\n"
    report = (
        await post(api, "commit", "leads", csv, {"title": "Title", "platform": "Site", "external_id": "Ref"})
    ).json()
    assert (report["created"], report["duplicates"]) == (1, 1)


async def test_mapping_is_validated(api: httpx.AsyncClient) -> None:
    assert (
        await post(api, "preview", "leads", LEADS, {"title": "Title"})
    ).status_code == 422  # platform unmapped
    assert (await post(api, "preview", "leads", LEADS, {**LEAD_MAPPING, "title": "Nope"})).status_code == 422
    assert (await post(api, "preview", "leads", LEADS, {**LEAD_MAPPING, "bogus": "Title"})).status_code == 422
    assert (await post(api, "preview", "invoices", LEADS, LEAD_MAPPING)).status_code == 422
    assert (await post(api, "preview", "leads", "", LEAD_MAPPING)).status_code == 422
    fields = (await api.get(f"{BASE}/imports/csv/fields")).json()
    assert set(fields) == {"clients", "leads", "proposals", "payments", "expenses"}


async def test_clients_proposals_payments_and_expenses(api: httpx.AsyncClient) -> None:
    clients = "Name,Org\nAcme,Acme Corp\nacme,Duplicate by name\nBeta,\n"
    r = (await post(api, "commit", "clients", clients, {"name": "Name", "company": "Org"})).json()
    assert (r["created"], r["duplicates"]) == (2, 1)

    proposals = (
        "Job,Site,Letter,Who,Amount,Cur,State,When,Ref\n"
        "React app,upwork,Hello,Acme,1500,USD,submitted,2026-11-01,P-1\n"
    )
    mapping = {
        "job_title": "Job",
        "platform": "Site",
        "cover_letter": "Letter",
        "client": "Who",
        "amount": "Amount",
        "currency": "Cur",
        "status": "State",
        "submitted_at": "When",
        "external_id": "Ref",
    }
    r = (await post(api, "commit", "proposals", proposals, mapping)).json()
    assert r["created"] == 1
    listed = (await api.get(f"{BASE}/proposals")).json()["items"][0]
    assert listed["status"] == "submitted" and listed["proposed_amount"] == {
        "amount": "1500.00",
        "currency": "USD",
    }
    assert (await post(api, "commit", "proposals", proposals, mapping)).json()["duplicates"] == 1

    await make_project(api, await make_client(api, "Gamma"), name="Gamma build")
    payments = (
        "Date,Amt,Cur,Client,Fee,Ref\n2026-11-05,900,USD,Acme,90,TX-1\n2026-11-06,100,USD,Nobody,0,TX-2\n"
    )
    pay_map = {
        "received_date": "Date",
        "amount": "Amt",
        "currency": "Cur",
        "client": "Client",
        "platform_fee": "Fee",
        "external_id": "Ref",
    }
    r = (await post(api, "commit", "payments", payments, pay_map)).json()
    assert (r["created"], r["invalid"]) == (1, 1)
    assert (await post(api, "commit", "payments", payments, pay_map)).json()["duplicates"] == 1
    summary = (
        await api.get(f"{BASE}/revenue/summary", params={"from": "2026-01-01", "to": "2026-12-31"})
    ).json()
    assert summary["total"] == "810.00" and summary["fees"] == "90.00"

    expenses = "Day,Cat,Amt,Cur,Vendor,Proj\n2026-11-07,Software,25,USD,JetBrains,Gamma build\n"
    exp_map = {
        "expense_date": "Day",
        "category": "Cat",
        "amount": "Amt",
        "currency": "Cur",
        "vendor": "Vendor",
        "project": "Proj",
    }
    assert (await post(api, "commit", "expenses", expenses, exp_map)).json()["created"] == 1
    assert (await post(api, "commit", "expenses", expenses, exp_map)).json()["duplicates"] == 1
    assert (await api.get(f"{BASE}/expenses")).json()["total"] == 1
