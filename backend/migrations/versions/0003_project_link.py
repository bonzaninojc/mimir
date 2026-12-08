"""Associate an Azure connection with one local project for planning context."""

import sqlalchemy as sa
from alembic import op

revision = "0003_project_link"
down_revision = "0002_integrations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("integration_config", sa.Column("local_project_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_integration_local_project",
        "integration_config",
        "projects",
        ["local_project_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_integration_config_local_project_id", "integration_config", ["local_project_id"]
    )


def downgrade():
    op.drop_index("ix_integration_config_local_project_id", "integration_config")
    op.drop_constraint("fk_integration_local_project", "integration_config", type_="foreignkey")
    op.drop_column("integration_config", "local_project_id")
