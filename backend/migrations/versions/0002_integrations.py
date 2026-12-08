"""Encrypted integration settings, Azure cards, plans and notification outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0002_integrations"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def identity():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade():
    op.create_table(
        "integration_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization", sa.String(120), nullable=False),
        sa.Column("azure_project", sa.String(120), nullable=False),
        sa.Column("azure_pat_encrypted", sa.Text(), nullable=False),
        sa.Column("telegram_token_encrypted", sa.Text(), nullable=False),
        sa.Column("telegram_chat_id", sa.String(40), nullable=False),
        sa.Column("ollama_base_url", sa.String(255), nullable=False),
        sa.Column("planner_model", sa.String(255), nullable=False),
        sa.Column("auto_sync", sa.Boolean(), nullable=False),
        sa.Column("sync_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("initial_sync_done", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "work_items",
        *identity(),
        sa.Column("external_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("acceptance_criteria", sa.Text(), nullable=False),
        sa.Column("state", sa.String(120), nullable=False),
        sa.Column("item_type", sa.String(120), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.Column("iteration", sa.String(500), nullable=False),
        sa.Column("assigned_to", sa.String(255), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("relations", sa.JSON(), nullable=False),
    )
    op.create_index("ix_work_items_external_id", "work_items", ["external_id"])
    op.create_table(
        "work_item_snapshots",
        *identity(),
        sa.Column(
            "work_item_id",
            sa.Uuid(),
            sa.ForeignKey("work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.UniqueConstraint("work_item_id", "revision", name="uq_snapshot_item_revision"),
    )
    op.create_index("ix_work_item_snapshots_work_item_id", "work_item_snapshots", ["work_item_id"])
    op.create_table(
        "plan_proposals",
        *identity(),
        sa.Column(
            "work_item_id",
            sa.Uuid(),
            sa.ForeignKey("work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_plan_proposals_work_item_id", "plan_proposals", ["work_item_id"])
    op.create_table(
        "notification_outbox",
        *identity(),
        sa.Column("dedupe_key", sa.String(255), nullable=False, unique=True),
        sa.Column("kind", sa.String(80), nullable=False),
        sa.Column("message", sa.String(4000), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.String(120), nullable=False),
    )


def downgrade():
    op.drop_table("notification_outbox")
    op.drop_table("plan_proposals")
    op.drop_table("work_item_snapshots")
    op.drop_table("work_items")
    op.drop_table("integration_config")
