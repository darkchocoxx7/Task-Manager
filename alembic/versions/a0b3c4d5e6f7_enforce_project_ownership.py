"""enforce mandatory project ownership

Revision ID: a0b3c4d5e6f7
Revises: 9f2a6c7d8e10
Create Date: 2026-12-15 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a0b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "9f2a6c7d8e10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    unowned_count = op.get_bind().execute(
        sa.text("SELECT count(*) FROM app.projects WHERE owner_id IS NULL")
    ).scalar_one()
    if unowned_count:
        raise RuntimeError(
            f"Refusing to enforce project ownership: {unowned_count} project(s) "
            "have no designated owner. Run the explicit legacy-owner workflow first."
        )
    op.alter_column("projects", "owner_id", nullable=False, schema="app")


def downgrade() -> None:
    op.alter_column("projects", "owner_id", nullable=True, schema="app")
