"""Subtasks, checklists, recurring tasks and reminders (FR-014, FR-078, FR-079, FR-155)."""

from datetime import UTC, date, datetime

import httpx
import pytest

from app.core import clock
from app.modules.tasks import service as tasks
from tests.conftest import BASE, make_project, make_task, set_status

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("day", "rule", "after", "expected"),
    [
        (date(2026, 12, 1), {"every": 1, "unit": "day"}, date(2026, 12, 1), date(2026, 12, 2)),
        (date(2026, 12, 1), {"every": 2, "unit": "week"}, date(2026, 12, 1), date(2026, 12, 15)),
        (date(2027, 1, 31), {"every": 1, "unit": "month"}, date(2027, 1, 31), date(2027, 2, 28)),
        (date(2026, 11, 30), {"every": 3, "unit": "month"}, date(2026, 11, 30), date(2027, 2, 28)),
        # finished late: skip the occurrences that would already be in the past
        (date(2026, 12, 1), {"every": 1, "unit": "week"}, date(2026, 12, 10), date(2026, 12, 15)),
        (date(2026, 12, 1), {"every": 1, "unit": "day"}, date(2026, 12, 10), date(2026, 12, 11)),
    ],
)
def test_next_occurrence(day: date, rule: dict, after: date, expected: date) -> None:
    assert tasks.advance(day, rule, after=after) == expected


