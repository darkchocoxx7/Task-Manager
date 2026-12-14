from typing import TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import Base


PROJECT_ORDER_LOCK_KEY = 721_901_001
TASK_ORDER_LOCK_KEY = 721_901_002

OrderableModel = TypeVar("OrderableModel", bound=Base)


def acquire_order_lock(session: Session, lock_key: int) -> None:
    """Acquire a transaction-scoped advisory lock until commit or rollback."""

    session.execute(select(func.pg_advisory_xact_lock(lock_key)))


def acquire_workspace_order_locks(session: Session) -> None:
    """Lock project then task ordering in the one order shared by imports."""

    acquire_order_lock(session, PROJECT_ORDER_LOCK_KEY)
    acquire_order_lock(session, TASK_ORDER_LOCK_KEY)


def allocate_next_sort_order(
    session: Session,
    model: type[OrderableModel],
    lock_key: int,
) -> int:
    """Allocate a global order value while holding a transaction-scoped lock."""

    acquire_order_lock(session, lock_key)
    maximum = session.scalar(select(func.max(model.sort_order)))
    return 0 if maximum is None else int(maximum) + 1
