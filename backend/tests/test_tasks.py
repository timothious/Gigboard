from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import text

from app.core import clock
from app.core.db import engine
from tests.conftest import BASE, make_project, make_task, set_status


async def test_task_crud_and_soft_delete(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    task = await make_task(
        api,
        project_id=project["id"],
        priority="high",
        start_date="2030-12-01",
        due_date="2030-12-05",
        estimated_hours=6.5,
    )
    assert task["status"] == "todo" and task["actual_hours"] == 0 and task["overdue"] is False
    assert task["estimated_hours"] == 6.5
    patched = await api.patch(f"{BASE}/tasks/{task['id']}", json={"title": "Renamed", "priority": "urgent"})
    assert patched.status_code == 200 and patched.json()["priority"] == "urgent"
    assert (await api.delete(f"{BASE}/tasks/{task['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/tasks/{task['id']}")).status_code == 404
    assert (await api.get(f"{BASE}/tasks")).json()["total"] == 0  # AC-TSK-01
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM tasks"))).scalar_one() == 1  # soft delete


async def test_validation_rules(api: httpx.AsyncClient) -> None:
    task = await make_task(api)
    for body in ({"actual_hours": 5}, {"status": "completed"}, {"title": ""}, {"title": None}):
        assert (await api.patch(f"{BASE}/tasks/{task['id']}", json=body)).status_code == 422, (
            body
        )  # AC-TSK-07
    bad_dates = await api.post(
        f"{BASE}/tasks", json={"title": "x", "start_date": "2026-12-05", "due_date": "2026-12-01"}
    )
    assert bad_dates.status_code == 422
    assert (await api.post(f"{BASE}/tasks", json={"title": "x", "estimated_hours": -1})).status_code == 422
    assert (
        await api.post(
            f"{BASE}/tasks", json={"title": "x", "project_id": "00000000-0000-0000-0000-000000000000"}
        )
    ).status_code == 422


async def test_milestone_must_belong_to_the_same_project(api: httpx.AsyncClient) -> None:
    a, b = await make_project(api), await make_project(api)
    milestone = (await api.post(f"{BASE}/projects/{a['id']}/milestones", json={"title": "M"})).json()
    cross = await api.post(
        f"{BASE}/tasks", json={"title": "x", "project_id": b["id"], "milestone_id": milestone["id"]}
    )
    assert cross.status_code == 422  # AC-MIL-02
    personal = await api.post(f"{BASE}/tasks", json={"title": "x", "milestone_id": milestone["id"]})
    assert personal.status_code == 422
    task = await make_task(api, project_id=a["id"], milestone_id=milestone["id"])
    moved = await api.patch(f"{BASE}/tasks/{task['id']}", json={"project_id": b["id"]})
    assert moved.status_code == 200 and moved.json()["milestone_id"] is None  # old milestone dropped


async def test_status_history_is_ordered_and_append_only(api: httpx.AsyncClient) -> None:
    task = await make_task(api)
    steps = [
        ("in_progress", {}),
        ("blocked", {"blocked_reason": "Waiting for assets"}),
        ("in_progress", {}),
        ("completed", {}),
    ]
    for to, extra in steps:
        r = await set_status(api, task["id"], to, **extra)
        assert r.status_code == 200 and r.json()["history_entry"]["to_value"] == to
    history = (await api.get(f"{BASE}/tasks/{task['id']}/history")).json()
    assert [(h["from_value"], h["to_value"]) for h in history] == [
        ("todo", "in_progress"),
        ("in_progress", "blocked"),
        ("blocked", "in_progress"),
        ("in_progress", "completed"),
    ]  # AC-TSK-02
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            await conn.execute(text("UPDATE task_history SET to_value = 'x'"))
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            await conn.execute(text("DELETE FROM task_history"))


async def test_blocked_needs_reason_and_completion_dates(api: httpx.AsyncClient) -> None:
    task = await make_task(api)
    assert (await set_status(api, task["id"], "blocked")).status_code == 422  # AC-TSK-03
    blocked = (await set_status(api, task["id"], "blocked", blocked_reason="Waiting")).json()
    assert blocked["blocked_reason"] == "Waiting"
    assert (await set_status(api, task["id"], "todo")).json()["blocked_reason"] is None
    done = (await set_status(api, task["id"], "completed")).json()
    assert done["completed_at"] is not None
    reopened = (await set_status(api, task["id"], "in_progress", note="client asked for changes")).json()
    assert reopened["completed_at"] is None  # AC-TSK-09
    same = await set_status(api, task["id"], "in_progress")
    assert same.status_code == 200 and same.json()["history_entry"] is None  # no change, no history row
    history = (await api.get(f"{BASE}/tasks/{task['id']}/history")).json()
    assert history[-1]["note"] == "client asked for changes"


async def test_overdue_is_derived_in_the_owner_timezone(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-03 21:00 UTC is already 2026-12-04 in Karachi (UTC+5).
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 3, 21, 0, tzinfo=UTC))
    await api.patch(f"{BASE}/settings", json={"timezone": "Asia/Karachi"})
    yesterday = await make_task(api, title="yesterday", due_date="2026-12-03")
    today = await make_task(api, title="today", due_date="2026-12-04")
    done = await make_task(api, title="done", due_date="2026-12-01")
    await set_status(api, done["id"], "completed")
    assert (await api.get(f"{BASE}/tasks/{yesterday['id']}")).json()["overdue"] is True
    assert (await api.get(f"{BASE}/tasks/{today['id']}")).json()["overdue"] is False
    assert (await api.get(f"{BASE}/tasks/{done['id']}")).json()["overdue"] is False
    listed = (await api.get(f"{BASE}/tasks", params={"overdue": "true"})).json()["items"]
    assert [t["id"] for t in listed] == [yesterday["id"]]  # AC-TSK-04


