"""Gate evidence, independent review and human completion decision."""

import sqlalchemy as sa
from alembic import op

revision = "0006_validation_delivery"
down_revision = "0005_memory_execution"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "executions", sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("executions", sa.Column("diff", sa.Text(), nullable=False, server_default=""))
    op.add_column(
        "executions", sa.Column("diff_sha256", sa.String(64), nullable=False, server_default="")
    )
    op.add_column(
        "executions", sa.Column("review_verdict", sa.String(40), nullable=False, server_default="")
    )
    op.add_column(
        "executions", sa.Column("review_summary", sa.Text(), nullable=False, server_default="")
    )
    op.add_column(
        "executions", sa.Column("review_findings", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column("executions", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "gate_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "execution_id",
            sa.Uuid(),
            sa.ForeignKey("executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("repository", sa.String(120), nullable=False),
        sa.Column("gate", sa.String(40), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("log", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "execution_id", "attempt", "repository", "gate", name="uq_gate_execution_attempt_name"
        ),
    )
    op.create_index("ix_gate_evidence_execution_id", "gate_evidence", ["execution_id"])


def downgrade():
    op.drop_table("gate_evidence")
    for name in (
        "approved_at",
        "review_findings",
        "review_summary",
        "review_verdict",
        "diff_sha256",
        "diff",
        "attempt_count",
    ):
        op.drop_column("executions", name)
