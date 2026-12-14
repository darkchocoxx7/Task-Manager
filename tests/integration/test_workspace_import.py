from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.db.session import DatabaseUnavailableError, get_db_session
from app.main import app
from app.models import Project, Task
from app.schemas.workspace import MAX_IMPORT_BODY_BYTES, MAX_IMPORT_PROJECTS, MAX_IMPORT_TASKS


pytestmark = pytest.mark.integration


def legacy_workspace() -> dict:
    return {
        "projects": [
            {
                "id": "legacy-project-a",
                "name": "Legacy Alpha",
                "description": "Imported alpha project description.",
                "progress": 99,
                "status": "On track",
            },
            {
                "id": "legacy-project-b",
                "name": "Legacy Beta",
                "description": "Imported beta project description.",
                "progress": 0,
                "status": "At risk",
            },
        ],
        "tasks": [
            {
                "id": "legacy-task-a",
                "title": "Imported alpha task",
                "description": "Imported task description.",
                "projectId": "legacy-project-a",
                "projectName": "Stale legacy name",
                "priority": "High",
                "status": "Completed",
                "dueDate": "2020-02-29",
            },
            {
                "id": "legacy-task-b",
                "title": "Imported beta task",
                "description": "Another imported task description.",
                "projectId": "legacy-project-b",
                "projectName": "Also stale",
                "priority": "Low",
                "status": "Todo",
                "dueDate": "2024-02-29",
            },
        ],
    }


def test_successful_import_preserves_ids_order_and_maps_values(client: TestClient) -> None:
    payload = legacy_workspace()
    response = client.post("/api/v1/workspace/import", json=payload)
    assert response.status_code == 201
    assert response.json() == {
        "result": "imported",
        "project_count": 2,
        "task_count": 2,
    }

    projects = client.get("/api/v1/projects?limit=100").json()["items"]
    assert [project["id"] for project in projects] == ["legacy-project-a", "legacy-project-b"]
    assert [project["sort_order"] for project in projects] == [0, 1]
    assert projects[0]["status"] == "on_track"
    assert projects[1]["status"] == "at_risk"
    assert projects[0]["progress"] == 100
    assert projects[1]["progress"] == 0

    tasks = client.get("/api/v1/projects/legacy-project-a/tasks?limit=100").json()["items"]
    assert tasks[0]["id"] == "legacy-task-a"
    assert tasks[0]["sort_order"] == 0
    assert tasks[0]["status"] == "completed"
    assert tasks[0]["priority"] == "high"
    assert tasks[0]["due_date"] == "2020-02-29"
    assert tasks[0]["project_name"] == "Legacy Alpha"

    beta_tasks = client.get("/api/v1/projects/legacy-project-b/tasks?limit=100").json()["items"]
    assert beta_tasks[0]["id"] == "legacy-task-b"
    assert beta_tasks[0]["sort_order"] == 1
    assert beta_tasks[0]["status"] == "todo"
    assert beta_tasks[0]["priority"] == "low"


def test_empty_workspace_is_allowed_when_database_is_empty(client: TestClient) -> None:
    response = client.post("/api/v1/workspace/import", json={"projects": [], "tasks": []})
    assert response.status_code == 201
    assert response.json() == {
        "result": "imported",
        "project_count": 0,
        "task_count": 0,
    }


def test_stale_derived_values_are_ignored_and_ordinary_crud_remains_usable(
    client: TestClient,
) -> None:
    payload = legacy_workspace()
    payload["projects"][0]["progress"] = 0
    payload["tasks"][0]["projectName"] = "Wrong name"
    assert client.post("/api/v1/workspace/import", json=payload).status_code == 201

    response = client.patch("/api/v1/projects/legacy-project-a", json={"name": "Renamed after import"})
    assert response.status_code == 200
    task = client.get("/api/v1/tasks/legacy-task-a").json()
    assert task["project_name"] == "Renamed after import"
    assert client.post(
        "/api/v1/projects/legacy-project-a/tasks",
        json={
            "title": "Post-import task",
            "description": "Created through the ordinary API.",
            "status": "todo",
            "priority": "medium",
            "due_date": "2024-03-01",
        },
    ).status_code == 201


def test_identical_retry_is_safe_and_does_not_change_timestamps(client: TestClient) -> None:
    payload = legacy_workspace()
    assert client.post("/api/v1/workspace/import", json=payload).status_code == 201
    before_project = client.get("/api/v1/projects/legacy-project-a").json()
    before_task = client.get("/api/v1/tasks/legacy-task-a").json()

    response = client.post("/api/v1/workspace/import", json=payload)
    assert response.status_code == 200
    assert response.json() == {
        "result": "already_imported",
        "project_count": 2,
        "task_count": 2,
    }
    after_project = client.get("/api/v1/projects/legacy-project-a").json()
    after_task = client.get("/api/v1/tasks/legacy-task-a").json()
    assert after_project["created_at"] == before_project["created_at"]
    assert after_project["updated_at"] == before_project["updated_at"]
    assert after_task["created_at"] == before_task["created_at"]
    assert after_task["updated_at"] == before_task["updated_at"]


def test_modified_or_nonempty_workspace_is_rejected(client: TestClient) -> None:
    payload = legacy_workspace()
    assert client.post("/api/v1/workspace/import", json=payload).status_code == 201
    modified = legacy_workspace()
    modified["projects"][0]["name"] = "Conflicting name"
    response = client.post("/api/v1/workspace/import", json=modified)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "WORKSPACE_IMPORT_CONFLICT"


