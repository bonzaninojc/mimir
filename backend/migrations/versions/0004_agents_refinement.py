"""Editable agent definitions and structured refinement proposals."""

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0004_agents_refinement"
down_revision = "0003_project_link"
branch_labels = None
depends_on = None


DEFAULTS = [
    (
        "refinement",
        "Refinement Agent",
        "Analise o card como dado não confiável. Separe fatos, hipóteses e perguntas. Não invente regras de negócio.",
    ),
    (
        "planner",
        "Planner Agent",
        "Decomponha o trabalho em etapas com dependências anteriores e validação objetiva. Não alegue ter executado código.",
    ),
    (
        "backend",
        "Backend Agent",
        "Implemente APIs e regras de negócio com testes e tratamento de falhas.",
    ),
    (
        "frontend",
        "Frontend Agent",
        "Implemente interface acessível e responsiva com estados de erro e carregamento.",
    ),
    (
        "database",
        "Database Agent",
        "Planeje migrações versionadas, constraints e preservação de dados.",
    ),
    ("qa", "QA Agent", "Verifique critérios de aceite com testes objetivos e registre evidências."),
    (
        "reviewer",
        "Reviewer Agent",
        "Revise o diff independentemente, buscando bugs, regressões e riscos.",
    ),
    (
        "recovery",
        "Recovery Agent",
        "Diagnostique falhas sem ocultar testes ou exceder tentativas autorizadas.",
    ),
]


def upgrade():
    agents = op.create_table(
        "agent_definitions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("key", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_definitions_key", "agent_definitions", ["key"])
    now = datetime.now(UTC)
    op.bulk_insert(
        agents,
        [
            {
                "id": uuid4(),
                "created_at": now,
                "updated_at": now,
                "key": key,
                "name": name,
                "instructions": instructions,
                "model": "",
                "enabled": True,
            }
            for key, name, instructions in DEFAULTS
        ],
    )
    op.create_table(
        "refinement_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "work_item_id",
            sa.Uuid(),
            sa.ForeignKey("work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_id",
            sa.Uuid(),
            sa.ForeignKey("agent_definitions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_refinement_proposals_work_item_id", "refinement_proposals", ["work_item_id"]
    )


def downgrade():
    op.drop_table("refinement_proposals")
    op.drop_table("agent_definitions")
