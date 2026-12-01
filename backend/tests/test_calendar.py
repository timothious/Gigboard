import httpx

from tests.conftest import BASE, make_client, make_project, make_task


async def test_calendar_collects_every_dated_item(api: httpx.AsyncClient, platform_id: str) -> None:
    await api.patch(f"{BASE}/settings", json={"timezone": "Asia/Karachi"})
    project = await make_project(api, deadline="2026-12-20")
    await make_task(api, project_id=project["id"], title="Ship it", due_date="2026-12-12")
    await api.post(
        f"{BASE}/projects/{project['id']}/milestones", json={"title": "Beta", "due_date": "2026-12-10"}
    )
    await api.post(
        f"{BASE}/leads",
        json={"title": "Acme lead", "platform_id": platform_id, "follow_up_date": "2026-12-11"},
    )
    cid = await make_client(api)
    proposal = (
        await api.post(
            f"{BASE}/proposals",
            json={
                "platform_id": platform_id,
                "client_id": cid,
                "job_title": "Big job",
                "cover_letter": "c",
                "status": "submitted",
            },
        )
    ).json()
    # 2026-12-14 20:00 UTC is already 2026-12-15 01:00 in Karachi.
    await api.post(
        f"{BASE}/proposals/{proposal['id']}/events",
        json={"event_type": "interview", "occurred_at": "2026-12-14T20:00:00Z"},
    )
    await api.post(
        f"{BASE}/proposals/{proposal['id']}/events",
        json={"event_type": "note", "occurred_at": "2026-12-11T10:00:00Z"},
    )

    items = (await api.get(f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31"})).json()
    assert [(i["date"], i["type"]) for i in items] == [
        ("2026-12-10", "milestone"),
        ("2026-12-11", "follow_up"),
        ("2026-12-12", "task"),
        ("2026-12-15", "interview"),
        ("2026-12-20", "project"),
    ]  # the interview lands on the owner's local day; plain notes are not calendar items
    only = (
        await api.get(
            f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31", "types": "task,project"}
        )
    ).json()
    assert [i["type"] for i in only] == ["task", "project"]
    narrow = (await api.get(f"{BASE}/calendar", params={"from": "2026-12-12", "to": "2026-12-12"})).json()
    assert [i["type"] for i in narrow] == ["task"]


async def test_calendar_hides_finished_and_archived_work(api: httpx.AsyncClient, platform_id: str) -> None:
    project = await make_project(api, deadline="2026-12-20")
    task = await make_task(api, project_id=project["id"], due_date="2026-12-12")
    await api.post(f"{BASE}/tasks/{task['id']}/status", json={"to_status": "completed"})
    lead = (
        await api.post(
            f"{BASE}/leads", json={"title": "L", "platform_id": platform_id, "follow_up_date": "2026-12-11"}
        )
    ).json()
    await api.patch(f"{BASE}/leads/{lead['id']}", json={"status": "lost"})
    await api.post(f"{BASE}/projects/{project['id']}/archive")
    assert (await api.get(f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31"})).json() == []


async def test_calendar_parameter_validation(api: httpx.AsyncClient) -> None:
    assert (
        await api.get(f"{BASE}/calendar", params={"from": "2026-12-31", "to": "2026-12-01"})
    ).status_code == 400
    assert (
        await api.get(f"{BASE}/calendar", params={"from": "2020-01-01", "to": "2026-12-01"})
    ).status_code == 400
    assert (
        await api.get(f"{BASE}/calendar", params={"from": "2026-12-01", "to": "2026-12-31", "types": "bogus"})
    ).status_code == 400
    assert (await api.get(f"{BASE}/calendar")).status_code == 422
