"""add authentication schema and nullable project ownership

Revision ID: 9f2a6c7d8e10
Revises: 5e5a51b25895
Create Date: 2026-12-15 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f2a6c7d8e10"
down_revision: Union[str, Sequence[str], None] = "5e5a51b25895"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("email_normalized", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=1024), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        schema="app",
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("octet_length(token_hash) = 32", name="ck_sessions_token_hash_length"),
        sa.CheckConstraint("created_at <= last_seen_at", name="ck_sessions_last_seen_at_after_creation"),
        sa.CheckConstraint("created_at < expires_at", name="ck_sessions_expires_at_after_creation"),
        sa.CheckConstraint("last_seen_at <= expires_at", name="ck_sessions_last_seen_at_before_expiry"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.users.id"],
            name="fk_sessions_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
        schema="app",
    )
    op.create_index(
        "ix_sessions_user_id_revoked_at",
        "sessions",
        ["user_id", "revoked_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_sessions_expires_at",
        "sessions",
        ["expires_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_sessions_revoked_at",
        "sessions",
        ["revoked_at"],
        unique=False,
        schema="app",
    )
    op.add_column(
        "projects",
        sa.Column("owner_id", sa.UUID(as_uuid=True), nullable=True),
        schema="app",
    )
    op.create_foreign_key(
        "fk_projects_owner_id_users",
        "projects",
        "users",
        ["owner_id"],
        ["id"],
        source_schema="app",
        referent_schema="app",
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_projects_owner_sort_order_id",
        "projects",
        ["owner_id", "sort_order", "id"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    bind = op.get_bind()
    nonempty = bind.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM app.users) "
            "OR EXISTS (SELECT 1 FROM app.sessions) "
            "OR EXISTS (SELECT 1 FROM app.projects WHERE owner_id IS NOT NULL)"
        )
    ).scalar_one()
    if nonempty:
        raise RuntimeError(
            "Refusing to downgrade authentication schema while users, sessions, "
            "or project ownership data exists."
        )

    op.drop_index("ix_projects_owner_sort_order_id", table_name="projects", schema="app")
    op.drop_constraint("fk_projects_owner_id_users", "projects", schema="app", type_="foreignkey")
    op.drop_column("projects", "owner_id", schema="app")
    # IF EXISTS keeps recovery safe if an interrupted development/test attempt
    # used an earlier copy of this revision before the cleanup index was added.
    op.execute(sa.text("DROP INDEX IF EXISTS app.ix_sessions_revoked_at"))
    op.drop_index("ix_sessions_expires_at", table_name="sessions", schema="app")
    op.drop_index("ix_sessions_user_id_revoked_at", table_name="sessions", schema="app")
    op.drop_table("sessions", schema="app")
    op.drop_table("users", schema="app")
