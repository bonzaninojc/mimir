"""Local source references and durable execution preparation."""

import sqlalchemy as sa
from alembic import op

revision = "0005_memory_execution"
down_revision = "0004_agents_refinement"
branch_labels = None
depends_on = None


def identity():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade():
    op.add_column(
        "repositories",
        sa.Column("source_subpath", sa.String(255), nullable=False, server_default=""),
    )
    op.create_table(
        "memory_sources",
        *identity(),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("path", sa.String(1000), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("language", sa.String(40), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("repository_id", "path", name="uq_memory_repository_path"),
    )
    op.create_index("ix_memory_sources_repository_id", "memory_sources", ["repository_id"])
    op.create_table(
        "executions",
        *identity(),
        sa.Column(
            "plan_id",
            sa.Uuid(),
            sa.ForeignKey("plan_proposals.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "work_item_id",
            sa.Uuid(),
            sa.ForeignKey("work_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("blocked_reason", sa.String(500), nullable=False),
        sa.Column("checkpoint", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_executions_plan_id", "executions", ["plan_id"])
    op.create_index("ix_executions_work_item_id", "executions", ["work_item_id"])
    op.create_table(
        "execution_events",
        *identity(),
        sa.Column(
            "execution_id",
            sa.Uuid(),
            sa.ForeignKey("executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_execution_events_execution_id", "execution_events", ["execution_id"])


def downgrade():
    op.drop_table("execution_events")
    op.drop_table("executions")
    op.drop_table("memory_sources")
    op.drop_column("repositories", "source_subpath")