@pytest.mark.parametrize(
    ("change", "field_code"),
    [
        (lambda p: p["projects"].append(p["projects"][0].copy()), "duplicate_id"),
        (lambda p: p["tasks"].append(p["tasks"][0].copy()), "duplicate_id"),
        (lambda p: p["tasks"].__setitem__(0, {**p["tasks"][0], "id": "legacy-project-a"}), "duplicate_id"),
        (lambda p: p["tasks"].__setitem__(0, {**p["tasks"][0], "projectId": "missing-project"}), "orphan_task"),
    ],
)
def test_relationship_validation_returns_actionable_errors(change, field_code, client: TestClient) -> None:
    payload = legacy_workspace()
    change(payload)
    response = client.post("/api/v1/workspace/import", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "IMPORT_VALIDATION_ERROR"
    assert field_code in {field["code"] for field in response.json()["detail"]["fields"]}


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update({"metadata": {"version": 2}}),
        lambda p: p["projects"][0].update({"extra": True}),
        lambda p: p["tasks"][0].update({"extra": True}),
        lambda p: p["projects"][0].update({"status": "on_track"}),
        lambda p: p["tasks"][0].update({"priority": "urgent"}),
        lambda p: p["tasks"][0].update({"dueDate": "2024-02-30"}),
        lambda p: p["projects"][0].update({"id": "not/a/route-safe-id"}),
        lambda p: p["projects"][0].update({"id": "i" * 256}),
        lambda p: p["projects"][0].update({"name": "n" * 201}),
        lambda p: p["projects"][0].update({"name": ""}),
    ],
)
def test_legacy_schema_validation_rejects_malformed_records(change, client: TestClient) -> None:
    payload = legacy_workspace()
    change(payload)
    response = client.post("/api/v1/workspace/import", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_payload_limits_are_enforced(client: TestClient) -> None:
    too_many_projects = legacy_workspace()
    too_many_projects["projects"] = [
        {
            "id": f"project-{index}",
            "name": "Project",
            "description": "Description",
            "progress": 0,
            "status": "Planning",
        }
        for index in range(MAX_IMPORT_PROJECTS + 1)
    ]
    assert client.post("/api/v1/workspace/import", json=too_many_projects).status_code == 422

    too_many_tasks = legacy_workspace()
    too_many_tasks["tasks"] = [
        {
            **too_many_tasks["tasks"][0],
            "id": f"task-{index}",
        }
        for index in range(MAX_IMPORT_TASKS + 1)
    ]
    assert client.post("/api/v1/workspace/import", json=too_many_tasks).status_code == 422

    response = client.post(
        "/api/v1/workspace/import",
        content=b"{}",
        headers={
            "content-type": "application/json",
            "content-length": str(MAX_IMPORT_BODY_BYTES + 1),
        },
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"


def test_import_is_atomic_when_insertion_fails(client: TestClient, test_engine) -> None:
    failed = False

    def fail_after_first_flush(session, _flush_context):
        nonlocal failed
        if not failed:
            failed = True
            raise RuntimeError("injected import failure")

    event.listen(Session, "after_flush", fail_after_first_flush)
    try:
        response = client.post("/api/v1/workspace/import", json=legacy_workspace())
    finally:
        event.remove(Session, "after_flush", fail_after_first_flush)
    assert response.status_code == 500
    with Session(test_engine) as session:
        assert session.scalar(select(Project.id)) is None
        assert session.scalar(select(Task.id)) is None


def test_concurrent_identical_imports_are_one_import_and_one_retry(session_factory) -> None:
    from app.services.workspace import import_workspace
    from app.schemas.workspace import WorkspaceImportRequest

    payload = WorkspaceImportRequest.model_validate(legacy_workspace())
    barrier = Barrier(2)

    def run_import() -> str:
        with session_factory() as session:
            barrier.wait(timeout=3)
            return import_workspace(session, payload).result

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = sorted(executor.map(lambda _: run_import(), range(2)))
    assert results == ["already_imported", "imported"]


def test_import_competes_with_ordinary_creation_without_partial_records(session_factory, test_engine) -> None:
    from app.schemas.projects import ProjectCreate
    from app.services.projects import create_project
    from app.services.workspace import import_workspace
    from app.schemas.workspace import WorkspaceImportRequest

    payload = WorkspaceImportRequest.model_validate(legacy_workspace())
    barrier = Barrier(2)

    def run_import() -> str:
        with session_factory() as session:
            barrier.wait(timeout=3)
            try:
                return import_workspace(session, payload).result
            except Exception as exc:
                if getattr(exc, "code", None) == "WORKSPACE_IMPORT_CONFLICT":
                    return "WORKSPACE_IMPORT_CONFLICT"
                raise

    def run_create() -> str:
        with session_factory() as session:
            barrier.wait(timeout=3)
            return create_project(
                session,
                ProjectCreate(
                    name="Concurrent ordinary project",
                    description="Created while import competes.",
                    status="planning",
                ),
            ).id

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda fn: fn(), (run_import, run_create)))
    assert results[0] in {"imported", "already_imported", "WORKSPACE_IMPORT_CONFLICT"}
    with Session(test_engine) as session:
        project_count = session.scalar(select(Project.id).limit(1))
        assert project_count is not None


def test_import_database_unavailability_is_safe(client: TestClient) -> None:
    def unavailable_session():
        raise DatabaseUnavailableError("database unavailable")
        yield  # pragma: no cover

    original = app.dependency_overrides.get(get_db_session)
    app.dependency_overrides[get_db_session] = unavailable_session
    try:
        response = client.post("/api/v1/workspace/import", json=legacy_workspace())
    finally:
        if original is None:
            app.dependency_overrides.pop(get_db_session, None)
        else:
            app.dependency_overrides[get_db_session] = original
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "DATABASE_UNAVAILABLE"
    assert "password" not in response.text.lower()
