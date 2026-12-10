"""Dashboard, analytics and reports over one hand-computed dataset (today is frozen at 2026-12-15).

Revenue is net of platform fees, in USD:
  P1 Alpha Web    (Alpha, upwork, Web development, completed)
     2026-10-10 1000 - 100 fee, 2026-11-05 600                  = 1500
  P2 Alpha Design (Alpha, direct, Design, active)
     2026-12-03 500, 2026-12-05 (200 - 20 fee) EUR x 1.10       = 698
  P3 Beta Shop    (Beta, fiverr, Web development, completed)
     2026-12-10 300                                             = 300
Tracked hours: P1 10, P2 5, P3 2. Estimates: P1 8, P2 4, P3 2.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from app.core import clock
from app.modules.analytics import service as analytics
from tests.conftest import BASE, make_client, make_project, make_task, platform, set_status

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


async def _pay(api: httpx.AsyncClient, project: dict, amount: str, day: str, **extra: object) -> None:
    body = {
        "project_id": project["id"], "amount": {"amount": amount, "currency": extra.pop("currency", "USD")},
        "received_date": day, **extra,
    }  # fmt: skip
    r = await api.post(f"{BASE}/payments", json=body)
    assert r.status_code == 201, r.text


async def _hours(api: httpx.AsyncClient, project: dict, start: str, hours: int) -> None:
    body = {"project_id": project["id"], "started_at": start, "duration_seconds": hours * 3600}
    assert (await api.post(f"{BASE}/time-entries", json=body)).status_code == 201


async def _proposal(
    api: httpx.AsyncClient, category: str, day: str, accepted: bool | None, client_id: str
) -> None:
    categories = {c["name"]: c["id"] for c in (await api.get(f"{BASE}/service-categories")).json()}
    r = await api.post(
        f"{BASE}/proposals",
        json={
            "platform_id": await platform(api, "upwork"), "client_id": client_id, "job_title": f"Job {day}",
            "cover_letter": "Hi", "status": "submitted", "submitted_at": f"{day}T10:00:00Z",
            "service_category_id": categories[category],
        },
    )  # fmt: skip
    assert r.status_code == 201, r.text
    if accepted is not None:
        to = "accepted" if accepted else "rejected"
        assert (
            await api.post(f"{BASE}/proposals/{r.json()['id']}/status", json={"to_status": to})
        ).status_code == 200


@pytest.fixture
async def dataset(api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> dict[str, dict]:
    monkeypatch.setattr(clock, "now", lambda: NOW)
    categories = {c["name"]: c["id"] for c in (await api.get(f"{BASE}/service-categories")).json()}
    alpha, beta = await make_client(api, "Alpha"), await make_client(api, "Beta")
    web, design = categories["Web development"], categories["Design"]
    p1 = await make_project(
        api, alpha, name="Alpha Web", platform_id=await platform(api, "upwork"), service_category_id=web
    )
    p2 = await make_project(
        api, alpha, name="Alpha Design", platform_id=await platform(api, "direct"),
        service_category_id=design,
        status="active",
    )  # fmt: skip
    p3 = await make_project(
        api, beta, name="Beta Shop", platform_id=await platform(api, "fiverr"), service_category_id=web
    )
    await _pay(api, p1, "1000.00", "2026-10-10", platform_fee="100.00")
    await _pay(api, p1, "600.00", "2026-11-05")
    await _pay(api, p2, "500.00", "2026-12-03")
    await _pay(api, p2, "200.00", "2026-12-05", currency="EUR", platform_fee="20.00", fx_rate_to_base="1.10")
    await _pay(api, p3, "300.00", "2026-12-10")
    await _hours(api, p1, "2026-10-12T09:00:00Z", 10)
    await _hours(api, p2, "2026-12-02T09:00:00Z", 5)
    await _hours(api, p3, "2026-12-09T09:00:00Z", 2)
    t1 = await make_task(api, project_id=p1["id"], estimated_hours="8", due_date="2026-12-01")
    await make_task(api, project_id=p2["id"], estimated_hours="4", due_date="2026-12-20")
    await make_task(api, project_id=p2["id"], due_date="2026-12-10")
    t4 = await make_task(api, project_id=p3["id"], estimated_hours="2", due_date="2026-12-20")
    for t in (t1, t4):
        assert (await set_status(api, t["id"], "completed")).status_code == 200
    for p in (p1, p3):
        r = await api.post(f"{BASE}/projects/{p['id']}/status", json={"to_status": "completed"})
        assert r.status_code == 200, r.text
    await _proposal(api, "Web development", "2026-12-02", True, alpha)
    await _proposal(api, "Web development", "2026-12-03", False, alpha)
    await _proposal(api, "Design", "2026-11-20", None, beta)
    return {"p1": p1, "p2": p2, "p3": p3}


def amounts(body: dict, key: str = "rows") -> dict[str, str]:
    return {r["key"]: r["amount"] for r in body[key]}


async def test_dashboard_summary(api: httpx.AsyncClient, dataset: dict) -> None:
    d = (await api.get(f"{BASE}/dashboard/summary")).json()
    assert d["currency"] == "USD" and (d["period_start"], d["period_end"]) == ("2026-12-01", "2026-12-15")
    assert d["kpis"] == {
        "total_clients": 2, "active_projects": 1, "pending_proposals": 1, "accepted_proposals": 1,
        "completed_projects": 2, "pending_tasks": 2, "overdue_tasks": 1, "monthly_revenue": "998.00",
        "outstanding": "0.00", "pending_review": 0,
    }  # fmt: skip
    assert [(r["key"], r["amount"]) for r in d["revenue_trend"]] == [
        ("2026-07", "0.00"), ("2026-08", "0.00"), ("2026-09", "0.00"),
        ("2026-10", "900.00"), ("2026-11", "600.00"), ("2026-12", "998.00"),
    ]  # fmt: skip
    assert (
        d["conversion"]["submitted"] == 2
        and d["conversion"]["accepted"] == 1
        and d["conversion"]["rate"] == 0.5
    )
    assert {r["label"]: r["amount"] for r in d["revenue_by_platform"]} == {
        "Direct": "698.00",
        "Fiverr": "300.00",
    }

    year = (await api.get(f"{BASE}/dashboard/summary", params={"period": "year"})).json()
    assert year["period_start"] == "2026-01-01"
    assert {r["label"]: r["amount"] for r in year["revenue_by_platform"]} == {
        "Upwork": "1500.00", "Direct": "698.00", "Fiverr": "300.00",
    }  # fmt: skip
    assert year["conversion"]["submitted"] == 3
    assert (await api.get(f"{BASE}/dashboard/summary", params={"period": "week"})).status_code == 422


async def test_revenue_analytics(api: httpx.AsyncClient, dataset: dict) -> None:
    series = (await api.get(f"{BASE}/analytics/revenue")).json()  # default: the last 12 months
    assert series["total"] == "2498.00" and amounts(series) == {
        "2026-10": "900.00", "2026-11": "600.00", "2026-12": "998.00",
    }  # fmt: skip
    yearly = (
        await api.get(f"{BASE}/analytics/revenue", params={"granularity": "year", "from": "2025-01-01"})
    ).json()
    assert amounts(yearly) == {"2026": "2498.00"}

    top = (await api.get(f"{BASE}/analytics/revenue-by-platform", params={"top": 2})).json()
    assert [(i["label"], i["amount"]) for i in top["items"]] == [
        ("Upwork", "1500.00"), ("Direct", "698.00"), ("Other", "300.00"),
    ]  # fmt: skip
    assert [i["share"] for i in top["items"]] == [0.6005, 0.2794, 0.1201]
    clients = (await api.get(f"{BASE}/analytics/revenue-by-client")).json()
    assert [(i["label"], i["amount"]) for i in clients["items"]] == [("Alpha", "2198.00"), ("Beta", "300.00")]
    assert "formula" in clients and clients["currency"] == "USD"


async def test_project_and_client_analytics(api: httpx.AsyncClient, dataset: dict) -> None:
    values = (await api.get(f"{BASE}/analytics/project-values")).json()
    assert (values["count"], values["average"], values["median"]) == (2, "900.00", "900.00")
    assert [(p["key"], p["count"], p["average"]) for p in values["by_platform"]] == [
        ("fiverr", 1, "300.00"), ("upwork", 1, "1500.00"),
    ]  # fmt: skip
    none = (
        await api.get(f"{BASE}/analytics/project-values", params={"from": "2025-01-01", "to": "2025-12-31"})
    ).json()
    assert (none["count"], none["average"], none["median"]) == (0, None, None)

    r = (await api.get(f"{BASE}/analytics/retention")).json()
    assert (r["clients"], r["repeat_clients"], r["repeat_rate"], r["repeat_revenue_share"]) == (
        2,
        1,
        0.5,
        0.8799,
    )
    assert r["churned_clients"] == 0


async def test_churn_counts_idle_clients(
    api: httpx.AsyncClient, dataset: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Only analytics sees the later clock; moving the global clock would also expire the login token.
    later = SimpleNamespace(now=lambda: NOW + timedelta(days=400))
    monkeypatch.setattr(analytics, "clock", later)
    r = (await api.get(f"{BASE}/analytics/retention", params={"churn_months": 6})).json()
    assert r["churned_clients"] == 2


async def test_task_and_hours_analytics(api: httpx.AsyncClient, dataset: dict) -> None:
    t = (await api.get(f"{BASE}/analytics/tasks", params={"from": "2026-12-01", "to": "2026-12-31"})).json()
    assert (t["due"], t["completed"], t["on_time"], t["completion_rate"], t["on_time_rate"]) == (
        4,
        2,
        1,
        0.5,
        0.5,
    )
    empty = (
        await api.get(f"{BASE}/analytics/tasks", params={"from": "2030-01-01", "to": "2030-01-31"})
    ).json()
    assert (empty["due"], empty["completion_rate"], empty["on_time_rate"]) == (0, None, None)

    by_project = (await api.get(f"{BASE}/analytics/hours")).json()

    def hours(body: dict) -> list[tuple]:
        return [
            (r["key"], r["estimated_hours"], r["actual_hours"], r["variance_percent"]) for r in body["rows"]
        ]

    assert hours(by_project) == [
        ("Alpha Design", 4.0, 5.0, 25.0), ("Alpha Web", 8.0, 10.0, 25.0), ("Beta Shop", 2.0, 2.0, 0.0),
    ]  # fmt: skip
    by_category = (await api.get(f"{BASE}/analytics/hours", params={"group_by": "category"})).json()
    assert hours(by_category) == [
        ("Design", 4.0, 5.0, 25.0), ("Web development", 10.0, 12.0, 20.0),
    ]  # fmt: skip


async def test_revenue_per_hour_and_categories(api: httpx.AsyncClient, dataset: dict) -> None:
    y = (await api.get(f"{BASE}/analytics/revenue-per-hour")).json()
    assert (y["revenue"], y["hours"], y["hourly_rate"]) == ("2498.00", 17.0, "146.94")
    assert [(r["label"], r["revenue"], r["hours"], r["hourly_rate"]) for r in y["rows"]] == [
        ("Alpha Design", "698.00", 5.0, "139.60"), ("Alpha Web", "1500.00", 10.0, "150.00"),
        ("Beta Shop", "300.00", 2.0, "150.00"),
    ]  # fmt: skip
    december = (
        await api.get(f"{BASE}/analytics/revenue-per-hour", params={"from": "2026-12-01", "to": "2026-12-31"})
    ).json()
    assert (december["revenue"], december["hours"], december["hourly_rate"]) == ("998.00", 7.0, "142.57")

    c = (await api.get(f"{BASE}/analytics/categories")).json()
    assert [
        (r["label"], r["projects"], r["revenue"], r["hours"], r["hourly_yield"], r["proposals_submitted"],
         r["proposals_accepted"], r["win_rate"])
        for r in c["rows"]
    ] == [
        ("Web development", 2, "1800.00", 12.0, "150.00", 2, 1, 0.5),
        ("Design", 1, "698.00", 5.0, "139.60", 1, 0, 0.0),
    ]  # fmt: skip


async def test_reports(api: httpx.AsyncClient, dataset: dict) -> None:
    assert {r["key"] for r in (await api.get(f"{BASE}/reports")).json()} == {
        "revenue", "payments", "expenses", "invoices", "tax",
    }  # fmt: skip
    q = {"from": "2026-10-01", "to": "2026-12-31"}
    revenue = (await api.get(f"{BASE}/reports/revenue", params=q)).json()
    assert revenue["rows"] == [
        ["2026-10", "900.00"], ["2026-11", "600.00"], ["2026-12", "998.00"], ["Total", "2498.00"],
    ]  # fmt: skip
    payments = (await api.get(f"{BASE}/reports/payments", params=q)).json()
    assert len(payments["rows"]) == 5 and len(payments["columns"]) == len(payments["rows"][0])
    csv = await api.get(f"{BASE}/reports/revenue", params={**q, "format": "csv"})
    assert csv.headers["content-type"].startswith("text/csv") and csv.text.splitlines()[0].startswith(
        "Month,"
    )
    for key in ("revenue", "payments", "expenses", "invoices", "tax"):
        pdf = await api.get(f"{BASE}/reports/{key}", params={**q, "format": "pdf"})
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"), key
    assert (await api.get(f"{BASE}/reports/nope", params=q)).status_code == 404
    assert (
        await api.get(f"{BASE}/reports/revenue", params={"from": "2026-12-01", "to": "2026-11-01"})
    ).status_code == 400
