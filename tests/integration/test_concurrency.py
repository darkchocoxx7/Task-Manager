from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import text

from app.schemas.projects import ProjectCreate
from app.schemas.tasks import TaskCreate
from app.services.projects import create_project
from app.services.tasks import create_task


pytestmark = [pytest.mark.integration, pytest.mark.concurrency]


def test_concurrent_project_order_allocation_uses_distinct_values(session_factory, test_user_id) -> None:
    def create(index: int) -> int:
        with session_factory() as session:
            project = create_project(
                session,
                ProjectCreate(
                    name=f"Concurrent project {index}",
                    description="A concurrent project description.",
                    status="planning",
                ),
                test_user_id,
            )
            return project.sort_order

    with ThreadPoolExecutor(max_workers=6) as executor:
        orders = list(executor.map(create, range(6)))
    assert len(set(orders)) == 6


def test_concurrent_task_order_allocation_is_workspace_global(session_factory, test_user_id) -> None:
    from app.models import Project

    with session_factory() as session:
        first = Project(owner_id=test_user_id, name="First concurrent", description="A concurrent project description.", status="planning", sort_order=0)
        second = Project(owner_id=test_user_id, name="Second concurrent", description="A concurrent project description.", status="planning", sort_order=1)
        session.add_all([first, second])
        session.commit()
        first_id, second_id = first.id, second.id

    def create(index: int) -> int:
        project_id = first_id if index % 2 == 0 else second_id
        with session_factory() as session:
            task = create_task(
                session,
                project_id,
                TaskCreate(
                    title=f"Concurrent task {index}",
                    description="A concurrent task.",
                    status="todo",
                    priority="medium",
                    due_date="2024-02-29",
                ),
                test_user_id,
            )
            return task.sort_order

    with ThreadPoolExecutor(max_workers=8) as executor:
        orders = list(executor.map(create, range(8)))
    assert len(set(orders)) == 8


def test_ordering_lock_is_held_until_commit_and_released_on_rollback(session_factory) -> None:
    key = 721901001
    first = session_factory()
    second = session_factory()
    first.begin()
    second.begin()
    first.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
    attempted = Event()
    completed = Event()

    def wait_for_lock() -> None:
        attempted.set()
        second.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
        completed.set()

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(wait_for_lock)
            assert attempted.wait(timeout=2)
            assert not completed.wait(timeout=0.25)
            first.commit()
            assert completed.wait(timeout=2)
            future.result(timeout=2)
        # The second transaction acquired the lock before the worker returned;
        # end it before asking the first session to acquire the same key again.
        second.rollback()

        first.begin()
        first.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
        attempted.clear()
        completed.clear()
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(wait_for_lock)
            assert attempted.wait(timeout=2)
            assert not completed.wait(timeout=0.25)
            first.rollback()
            assert completed.wait(timeout=2)
            future.result(timeout=2)
    finally:
        first.close()
        second.rollback()
        second.close()
