import asyncio
from unittest.mock import AsyncMock, MagicMock

from mimir.config import Settings
from mimir.health import readiness
from mimir.worker import heartbeat


async def test_dependency_failure_is_sanitized():
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError("secret-password")
    redis = AsyncMock()
    redis.ping.side_effect = RuntimeError("secret-token")
    redis.get.return_value = None
    assert await readiness(engine, redis, 0.05) == {
        "database": "unavailable",
        "redis": "unavailable",
        "worker": "unavailable",
    }


async def test_timeout_is_bounded():
    async def slow():
        await asyncio.sleep(10)

    engine = MagicMock()
    engine.connect.side_effect = RuntimeError()
    redis = AsyncMock()
    redis.ping.side_effect = slow
    redis.get.return_value = "alive"
    result = await readiness(engine, redis, 0.01)
    assert result["redis"] == "unavailable"
    assert result["worker"] == "ok"


async def test_heartbeat_has_expiry():
    redis = AsyncMock()
    settings = Settings()
    await heartbeat(redis, settings)
    assert redis.set.call_args.kwargs["ex"] == settings.worker_ttl


async def test_gate_runner_heartbeat_is_required_when_configured(tmp_path):
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError()
    redis = AsyncMock()
    redis.get.return_value = "alive"
    assert (await readiness(engine, redis, 0.05, tmp_path))["gate_runner"] == "unavailable"
    (tmp_path / "runner-heartbeat").write_text("alive")
    assert (await readiness(engine, redis, 0.05, tmp_path))["gate_runner"] == "ok"
