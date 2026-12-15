from __future__ import annotations

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

from app.models import Project, Task


pytestmark = pytest.mark.integration


def valid_project(owner_id, project_id: str = "integrity-project") -> dict[str, object]:
    return {
        "id": project_id,
        "owner_id": owner_id,
        "name": "Integrity project",
        "description": "A valid project description.",
        "status": "planning",
        "sort_order": 0,
    }


def valid_task(task_id: str = "integrity-task", project_id: str = "integrity-project") -> dict[str, object]:
    return {
        "id": task_id,
        "project_id": project_id,
        "title": "Integrity task",
        "description": "A valid task.",
        "status": "todo",
        "priority": "medium",
        "due_date": "2024-02-29",
        "sort_order": 0,
    }


@pytest.mark.parametrize(
    "values",
    [
        {"status": "invalid"},
        {"sort_order": -1},
        {"status": None},
    ],
)
def test_project_database_constraints_reject_invalid_values(db_session, test_user_id, values) -> None:
    payload = {**valid_project(test_user_id), **values}
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(insert(Project).values(**payload))
            db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize(
    "values",
    [
        {"status": "invalid"},
        {"priority": "urgent"},
        {"sort_order": -1},
        {"project_id": "missing-project"},
        {"title": None},
    ],
)
def test_task_database_constraints_reject_invalid_values(db_session, test_user_id, values) -> None:
    db_session.execute(insert(Project).values(**valid_project(test_user_id)))
    db_session.commit()
    payload = {**valid_task(), **values}
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(insert(Task).values(**payload))
            db_session.flush()
    db_session.rollback()


def test_duplicate_primary_keys_are_rejected(db_session, test_user_id) -> None:
    db_session.execute(insert(Project).values(**valid_project(test_user_id)))
    db_session.commit()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(insert(Project).values(**valid_project(test_user_id)))
            db_session.flush()
    db_session.rollback()
