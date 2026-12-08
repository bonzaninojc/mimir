"""Live pipeline timing and controls.

Revision ID: 0007_live_pipeline
Revises: 0006_validation_delivery
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_live_pipeline"
down_revision = "0006_validation_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("executions", sa.Column("started_at", sa.DateTime(timezone=True)))
    op.add_column("executions", sa.Column("paused_at", sa.DateTime(timezone=True)))
    op.add_column(
        "executions", sa.Column("paused_seconds", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    op.drop_column("executions", "paused_seconds")
    op.drop_column("executions", "paused_at")
    op.drop_column("executions", "started_at")
