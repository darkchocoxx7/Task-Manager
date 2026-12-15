from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.db.base import Base


pytestmark = pytest.mark.integration


def test_progress_covers_empty_incomplete_partial_rounding_and_complete(
    client: TestClient,
    create_project,
    create_task,
) -> None:
    empty = create_project(name="Empty project")
    assert empty["progress"] == 0

    project = create_project(name="Progress project")
    tasks = [create_task(project["id"], title=f"Task {index}") for index in range(8)]
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 0

    response = client.patch(f"/api/v1/tasks/{tasks[0]['id']}", json={"status": "completed"})
    assert response.status_code == 200
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 13

    for task in tasks[1:4]:
        assert client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"}).status_code == 200
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 50

    for task in tasks[4:]:
        assert client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"}).status_code == 200
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 100


def test_progress_changes_after_task_deletion_and_project_name_is_derived(
    client: TestClient,
    create_project,
    create_task,
) -> None:
    project = create_project(name="Original name")
    first = create_task(project["id"], title="First")
    second = create_task(project["id"], title="Second", status="completed")
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 50

    assert client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"name": "Renamed name"},
    ).status_code == 200
    assert client.get(f"/api/v1/tasks/{first['id']}").json()["project_name"] == "Renamed name"

    assert client.delete(f"/api/v1/tasks/{second['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{project['id']}").json()["progress"] == 0


def test_pagination_bounds_totals_and_empty_pages(client: TestClient, create_project) -> None:
    projects = [create_project(name=f"Project {index}") for index in range(3)]
    response = client.get("/api/v1/projects")
    assert response.status_code == 200
    assert response.json()["limit"] == 50
    assert response.json()["offset"] == 0
    assert response.json()["total"] == 3

    for limit in (1, 100):
        response = client.get(f"/api/v1/projects?limit={limit}&offset=0")
        assert response.status_code == 200
        assert response.json()["limit"] == limit
        assert response.json()["total"] == len(projects)

    response = client.get("/api/v1/projects?limit=2&offset=2")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    response = client.get("/api/v1/projects?limit=2&offset=3")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 3

    for query in ("limit=0", "limit=101", "offset=-1"):
        assert client.get(f"/api/v1/projects?{query}").status_code == 422


def test_ordering_is_deterministic_and_task_order_is_workspace_global(
    client: TestClient,
    create_project,
    create_task,
) -> None:
    first_project = create_project(name="First")
    second_project = create_project(name="Second")
    first_tasks = [create_task(first_project["id"], title=f"First {i}") for i in range(2)]
    second_tasks = [create_task(second_project["id"], title=f"Second {i}") for i in range(2)]

    all_orders = [task["sort_order"] for task in first_tasks + second_tasks]
    assert len(all_orders) == len(set(all_orders))
    first_page = client.get(f"/api/v1/projects/{first_project['id']}/tasks").json()["items"]
    second_page = client.get(f"/api/v1/projects/{second_project['id']}/tasks").json()["items"]
    assert [item["id"] for item in first_page] == [item["id"] for item in sorted(first_tasks, key=lambda item: item["sort_order"])]
    assert [item["id"] for item in second_page] == [item["id"] for item in sorted(second_tasks, key=lambda item: item["sort_order"])]
    assert {item["project_id"] for item in first_page} == {first_project["id"]}
    assert {item["project_id"] for item in second_page} == {second_project["id"]}


def test_matching_sort_orders_use_id_tie_breaker(
    client: TestClient,
    db_session,
    test_user_id,
) -> None:
    from app.models import Project

    projects = [
        Project(
            id=f"tie-project-{index}",
            owner_id=test_user_id,
            name=f"Tie project {index}",
            description="A valid project description.",
            status="planning",
            sort_order=10,
        )
        for index in (1, 2)
    ]
    db_session.add_all(projects)
    db_session.commit()
    response = client.get("/api/v1/projects?limit=100")
    assert response.status_code == 200
    tied = [item for item in response.json()["items"] if item["sort_order"] == 10]
    assert [item["id"] for item in tied] == sorted(item["id"] for item in tied)


def test_project_listing_uses_aggregate_queries_without_task_n_plus_one(
    client: TestClient,
    create_project,
    create_task,
    test_engine,
) -> None:
    first = create_project(name="Aggregate one")
    second = create_project(name="Aggregate two")
    create_task(first["id"])
    create_task(second["id"], status="completed")
    statements: list[str] = []

    def before_cursor_execute(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", before_cursor_execute)
    try:
        response = client.get("/api/v1/projects")
    finally:
        event.remove(test_engine, "before_cursor_execute", before_cursor_execute)
    assert response.status_code == 200
    # One bounded authentication lookup precedes the two aggregate workspace
    # queries; project listing itself remains free of task N+1 queries.
    assert len(statements) == 3
    assert all("SELECT" in statement.upper() for statement in statements)
