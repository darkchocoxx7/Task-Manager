from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


pytestmark = pytest.mark.integration


def test_task_crud_and_project_relationship(client: TestClient, create_project, create_task) -> None:
    project = create_project()
    task = create_task(project["id"], title="  Trimmed task  ", description="  A trimmed task.  ")

    assert task["project_id"] == project["id"]
    assert task["project_name"] == project["name"]
    assert task["title"] == "Trimmed task"
    assert task["description"] == "A trimmed task."
    assert task["due_date"] == "2024-02-29"

    response = client.get(f"/api/v1/tasks/{task['id']}")
    assert response.status_code == 200
    assert response.json()["project_id"] == project["id"]

    response = client.get(f"/api/v1/projects/{project['id']}/tasks")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == task["id"]

    response = client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"status": "in_progress", "priority": "high"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert response.json()["priority"] == "high"
    assert response.json()["title"] == task["title"]

    response = client.delete(f"/api/v1/tasks/{task['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 404


def test_task_collection_for_existing_empty_project_and_missing_project(
    client: TestClient,
    create_project,
) -> None:
    project = create_project()
    response = client.get(f"/api/v1/projects/{project['id']}/tasks")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 50, "offset": 0}

    response = client.get("/api/v1/projects/not-a-project/tasks")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PROJECT_NOT_FOUND"


def test_task_cannot_change_project_membership(client: TestClient, create_project, create_task) -> None:
    first = create_project(name="First project")
    second = create_project(name="Second project")
    task = create_task(first["id"])

    response = client.patch(f"/api/v1/tasks/{task['id']}", json={"project_id": second["id"]})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"
    assert client.get(f"/api/v1/tasks/{task['id']}").json()["project_id"] == first["id"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "x"),
        ("title", "t" * 201),
        ("description", "nope"),
        ("description", "d" * 5001),
        ("status", "invalid"),
        ("priority", "urgent"),
        ("due_date", "2023-02-29"),
        ("due_date", "2024/02/29"),
        ("due_date", "2024-02-30"),
    ],
)
def test_task_validation(client: TestClient, create_project, task_payload, field: str, value: str) -> None:
    project = create_project()
    response = client.post(
        f"/api/v1/projects/{project['id']}/tasks",
        json={**task_payload, field: value},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_task_required_unknown_controlled_fields_and_patch_nulls(
    client: TestClient,
    create_project,
    create_task,
    task_payload,
) -> None:
    project = create_project()
    for payload in (
        {**task_payload, "id": "client-id"},
        {**task_payload, "project_name": "client project"},
        {**task_payload, "sort_order": 10},
        {**task_payload, "created_at": "2024-01-01T00:00:00Z"},
        {**task_payload, "unknown": "value"},
        {key: value for key, value in task_payload.items() if key != "due_date"},
    ):
        assert client.post(f"/api/v1/projects/{project['id']}/tasks", json=payload).status_code == 422

    task = create_task(project["id"])
    assert client.patch(f"/api/v1/tasks/{task['id']}", json={}).status_code == 422
    assert client.patch(f"/api/v1/tasks/{task['id']}", json={"title": None}).status_code == 422
    assert client.patch(f"/api/v1/tasks/{task['id']}", json={"due_date": None}).status_code == 422


def test_overdue_and_leap_year_dates_are_supported(client: TestClient, create_project, create_task) -> None:
    project = create_project()
    task = create_task(project["id"], due_date="2020-02-29")
    assert task["due_date"] == "2020-02-29"


def test_missing_task_has_stable_error(client: TestClient) -> None:
    response = client.get("/api/v1/tasks/not-a-task")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "TASK_NOT_FOUND"
