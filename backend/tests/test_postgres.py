"""Run only against an explicitly provided disposable PostgreSQL database."""

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.skipif(
    not os.getenv("MIMIR_TEST_POSTGRES_URL"), reason="Disposable PostgreSQL not configured"
)
async def test_migration_and_vector():
    url = os.environ["MIMIR_TEST_POSTGRES_URL"]
    env = {**os.environ, "MIMIR_DATABASE_URL": url}
    subprocess.run(
        ["alembic", "upgrade", "head"], cwd=Path(__file__).parents[1], env=env, check=True
    )
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            assert (
                await connection.scalar(text("SELECT version_num FROM alembic_version"))
                == "0006_validation_delivery"
            )
            assert (
                await connection.scalar(text("SELECT '[1,2,3]'::vector <-> '[1,2,3]'::vector")) == 0
            )
            tables = (
                (
                    await connection.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
                    )
                )
                .scalars()
                .all()
            )
            assert {
                "projects",
                "repositories",
                "audit_events",
                "integration_config",
                "work_items",
                "plan_proposals",
                "notification_outbox",
                "agent_definitions",
                "refinement_proposals",
                "memory_sources",
                "executions",
                "execution_events",
                "gate_evidence",
            }.issubset(tables)
    finally:
        await engine.dispose()
