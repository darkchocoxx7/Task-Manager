from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.user import User


def _task_order():
    from app.models.task import Task

    return Task.sort_order, Task.id


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('on_track', 'at_risk', 'planning')",
            name="ck_projects_status_allowed",
        ),
        CheckConstraint(
            "sort_order >= 0",
            name="ck_projects_sort_order_nonnegative",
        ),
        Index("ix_projects_sort_order_id", "sort_order", "id"),
        Index("ix_projects_status_sort_order_id", "status", "sort_order", "id"),
        Index("ix_projects_owner_sort_order_id", "owner_id", "sort_order", "id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("app.users.id", ondelete="RESTRICT", name="fk_projects_owner_id_users"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    sort_order: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    tasks: Mapped[list["Task"]] = relationship(
        "Task",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise_on_sql",
        order_by=_task_order,
    )
    owner: Mapped["User"] = relationship(
        "User",
        back_populates="projects",
        lazy="raise_on_sql",
    )
