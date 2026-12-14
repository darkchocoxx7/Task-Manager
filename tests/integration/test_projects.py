from __future__ import annotations

import re
from datetime import datetime

import pytest
from fastapi.testclient import TestClient


pytestmark = pytest.mark.integration


def test_project_crud_and_collection_contract(client: TestClient, create_project) -> None:
    project = create_project(name="  Trimmed project  ", description="  A trimmed project description.  ")

    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
        project["id"],
    )
    assert project["name"] == "Trimmed project"
    assert project["description"] == "A trimmed project description."
    assert project["progress"] == 0
    assert set(project) == {
        "id",
        "name",
        "description",
        "status",
        "progress",
        "sort_order",
        "created_at",
        "updated_at",
    }
    created_at = datetime.fromisoformat(project["created_at"])
    updated_at = datetime.fromisoformat(project["updated_at"])
    assert created_at.tzinfo is not None
    assert updated_at.tzinfo is not None
    assert updated_at >= created_at

    response = client.get(f"/api/v1/projects/{project['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == project["id"]

    response = client.get("/api/v1/projects")
    assert response.status_code == 200
    assert response.json()["items"][0]["id"] == project["id"]
    assert response.json()["total"] == 1

    response = client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"name": "Updated project"},
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Updated project"
    assert updated["description"] == project["description"]
    assert updated["status"] == project["status"]
    assert datetime.fromisoformat(updated["updated_at"]).tzinfo is not None

    response = client.delete(f"/api/v1/projects/{project['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/api/v1/projects/{project['id']}").status_code == 404


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "x"),
        ("name", "n" * 201),
        ("description", "short"),
        ("description", "d" * 5001),
    ],
)
def test_project_length_validation(client: TestClient, project_payload, field: str, value: str) -> None:
    response = client.post("/api/v1/projects", json={**project_payload, field: value})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_project_required_unknown_and_client_controlled_fields_are_rejected(
    client: TestClient,
    project_payload,
) -> None:
    for payload in (
        {"name": "Only name"},
        {**project_payload, "unknown": "value"},
        {**project_payload, "id": "client-id"},
        {**project_payload, "created_at": "2024-01-01T00:00:00Z"},
        {**project_payload, "sort_order": 10},
        {**project_payload, "progress": 100},
    ):
        response = client.post("/api/v1/projects", json=payload)
        assert response.status_code == 422


def test_project_invalid_status_empty_patch_and_explicit_null_are_rejected(
    client: TestClient,
    create_project,
    project_payload,
) -> None:
    project = create_project()
    cases = (
        {**project_payload, "status": "invalid"},
        {**project_payload, "status": None},
    )
    for payload in cases:
        assert client.post("/api/v1/projects", json=payload).status_code == 422

    response = client.patch(f"/api/v1/projects/{project['id']}", json={})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "EMPTY_UPDATE"
    assert client.patch(f"/api/v1/projects/{project['id']}", json={"name": None}).status_code == 422


def test_missing_project_has_stable_error(client: TestClient) -> None:
    response = client.get("/api/v1/projects/not-a-project")
    assert response.status_code == 404
    assert response.json() == {
        "detail": {"code": "PROJECT_NOT_FOUND", "message": "Project was not found."}
    }