async def test_my_tasks_sections(api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
    seeded = {
        "late": await make_task(api, title="late", due_date="2026-12-08"),
        "now": await make_task(api, title="now", due_date="2026-12-10"),
        "soon": await make_task(api, title="soon", due_date="2026-12-15"),
        "far": await make_task(api, title="far", due_date="2026-12-30"),
        "none": await make_task(api, title="none"),
        "finished": await make_task(api, title="finished", due_date="2026-12-09"),
    }
    await set_status(api, seeded["finished"]["id"], "completed")

    async def ids(section: str) -> set[str]:
        r = await api.get(f"{BASE}/tasks", params={"section": section})
        return {t["title"] for t in r.json()["items"]}

    assert await ids("overdue") == {"late"}
    assert await ids("today") == {"now"}
    assert await ids("upcoming") == {"soon"}
    assert await ids("no_date") == {"none"}
    assert await ids("recent") == {"finished"}  # AC-TSK-06 (personal tasks included: AC-TSK-08)
    assert (await api.get(f"{BASE}/tasks", params={"section": "bogus"})).status_code == 400


async def test_filters_search_and_sort(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    a = await make_task(
        api, project_id=project["id"], title="Write docs", priority="low", due_date="2026-12-20"
    )
    b = await make_task(
        api, project_id=project["id"], title="Fix login", priority="urgent", due_date="2026-12-05"
    )
    await make_task(api, title="Personal errand")
    assert (await api.get(f"{BASE}/tasks", params={"project_id": project["id"]})).json()["total"] == 2
    assert {
        t["id"]
        for t in (await api.get(f"{BASE}/tasks", params={"priority__in": "urgent,high"})).json()["items"]
    } == {b["id"]}
    assert [t["id"] for t in (await api.get(f"{BASE}/tasks", params={"q": "docs"})).json()["items"]] == [
        a["id"]
    ]
    ordered = (
        await api.get(f"{BASE}/tasks", params={"project_id": project["id"], "sort": "-due_date"})
    ).json()["items"]
    assert [t["id"] for t in ordered] == [a["id"], b["id"]]
    assert (await api.get(f"{BASE}/tasks", params={"sort": "password"})).status_code == 400


async def test_board_columns_and_move(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    pid = project["id"]
    t1, t2, t3 = [await make_task(api, project_id=pid, title=f"t{i}") for i in (1, 2, 3)]
    board = (await api.get(f"{BASE}/tasks/board", params={"project_id": pid})).json()
    assert [c["status"] for c in board] == [
        "todo",
        "in_progress",
        "in_review",
        "blocked",
        "completed",
    ]  # AC-TSK-05
    assert [t["title"] for t in board[0]["tasks"]] == ["t1", "t2", "t3"]

    moved = await api.post(f"{BASE}/tasks/{t3['id']}/move", json={"status": "in_progress"})
    assert moved.json()["status"] == "in_progress"
    await api.post(f"{BASE}/tasks/{t1['id']}/move", json={"status": "in_progress", "after_id": t3["id"]})
    await api.post(
        f"{BASE}/tasks/{t2['id']}/move",
        json={"status": "in_progress", "after_id": t3["id"], "before_id": t1["id"]},
    )
    column = (await api.get(f"{BASE}/tasks/board", params={"project_id": pid})).json()[1]["tasks"]
    assert [t["title"] for t in column] == ["t3", "t2", "t1"]  # order persists between neighbours
    top = await api.post(
        f"{BASE}/tasks/{t1['id']}/move", json={"status": "in_progress", "before_id": t3["id"]}
    )
    assert top.status_code == 200
    assert [
        t["title"]
        for t in (await api.get(f"{BASE}/tasks/board", params={"project_id": pid})).json()[1]["tasks"]
    ][0] == "t1"
    history = (await api.get(f"{BASE}/tasks/{t3['id']}/history")).json()
    assert history[0]["to_value"] == "in_progress"  # a move across columns is a status change
    wrong = await api.post(
        f"{BASE}/tasks/{t2['id']}/move", json={"status": "completed", "after_id": t3["id"]}
    )
    assert wrong.status_code == 422


async def test_deleting_a_task_with_time_needs_confirmation(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    task = await make_task(api, project_id=project["id"])
    await api.post(
        f"{BASE}/time-entries",
        json={"task_id": task["id"], "started_at": "2026-11-01T10:00:00Z", "duration_seconds": 3600},
    )
    refused = await api.delete(f"{BASE}/tasks/{task['id']}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "confirmation_required")
    assert (await api.delete(f"{BASE}/tasks/{task['id']}", params={"confirm": "true"})).status_code == 204
    entries = (await api.get(f"{BASE}/time-entries", params={"project_id": project["id"]})).json()
    assert entries["total"] == 1  # the time stays


async def test_tags_notes_and_files_work_on_projects_and_tasks(api: httpx.AsyncClient) -> None:
    task = await make_task(api)
    tag = (await api.post(f"{BASE}/tags", json={"name": "Urgent work"})).json()
    assert (
        await api.put(f"{BASE}/tasks/{task['id']}/tags", json={"tag_ids": [tag["id"]]})
    ).status_code == 200
    assert (await api.post(f"{BASE}/tasks/{task['id']}/notes", json={"body": "remember"})).status_code == 201
    hits = (await api.get(f"{BASE}/search", params={"q": "auth", "types": "task"})).json()
    assert [h["id"] for h in hits] == [task["id"]]
