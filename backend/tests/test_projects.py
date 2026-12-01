import httpx
import pytest

from tests.conftest import BASE, make_client, make_project, make_task, set_status


async def accepted_proposal(api: httpx.AsyncClient, platform_id: str, client_id: str | None) -> dict:
    r = await api.post(
        f"{BASE}/proposals",
        json={
            "platform_id": platform_id, "client_id": client_id, "job_title": "React dashboard",
            "cover_letter": "Hi", "status": "submitted",
            "proposed_amount": {"amount": "1800.00", "currency": "EUR"},
        },
    )  # fmt: skip
    p = r.json()
    assert (
        await api.post(f"{BASE}/proposals/{p['id']}/status", json={"to_status": "accepted"})
    ).status_code == 200
    return p


async def test_manual_project_and_validation(api: httpx.AsyncClient) -> None:
    cid = await make_client(api)
    p = await make_project(
        api,
        cid,
        budget={"amount": "5000.00", "currency": "USD"},
        deadline="2027-01-31",
        start_date="2027-01-01",
    )
    assert p["status"] == "planned" and p["proposal_id"] is None  # BR-04
    assert p["budget"] == {"amount": "5000.00", "currency": "USD"}
    assert p["progress"] == {
        "percent": 0,
        "tasks_total": 0,
        "tasks_completed": 0,
        "estimated_hours": 0.0,
        "actual_hours": 0.0,
        "variance_percent": None,
    }

    assert (await api.post(f"{BASE}/projects", json={"name": "No client"})).status_code == 422  # AC-PRJ-01
    bad_dates = await api.post(
        f"{BASE}/projects",
        json={"client_id": cid, "name": "x", "start_date": "2027-02-01", "deadline": "2027-01-01"},
    )
    assert bad_dates.status_code == 422  # AC-PRJ-02
    ghost = await api.post(
        f"{BASE}/projects", json={"client_id": "00000000-0000-0000-0000-000000000000", "name": "x"}
    )
    assert ghost.status_code == 422
    patch = await api.patch(f"{BASE}/projects/{p['id']}", json={"client_id": cid})
    assert patch.status_code == 422  # client is fixed at creation
    ok = await api.patch(f"{BASE}/projects/{p['id']}", json={"name": "Renamed", "deadline": "2027-03-01"})
    assert ok.status_code == 200 and ok.json()["name"] == "Renamed" and ok.headers["ETag"] == '"2"'
    assert (await api.patch(f"{BASE}/projects/{p['id']}", json={"deadline": "2026-12-01"})).status_code == 422


async def test_duplicate_external_id(api: httpx.AsyncClient, platform_id: str) -> None:
    cid = await make_client(api)
    first = await make_project(api, cid, platform_id=platform_id, external_id="contract-1")
    dup = await api.post(
        f"{BASE}/projects",
        json={"client_id": cid, "name": "again", "platform_id": platform_id, "external_id": "contract-1"},
    )
    assert dup.status_code == 409 and dup.json()["error"]["details"][0]["existing_id"] == first["id"]


async def test_create_from_accepted_proposal(api: httpx.AsyncClient, platform_id: str) -> None:
    cid = await make_client(api)
    proposal = await accepted_proposal(api, platform_id, cid)
    r = await api.post(
        f"{BASE}/proposals/{proposal['id']}/create-project",
        json={
            "start_date": "2026-12-01", "deadline": "2027-01-15",
            "milestones": [{"title": "Design approval", "due_date": "2026-12-08"}, {"title": "Launch"}],
        },
    )  # fmt: skip
    assert r.status_code == 201
    project = r.json()
    assert project["proposal_id"] == proposal["id"] and project["client_id"] == cid
    assert project["name"] == "React dashboard" and project["platform_id"] == platform_id
    assert project["budget"] == {"amount": "1800.00", "currency": "EUR"}
    milestones = (await api.get(f"{BASE}/projects/{project['id']}/milestones")).json()
    assert [(m["title"], m["sort_order"]) for m in milestones] == [("Design approval", 1), ("Launch", 2)]
    again = await api.post(f"{BASE}/proposals/{proposal['id']}/create-project")
    assert (again.status_code, again.json()["error"]["code"]) == (
        409,
        "duplicate",
    )  # one project per proposal
    found = (await api.get(f"{BASE}/projects", params={"proposal_id": proposal["id"]})).json()
    assert found["total"] == 1


async def test_create_from_proposal_rules(api: httpx.AsyncClient, platform_id: str) -> None:
    cid = await make_client(api)
    r = await api.post(
        f"{BASE}/proposals",
        json={
            "platform_id": platform_id,
            "client_id": cid,
            "job_title": "t",
            "cover_letter": "c",
            "status": "submitted",
        },
    )
    not_accepted = await api.post(f"{BASE}/proposals/{r.json()['id']}/create-project")
    assert (not_accepted.status_code, not_accepted.json()["error"]["code"]) == (409, "invalid_state")
    no_client = await accepted_proposal(api, platform_id, None)
    assert (await api.post(f"{BASE}/proposals/{no_client['id']}/create-project")).status_code == 422
    assert (
        await api.post(f"{BASE}/proposals/00000000-0000-0000-0000-000000000000/create-project")
    ).status_code == 404


