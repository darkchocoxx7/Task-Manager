from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_db_session
from app.main import app


pytestmark = pytest.mark.integration
ORIGIN = "http://localhost:3000"
PASSWORD = "a synthetic authorization password"


def project_payload(name: str = "Owned project") -> dict[str, str]:
    return {
        "name": name,
        "description": "A valid authorization project description.",
        "status": "planning",
    }


def task_payload(title: str = "Owned task") -> dict[str, str]:
    return {
        "title": title,
        "description": "A valid authorization task.",
        "status": "todo",
        "priority": "medium",
        "due_date": "2024-02-29",
    }


def legacy_payload() -> dict[str, list[dict[str, object]]]:
    return {
        "projects": [
            {
                "id": "same-source-project",
                "name": "Imported project",
                "description": "Imported project description.",
                "progress": 0,
                "status": "Planning",
            }
        ],
        "tasks": [
            {
                "id": "same-source-task",
                "title": "Imported task",
                "description": "Imported task description.",
                "projectId": "same-source-project",
                "projectName": "Ignored source name",
                "priority": "Medium",
                "status": "Todo",
                "dueDate": "2024-02-29",
            }
        ],
    }


def _install_session_override(session_factory: sessionmaker[Session]):
    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    original = app.dependency_overrides.get(get_db_session)
    app.dependency_overrides[get_db_session] = override_session
    return original


def _restore_session_override(original) -> None:
    if original is None:
        app.dependency_overrides.pop(get_db_session, None)
    else:
        app.dependency_overrides[get_db_session] = original