async def test_subtasks_follow_their_parent(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    parent = await make_task(api, project_id=project["id"], title="Parent")
    child = await make_task(api, title="Child", parent_task_id=parent["id"], project_id=None)
    assert child["project_id"] == project["id"] and child["parent_task_id"] == parent["id"]
    await make_task(api, title="Second", parent_task_id=parent["id"])
    assert (await set_status(api, child["id"], "completed")).status_code == 200
    got = (await api.get(f"{BASE}/tasks/{parent['id']}")).json()
    assert (got["subtasks_total"], got["subtasks_done"]) == (2, 1)
    listed = (await api.get(f"{BASE}/tasks", params={"parent_task_id": parent["id"]})).json()
    assert listed["total"] == 2

    nested = await api.post(f"{BASE}/tasks", json={"title": "Too deep", "parent_task_id": child["id"]})
    assert nested.status_code == 422  # one level only
    repeating = await api.post(
        f"{BASE}/tasks",
        json={"title": "x", "parent_task_id": parent["id"], "recurrence": {"every": 1, "unit": "day"}},
    )
    assert repeating.status_code == 422
    moved = await api.patch(f"{BASE}/tasks/{parent['id']}", json={"project_id": None})
    assert moved.status_code == 422  # the subtasks would be left behind
    assert (await api.patch(f"{BASE}/tasks/{child['id']}", json={"project_id": None})).status_code == 422
    ghost = await api.post(
        f"{BASE}/tasks", json={"title": "x", "parent_task_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert ghost.status_code == 404

    assert (await api.delete(f"{BASE}/tasks/{parent['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/tasks/{child['id']}")).status_code == 404  # they go with the parent


async def test_checklist(api: httpx.AsyncClient) -> None:
    task = await make_task(api)
    other = await make_task(api, title="Other")
    a = (await api.post(f"{BASE}/tasks/{task['id']}/checklist", json={"title": "Draft"})).json()
    b = (await api.post(f"{BASE}/tasks/{task['id']}/checklist", json={"title": "Review"})).json()
    assert (a["position"], b["position"], a["done"]) == (1, 2, False)
    done = await api.patch(
        f"{BASE}/tasks/{task['id']}/checklist/{a['id']}", json={"done": True, "title": "Draft v2"}
    )
    assert done.json()["done"] is True and done.json()["title"] == "Draft v2"
    got = (await api.get(f"{BASE}/tasks/{task['id']}")).json()
    assert (got["checklist_total"], got["checklist_done"]) == (2, 1)
    items = (await api.get(f"{BASE}/tasks/{task['id']}/checklist")).json()
    assert [i["title"] for i in items] == ["Draft v2", "Review"]
    wrong = await api.patch(f"{BASE}/tasks/{other['id']}/checklist/{a['id']}", json={"done": False})
    assert wrong.status_code == 404  # an item is only reachable through its own task
    assert (await api.post(f"{BASE}/tasks/{task['id']}/checklist", json={"title": ""})).status_code == 422
    assert (await api.delete(f"{BASE}/tasks/{task['id']}/checklist/{b['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/tasks/{task['id']}")).json()["checklist_total"] == 1


async def test_completing_a_recurring_task_creates_the_next(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)
    project = await make_project(api)
    task = await make_task(
        api,
        project_id=project["id"],
        title="Weekly report",
        start_date="2026-11-30",
        due_date="2026-12-01",
        recurrence={"every": 1, "unit": "week"},
        estimated_hours=2,
    )
    assert task["recurrence"] == {"every": 1, "unit": "week"}
    await api.post(f"{BASE}/tasks/{task['id']}/checklist", json={"title": "Collect numbers"})
    item = (await api.get(f"{BASE}/tasks/{task['id']}/checklist")).json()[0]
    await api.patch(f"{BASE}/tasks/{task['id']}/checklist/{item['id']}", json={"done": True})

    assert (await set_status(api, task["id"], "completed")).status_code == 200
    todo = (await api.get(f"{BASE}/tasks", params={"status__in": "todo", "project_id": project["id"]})).json()
    assert todo["total"] == 1
    nxt = todo["items"][0]
    assert nxt["id"] != task["id"] and nxt["title"] == "Weekly report" and nxt["status"] == "todo"
    assert (nxt["due_date"], nxt["start_date"]) == (
        "2026-12-15",
        "2026-12-14",
    )  # finished late: not already overdue
    assert nxt["recurrence"] == {"every": 1, "unit": "week"} and nxt["estimated_hours"] == 2
    copied = (await api.get(f"{BASE}/tasks/{nxt['id']}/checklist")).json()
    assert [(c["title"], c["done"]) for c in copied] == [("Collect numbers", False)]
    activities = (await api.get(f"{BASE}/tasks/{nxt['id']}/activities")).json()["items"]
    assert any("Next occurrence" in a["summary"] for a in activities)

    # the board's drag-to-complete does the same
    column = await api.post(f"{BASE}/tasks/{nxt['id']}/move", json={"status": "completed"})
    assert column.status_code == 200
    todo = (await api.get(f"{BASE}/tasks", params={"status__in": "todo", "project_id": project["id"]})).json()
    assert [t["due_date"] for t in todo["items"]] == ["2026-12-22"]
    # an ordinary task creates nothing
    plain = await make_task(api, title="One-off")
    await set_status(api, plain["id"], "completed")
    assert (await api.get(f"{BASE}/tasks", params={"status__in": "todo"})).json()["total"] == 1
    cleared = await api.patch(f"{BASE}/tasks/{todo['items'][0]['id']}", json={"recurrence": None})
    assert cleared.status_code == 200 and cleared.json()["recurrence"] is None


async def test_recurrence_is_validated(api: httpx.AsyncClient) -> None:
    for bad in ({"every": 0, "unit": "day"}, {"every": 1, "unit": "year"}, {"every": 1}):
        r = await api.post(f"{BASE}/tasks", json={"title": "x", "recurrence": bad})
        assert r.status_code == 422, bad


async def set_timezone(api: httpx.AsyncClient, tz: str) -> None:
    assert (await api.patch(f"{BASE}/settings", json={"timezone": tz})).status_code == 200


async def test_reminders_in_the_owner_timezone(api: httpx.AsyncClient) -> None:
    await set_timezone(api, "Asia/Karachi")  # UTC+5
    r = await api.post(
        f"{BASE}/reminders",
        json={
            "title": "Call Acme",
            "remind_on": "2026-12-12",
            "remind_time": "09:30",
            "notes": "ask about scope",
        },
    )
    assert r.status_code == 201, r.text
    rem = r.json()
    assert (rem["remind_on"], rem["remind_time"], rem["all_day"], rem["done"]) == (
        "2026-12-12",
        "09:30:00",
        False,
        False,
    )
    all_day = (
        await api.post(f"{BASE}/reminders", json={"title": "Renew domain", "remind_on": "2026-12-13"})
    ).json()
    assert all_day["all_day"] is True and all_day["remind_time"] is None

    moved = (await api.patch(f"{BASE}/reminders/{rem['id']}", json={"remind_on": "2026-12-14"})).json()
    assert (moved["remind_on"], moved["remind_time"]) == ("2026-12-14", "09:30:00")  # the time of day is kept
    cleared = (await api.patch(f"{BASE}/reminders/{rem['id']}", json={"all_day": True})).json()
    assert (
        cleared["all_day"] is True and cleared["remind_time"] is None and cleared["remind_on"] == "2026-12-14"
    )
    timed = (await api.patch(f"{BASE}/reminders/{all_day['id']}", json={"remind_time": "18:00"})).json()
    assert (timed["all_day"], timed["remind_time"]) == (False, "18:00:00")
    both = await api.patch(
        f"{BASE}/reminders/{all_day['id']}", json={"all_day": True, "remind_time": "10:00"}
    )
    assert both.status_code == 422
    assert (
        await api.post(f"{BASE}/reminders", json={"title": "", "remind_on": "2026-12-12"})
    ).status_code == 422
    assert (await api.post(f"{BASE}/reminders", json={"title": "x"})).status_code == 422

    cal = (
        await api.get(
            f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31", "types": "reminder"}
        )
    ).json()
    assert {(c["title"], c["date"]) for c in cal} == {
        ("Call Acme", "2026-12-14"),
        ("Renew domain", "2026-12-13"),
    }
    done = (await api.patch(f"{BASE}/reminders/{rem['id']}", json={"done": True})).json()
    assert done["done"] is True and done["done_at"]
    cal = (
        await api.get(
            f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31", "types": "reminder"}
        )
    ).json()
    assert [c["title"] for c in cal] == ["Renew domain"]  # done reminders leave the calendar
    assert (await api.get(f"{BASE}/reminders")).json()["total"] == 1
    assert (await api.get(f"{BASE}/reminders", params={"include_done": "true"})).json()["total"] == 2
    activities = (await api.get(f"{BASE}/reminders/{rem['id']}/activities")).json()["items"]
    assert {"created", "updated", "completed"} <= {a["activity_type"] for a in activities}
    assert (await api.delete(f"{BASE}/reminders/{rem['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/reminders/{rem['id']}")).status_code == 404


async def test_a_late_night_reminder_stays_on_its_local_day(api: httpx.AsyncClient) -> None:
    await set_timezone(api, "America/Los_Angeles")  # UTC-8: 23:30 local is already tomorrow in UTC
    r = (
        await api.post(
            f"{BASE}/reminders", json={"title": "Late", "remind_on": "2026-12-12", "remind_time": "23:30"}
        )
    ).json()
    assert (r["remind_on"], r["remind_time"]) == ("2026-12-12", "23:30:00")
    cal = (
        await api.get(
            f"{BASE}/calendar", params={"from": "2026-12-12", "to": "2026-12-12", "types": "reminder"}
        )
    ).json()
    assert [c["date"] for c in cal] == ["2026-12-12"]