async def test_completing_needs_override_when_work_is_open(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    task = await make_task(api, project_id=project["id"])
    await set_status(api, task["id"], "in_progress")
    blocked = await api.post(f"{BASE}/projects/{project['id']}/status", json={"to_status": "completed"})
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (409, "needs_override")  # AC-PRJ-03
    done = await api.post(
        f"{BASE}/projects/{project['id']}/status", json={"to_status": "completed", "override": True}
    )
    assert done.json()["status"] == "completed" and done.json()["completed_at"] is not None
    reopened = await api.post(f"{BASE}/projects/{project['id']}/status", json={"to_status": "active"})
    assert reopened.json()["completed_at"] is None
    kinds = [
        a["activity_type"]
        for a in (await api.get(f"{BASE}/projects/{project['id']}/activities")).json()["items"]
    ]
    assert "reopened" in kinds and "status_changed" in kinds


async def test_archive_hides_project(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    await api.post(f"{BASE}/projects/{project['id']}/archive")
    assert (await api.get(f"{BASE}/projects")).json()["total"] == 0
    assert (await api.get(f"{BASE}/projects", params={"include_archived": "true"})).json()["total"] == 1
    await api.post(f"{BASE}/projects/{project['id']}/unarchive")
    assert (await api.get(f"{BASE}/projects")).json()["total"] == 1


async def test_progress_by_count_and_by_estimate(api: httpx.AsyncClient) -> None:
    by_count = await make_project(api)
    tasks = [await make_task(api, project_id=by_count["id"], title=f"t{i}") for i in range(4)]
    for t in tasks[:2]:
        await set_status(api, t["id"], "completed")
    assert (await api.get(f"{BASE}/projects/{by_count['id']}")).json()["progress"][
        "percent"
    ] == 50  # AC-PRJ-06

    weighted = await make_project(api)
    hours = [2, 2, 4, 8]
    made = [
        await make_task(api, project_id=weighted["id"], title=f"w{i}", estimated_hours=h)
        for i, h in enumerate(hours)
    ]
    for t in made[:2]:
        await set_status(api, t["id"], "completed")
    assert (await api.get(f"{BASE}/projects/{weighted['id']}")).json()["progress"]["percent"] == 25


async def test_milestones_crud_order_progress_and_delete(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    pid = project["id"]
    ids = []
    for title in ("One", "Two", "Three"):
        r = await api.post(f"{BASE}/projects/{pid}/milestones", json={"title": title, "amount": "100.00"})
        assert r.status_code == 201
        ids.append(r.json()["id"])
    assert [m["sort_order"] for m in (await api.get(f"{BASE}/projects/{pid}/milestones")).json()] == [
        1,
        2,
        3,
    ]  # AC-MIL-01
    assert (
        await api.post(f"{BASE}/projects/{pid}/milestones/reorder", json={"ordered_ids": ids[::-1]})
    ).status_code == 204
    assert [m["title"] for m in (await api.get(f"{BASE}/projects/{pid}/milestones")).json()] == [
        "Three",
        "Two",
        "One",
    ]
    assert (
        await api.post(f"{BASE}/projects/{pid}/milestones/reorder", json={"ordered_ids": ids[:2]})
    ).status_code == 422

    tasks = [await make_task(api, project_id=pid, milestone_id=ids[0], title=f"m{i}") for i in range(5)]
    for t in tasks[:3]:
        await set_status(api, t["id"], "completed")
    m = (await api.get(f"{BASE}/milestones/{ids[0]}")).json()
    assert (m["progress_percent"], m["tasks_total"], m["tasks_completed"]) == (60, 5, 3)  # AC-MIL-03

    done = await api.patch(f"{BASE}/milestones/{ids[0]}", json={"status": "completed"})
    assert done.json()["completed_at"] is not None
    assert (await api.delete(f"{BASE}/milestones/{ids[0]}")).status_code == 204
    survivor = (await api.get(f"{BASE}/tasks/{tasks[0]['id']}")).json()
    assert survivor["milestone_id"] is None and survivor["status"] == "completed"  # AC-MIL-05
    assert (await api.get(f"{BASE}/milestones/{ids[0]}")).status_code == 404


async def test_client_archive_needs_confirmation_with_open_projects(api: httpx.AsyncClient) -> None:
    cid = await make_client(api)
    project = await make_project(api, cid)
    r = await api.post(f"{BASE}/clients/{cid}/archive")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "confirmation_required")  # AC-CLI-04
    assert r.json()["error"]["details"][0]["open_projects"] == 1
    forced = await api.post(f"{BASE}/clients/{cid}/archive", params={"force": "true"})
    assert forced.status_code == 200 and forced.json()["archived_at"] is not None
    assert (await api.get(f"{BASE}/projects/{project['id']}")).json()["archived_at"] is None  # BR-16
    other = await make_client(api, "Quiet")
    assert (await api.post(f"{BASE}/clients/{other}/archive")).status_code == 200


async def test_project_history_collects_task_and_milestone_events(api: httpx.AsyncClient) -> None:
    project = await make_project(api)
    pid = project["id"]
    task = await make_task(api, project_id=pid)
    await set_status(api, task["id"], "in_progress")
    await api.post(f"{BASE}/projects/{pid}/milestones", json={"title": "M"})
    await api.post(f"{BASE}/projects/{pid}/notes", json={"body": "kickoff"})
    types = {a["entity_type"] for a in (await api.get(f"{BASE}/projects/{pid}/activities")).json()["items"]}
    assert {"project", "task", "milestone", "note"} <= types  # AC-PRJ-07


async def test_project_attachments_follow_upload_rules(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = await make_project(api)
    pdf = b"%PDF-1.7\n" + b"0" * 1000
    ok = await api.post(f"{BASE}/projects/{project['id']}/attachments", files={"file": ("spec.pdf", pdf)})
    assert ok.status_code == 201  # AC-PRJ-05
    exe = await api.post(
        f"{BASE}/projects/{project['id']}/attachments", files={"file": ("a.exe", b"MZ" + b"0" * 50)}
    )
    assert exe.status_code == 415
