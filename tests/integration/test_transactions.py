from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.models import Project


pytestmark = pytest.mark.integration


def test_successful_mutation_persists_after_request_completion(
    client: TestClient,
    create_project,
    test_engine,
) -> None:
    project = create_project()
    with Session(test_engine) as session:
        stored = session.get(Project, project["id"])
    assert stored is not None
    assert stored.name == project["name"]


def test_failure_after_flush_rolls_back_insert(client: TestClient, project_payload, test_engine) -> None:
    from app.services import projects as project_service

    original = project_service._project_summary_statement

    def fail_after_flush(project_id=None):
        if project_id is not None:
            raise RuntimeError("injected post-flush failure")
        return original(project_id)

    with patch.object(project_service, "_project_summary_statement", side_effect=fail_after_flush):
        response = client.post("/api/v1/projects", json=project_payload)
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    with Session(test_engine) as session:
        assert session.scalar(select(Project.id)) is None


def test_before_commit_failure_does_not_return_success_or_leave_rows(
    client: TestClient,
    project_payload,
    test_engine,
) -> None:
    def fail_before_commit(_session):
        raise RuntimeError("injected commit failure")

    event.listen(Session, "before_commit", fail_before_commit, once=True)
    try:
        response = client.post("/api/v1/projects", json=project_payload)
    finally:
        event.remove(Session, "before_commit", fail_before_commit)
    assert response.status_code == 500
    with Session(test_engine) as session:
        assert session.scalar(select(Project.id)) is None

    follow_up = client.post("/api/v1/projects", json=project_payload)
    assert follow_up.status_code == 201


def test_project_delete_uses_database_cascade_and_preserves_unrelated_data(
    client: TestClient,
    create_project,
    create_task,
) -> None:
    deleted_project = create_project(name="Deleted")
    preserved_project = create_project(name="Preserved")
    deleted_task = create_task(deleted_project["id"])
    preserved_task = create_task(preserved_project["id"])

    assert client.delete(f"/api/v1/projects/{deleted_project['id']}").status_code == 204
    assert client.get(f"/api/v1/tasks/{deleted_task['id']}").status_code == 404
    assert client.get(f"/api/v1/projects/{preserved_project['id']}").status_code == 200
    assert client.get(f"/api/v1/tasks/{preserved_task['id']}").status_code == 200
