import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

from app.core import clock
from app.core.db import engine
from tests.conftest import BASE, make_project, make_task


def freeze(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: moment)


async def test_start_and_stop_measure_the_elapsed_time(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = await make_project(api)
    task = await make_task(api, project_id=project["id"], estimated_hours=1)
    start = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    freeze(monkeypatch, start)
    r = await api.post(f"{BASE}/timer/start", json={"task_id": task["id"]})
    assert r.status_code == 201 and r.json()["is_running"] is True and r.json()["project_id"] == project["id"]
    assert (await api.get(f"{BASE}/timer")).json()["id"] == r.json()[
        "id"
    ]  # AC-TIM-03: it is stored server-side
    freeze(monkeypatch, start + timedelta(minutes=90, seconds=30))
    stopped = (await api.post(f"{BASE}/timer/stop")).json()
    assert stopped["duration_seconds"] == 5430 and stopped["is_running"] is False  # AC-TIM-01
    assert (await api.get(f"{BASE}/timer")).json() is None
    assert (await api.post(f"{BASE}/timer/stop")).status_code == 404

    refreshed = (await api.get(f"{BASE}/tasks/{task['id']}")).json()
    assert refreshed["actual_hours"] == 1.51  # derived from time entries
    progress = (await api.get(f"{BASE}/projects/{project['id']}")).json()["progress"]
    assert (
        progress["actual_hours"] == 1.51 and progress["variance_percent"] == 50.8
    )  # AC-TIM-05 style variance


async def test_second_timer_conflicts_unless_stop_current(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    first = (await api.post(f"{BASE}/timer/start", json={"project_id": project["id"]})).json()
    r = await api.post(f"{BASE}/timer/start", json={"project_id": project["id"]})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "timer_running")
    assert r.json()["error"]["details"][0]["running_entry_id"] == first["id"]
    second = await api.post(f"{BASE}/timer/start", json={"project_id": project["id"], "stop_current": True})
    assert second.status_code == 201
    entries = (await api.get(f"{BASE}/time-entries")).json()["items"]
    assert sorted(e["is_running"] for e in entries) == [False, True]  # AC-TIM-02


async def test_twenty_parallel_starts_leave_exactly_one_running(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    results = await asyncio.gather(
        *[api.post(f"{BASE}/timer/start", json={"project_id": project["id"]}) for _ in range(20)]
    )
    codes = sorted(r.status_code for r in results)
    assert codes == [201] + [409] * 19
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT count(*) FROM time_entries WHERE ended_at IS NULL"))
        ).scalar_one() == 1
        with pytest.raises(Exception, match="uq_time_entries_one_running"):
            await conn.execute(
                text(f"INSERT INTO time_entries (project_id, started_at) VALUES ('{project['id']}', now())")
            )


async def test_timer_scope_rules(api: httpx.AsyncClient) -> None:
    project, other = await make_project(api), await make_project(api)
    personal = await make_task(api)
    mine = await make_task(api, project_id=project["id"])
    assert (await api.post(f"{BASE}/timer/start", json={})).status_code == 422
    assert (await api.post(f"{BASE}/timer/start", json={"task_id": personal["id"]})).status_code == 422
    assert (
        await api.post(f"{BASE}/timer/start", json={"task_id": mine["id"], "project_id": other["id"]})
    ).status_code == 422
    assert (
        await api.post(f"{BASE}/timer/start", json={"project_id": "00000000-0000-0000-0000-000000000000"})
    ).status_code == 422


async def test_manual_entries_validation_and_warnings(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    base = {"project_id": project["id"], "started_at": "2026-11-20T10:00:00Z"}
    backwards = await api.post(f"{BASE}/time-entries", json={**base, "ended_at": "2026-11-20T09:00:00Z"})
    assert backwards.status_code == 422  # AC-TIM-04
    both = await api.post(
        f"{BASE}/time-entries", json={**base, "ended_at": "2026-11-20T11:00:00Z", "duration_seconds": 3600}
    )
    neither = await api.post(f"{BASE}/time-entries", json=base)
    assert both.status_code == neither.status_code == 422
    naive = await api.post(
        f"{BASE}/time-entries", json={**base, "started_at": "2026-11-20T10:00:00", "duration_seconds": 60}
    )
    assert naive.status_code == 422
    future = datetime.now(UTC) + timedelta(days=2)
    soon = await api.post(
        f"{BASE}/time-entries",
        json={"project_id": project["id"], "started_at": future.isoformat(), "duration_seconds": 600},
    )
    assert soon.status_code == 422  # BR-18: no more than 24 h ahead

    first = await api.post(
        f"{BASE}/time-entries", json={**base, "ended_at": "2026-11-20T11:00:00Z", "note": "design"}
    )
    assert (
        first.status_code == 201
        and first.json()["duration_seconds"] == 3600
        and first.json()["warnings"] == []
    )
    overlapping = await api.post(
        f"{BASE}/time-entries", json={**base, "started_at": "2026-11-20T10:30:00Z", "duration_seconds": 1800}
    )
    assert overlapping.status_code == 201 and len(overlapping.json()["warnings"]) == 1  # AC-TIM-07
    adjacent = await api.post(
        f"{BASE}/time-entries", json={**base, "started_at": "2026-11-20T11:00:00Z", "duration_seconds": 600}
    )
    assert adjacent.json()["warnings"] == []


async def test_edit_and_delete_entries_leave_an_audit_trail(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    entry = (
        await api.post(
            f"{BASE}/time-entries",
            json={
                "project_id": project["id"],
                "started_at": "2026-11-20T10:00:00Z",
                "duration_seconds": 3600,
            },
        )
    ).json()
    edited = await api.patch(
        f"{BASE}/time-entries/{entry['id']}", json={"ended_at": "2026-11-20T12:00:00Z", "billable": False}
    )
    assert edited.json()["duration_seconds"] == 7200 and edited.json()["billable"] is False
    assert (
        await api.patch(f"{BASE}/time-entries/{entry['id']}", json={"ended_at": "2026-11-20T09:00:00Z"})
    ).status_code == 422
    assert (await api.patch(f"{BASE}/time-entries/{entry['id']}", json={"billable": None})).status_code == 422
    assert (await api.delete(f"{BASE}/time-entries/{entry['id']}")).status_code == 204
    kinds = [
        a["activity_type"]
        for a in (await api.get(f"{BASE}/projects/{project['id']}/activities")).json()["items"]
    ]
    assert {"updated", "deleted"} <= set(kinds)  # FR-085
    assert (await api.get(f"{BASE}/time-entries")).json()["total"] == 0

    running = (await api.post(f"{BASE}/timer/start", json={"project_id": project["id"]})).json()
    assert (
        await api.patch(f"{BASE}/time-entries/{running['id']}", json={"ended_at": "2026-12-30T00:00:00Z"})
    ).status_code == 422


async def test_reports_split_midnight_in_the_owner_timezone(api: httpx.AsyncClient) -> None:
    await api.patch(f"{BASE}/settings", json={"timezone": "Asia/Karachi"})
    project = await make_project(api)
    # 23:00-01:00 Karachi spans local midnight: 19:00-21:00 UTC on 2026-11-20.
    await api.post(
        f"{BASE}/time-entries",
        json={
            "project_id": project["id"],
            "started_at": "2026-11-20T18:00:00Z",
            "ended_at": "2026-11-20T20:00:00Z",
        },
    )
    await api.post(
        f"{BASE}/time-entries",
        json={
            "project_id": project["id"],
            "started_at": "2026-11-23T05:00:00Z",
            "duration_seconds": 3600,
            "billable": False,
        },
    )
    params = {"from": "2026-11-20", "to": "2026-11-30"}
    by_day = (await api.get(f"{BASE}/time/reports", params={**params, "group_by": "day"})).json()
    assert {r["key"]: r["total_seconds"] for r in by_day["rows"]} == {
        "2026-11-20": 3600,
        "2026-11-21": 3600,
        "2026-11-23": 3600,
    }  # AC-TIM-06
    assert (
        by_day["total_seconds"] == 10800
        and by_day["billable_seconds"] == 7200
        and by_day["non_billable_seconds"] == 3600
    )
    by_week = (await api.get(f"{BASE}/time/reports", params={**params, "group_by": "week"})).json()
    assert {r["key"]: r["total_seconds"] for r in by_week["rows"]} == {"2026-11-16": 7200, "2026-11-23": 3600}
    by_project = (await api.get(f"{BASE}/time/reports", params={**params, "group_by": "project"})).json()
    assert by_project["rows"][0]["label"] == "Dashboard build" and by_project["rows"][0]["hours"] == 3.0
    for group in ("client", "category"):
        rows = (await api.get(f"{BASE}/time/reports", params={**params, "group_by": group})).json()["rows"]
        assert sum(r["total_seconds"] for r in rows) == 10800
    clipped = (
        await api.get(
            f"{BASE}/time/reports", params={"from": "2026-11-21", "to": "2026-11-21", "group_by": "day"}
        )
    ).json()
    assert clipped["total_seconds"] == 3600  # only the part inside the range counts
    assert (
        await api.get(
            f"{BASE}/time/reports", params={"from": "2026-12-01", "to": "2026-11-01", "group_by": "day"}
        )
    ).status_code == 400
    assert (await api.get(f"{BASE}/time/reports", params={**params, "group_by": "nope"})).status_code == 422


async def test_csv_export_escapes_formulas(api: httpx.AsyncClient) -> None:
    project = await make_project(api, name='=HYPERLINK("http://evil")')
    await api.post(
        f"{BASE}/time-entries",
        json={
            "project_id": project["id"],
            "started_at": "2026-11-20T10:00:00Z",
            "duration_seconds": 5400,
            "note": "+cmd|' /C calc'!A0",
        },
    )
    r = await api.get(f"{BASE}/time/export.csv", params={"from": "2026-11-20", "to": "2026-11-20"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"].startswith("attachment")
    lines = r.text.strip().splitlines()
    assert lines[0] == "date,start,end,hours,project,task,billable,note"
    assert "1.5" in lines[1] and "'=HYPERLINK" in lines[1] and "'+cmd" in lines[1]
