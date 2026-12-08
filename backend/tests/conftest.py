from unittest.mock import AsyncMock

import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mimir.config import Settings
from mimir.main import create_app
from mimir.models import AgentDefinition, Base

TOKEN = "test-token-" + "x" * 32


@pytest_asyncio.fixture
async def client(tmp_path):
    settings = Settings(
        api_token=SecretStr(TOKEN), encryption_key=SecretStr(Fernet.generate_key().decode())
    )
    app = create_app(settings)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app.state.test_settings = settings
    app.state.redis = AsyncMock()
    app.state.redis.set.return_value = True
    app.state.engine = engine
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with app.state.sessions() as db:
        db.add_all(
            [
                AgentDefinition(
                    key="planner",
                    name="Planner Agent",
                    instructions="Planeje com validação objetiva.",
                    model="",
                    enabled=True,
                ),
                AgentDefinition(
                    key="refinement",
                    name="Refinement Agent",
                    instructions="Refine separando fatos e hipóteses.",
                    model="",
                    enabled=True,
                ),
            ]
        )
        await db.commit()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {TOKEN}"},
    ) as client:
        yield client
    await engine.dispose()