@contextmanager
def _new_authenticated_client(session_factory: sessionmaker[Session]):
    original = _install_session_override(session_factory)
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            email = f"authorization-{uuid4()}@example.com"
            registration = test_client.post(
                "/api/v1/auth/register",
                headers={"Origin": ORIGIN},
                json={"email": email, "password": PASSWORD},
            )
            assert registration.status_code == 200, registration.text
            login = test_client.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={"email": email, "password": PASSWORD},
            )
            assert login.status_code == 200, login.text
            csrf = test_client.get("/api/v1/auth/csrf")
            assert csrf.status_code == 200, csrf.text
            test_client.headers.update(
                {"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]}
            )
            yield test_client
    finally:
        _restore_session_override(original)


@pytest.fixture
def second_client(session_factory: sessionmaker[Session]):
    with _new_authenticated_client(session_factory) as test_client:
        yield test_client


@pytest.fixture
def unauthenticated_client(session_factory: sessionmaker[Session]):
    original = _install_session_override(session_factory)
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        _restore_session_override(original)


def test_every_private_endpoint_requires_authentication(
    unauthenticated_client: TestClient,
) -> None:
    private_requests = [
        ("get", "/api/v1/projects"),
        ("post", "/api/v1/projects", project_payload()),
        ("get", "/api/v1/projects/missing-project"),
        ("patch", "/api/v1/projects/missing-project", {"name": "Updated"}),
        ("delete", "/api/v1/projects/missing-project"),
        ("get", "/api/v1/projects/missing-project/tasks"),
        ("post", "/api/v1/projects/missing-project/tasks", task_payload()),
        ("get", "/api/v1/tasks/missing-task"),
        ("patch", "/api/v1/tasks/missing-task", {"title": "Updated"}),
        ("delete", "/api/v1/tasks/missing-task"),
        ("post", "/api/v1/workspace/import", legacy_payload()),
    ]
    for method, path, *body in private_requests:
        if body:
            response = getattr(unauthenticated_client, method)(path, json=body[0])
        else:
            response = getattr(unauthenticated_client, method)(path)
        assert response.status_code == 401, (method, path, response.text)

    assert unauthenticated_client.get("/health").status_code == 200
    assert unauthenticated_client.get("/health/database").status_code == 200


def test_project_and_task_resources_are_isolated_between_accounts(
    client: TestClient,
    second_client: TestClient,
) -> None:
    project = client.post("/api/v1/projects", json=project_payload("Account A project")).json()
    task = client.post(
        f"/api/v1/projects/{project['id']}/tasks",
        json=task_payload("Account A task"),
    ).json()

    assert second_client.get("/api/v1/projects").json() == {
        "items": [],
        "total": 0,
        "limit": 50,
        "offset": 0,
    }
    foreign_requests = [
        second_client.get(f"/api/v1/projects/{project['id']}"),
        second_client.patch(f"/api/v1/projects/{project['id']}", json={"name": "Stolen"}),
        second_client.delete(f"/api/v1/projects/{project['id']}"),
        second_client.get(f"/api/v1/projects/{project['id']}/tasks"),
        second_client.post(
            f"/api/v1/projects/{project['id']}/tasks",
            json=task_payload("Foreign task"),
        ),
        second_client.get(f"/api/v1/tasks/{task['id']}"),
        second_client.patch(f"/api/v1/tasks/{task['id']}", json={"title": "Stolen"}),
        second_client.delete(f"/api/v1/tasks/{task['id']}"),
    ]
    assert all(response.status_code == 404 for response in foreign_requests)

    own_project = second_client.post("/api/v1/projects", json=project_payload("Account B project"))
    assert own_project.status_code == 201
    assert second_client.get("/api/v1/projects").json()["total"] == 1
    assert client.get("/api/v1/projects").json()["total"] == 1
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 200


def test_csrf_and_origin_protect_every_workspace_mutation(
    client: TestClient,
    second_client: TestClient,
) -> None:
    missing_header = client.headers.pop("X-CSRF-Token")
    try:
        response = client.post("/api/v1/projects", json=project_payload())
    finally:
        client.headers["X-CSRF-Token"] = missing_header
    assert response.status_code == 403
    assert client.get("/api/v1/projects").json()["total"] == 0

    invalid_token = client.post(
        "/api/v1/projects",
        headers={"X-CSRF-Token": "invalid"},
        json=project_payload(),
    )
    assert invalid_token.status_code == 403

    cross_session_token = second_client.headers["X-CSRF-Token"]
    cross_session = client.post(
        "/api/v1/projects",
        headers={"X-CSRF-Token": cross_session_token},
        json=project_payload(),
    )
    assert cross_session.status_code == 403

    untrusted_origin = client.post(
        "/api/v1/projects",
        headers={"Origin": "https://untrusted.example", "X-CSRF-Token": client.headers["X-CSRF-Token"]},
        json=project_payload(),
    )
    assert untrusted_origin.status_code == 403
    assert client.get("/api/v1/projects").json()["total"] == 0

    valid = client.post("/api/v1/projects", json=project_payload())
    assert valid.status_code == 201


def test_client_controlled_ownership_fields_are_rejected(
    client: TestClient,
) -> None:
    assert client.post(
        "/api/v1/projects",
        json={**project_payload(), "owner_id": str(uuid4())},
    ).status_code == 422
    assert client.post(
        "/api/v1/projects",
        json={**project_payload(), "user_id": str(uuid4())},
    ).status_code == 422

    project = client.post("/api/v1/projects", json=project_payload()).json()
    assert client.post(
        f"/api/v1/projects/{project['id']}/tasks",
        json={**task_payload(), "owner_id": str(uuid4())},
    ).status_code == 422
    assert client.post(
        "/api/v1/workspace/import",
        json={**legacy_payload(), "owner_id": str(uuid4())},
    ).status_code == 422


def test_import_is_account_scoped_and_remaps_source_ids(
    client: TestClient,
    second_client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    other_project = second_client.post(
        "/api/v1/projects", json=project_payload("Other account project")
    ).json()
    payload = legacy_payload()

    imported = client.post("/api/v1/workspace/import", json=payload)
    assert imported.status_code == 201
    projects_a = client.get("/api/v1/projects").json()["items"]
    assert len(projects_a) == 1
    assert projects_a[0]["id"] != "same-source-project"
    tasks_a = client.get(f"/api/v1/projects/{projects_a[0]['id']}/tasks").json()["items"]
    assert len(tasks_a) == 1
    assert tasks_a[0]["id"] != "same-source-task"
    assert tasks_a[0]["project_id"] == projects_a[0]["id"]

    assert second_client.get("/api/v1/projects").json()["items"][0]["id"] == other_project["id"]

    with _new_authenticated_client(session_factory) as third_client:
        repeated_source_ids = third_client.post("/api/v1/workspace/import", json=payload)
        assert repeated_source_ids.status_code == 201
        projects_c = third_client.get("/api/v1/projects").json()["items"]
        assert projects_c[0]["id"] not in {projects_a[0]["id"], other_project["id"]}
        assert third_client.post("/api/v1/workspace/import", json=payload).status_code == 409


def test_failed_or_nonempty_import_does_not_change_owned_workspace(client: TestClient) -> None:
    invalid = legacy_payload()
    invalid["tasks"][0]["projectId"] = "missing-source-project"
    response = client.post("/api/v1/workspace/import", json=invalid)
    assert response.status_code == 422
    assert client.get("/api/v1/projects").json()["total"] == 0

    assert client.post("/api/v1/workspace/import", json=legacy_payload()).status_code == 201
    before = client.get("/api/v1/projects").json()
    conflict = client.post("/api/v1/workspace/import", json=legacy_payload())
    assert conflict.status_code == 409
    assert client.get("/api/v1/projects").json() == before
