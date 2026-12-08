import asyncio
import time
from pathlib import Path

from sqlalchemy import text

REVISION = "0007_live_pipeline"
WORKER_KEY = "mimir:worker:heartbeat"


async def readiness(
    engine, redis, timeout: float, gate_spool: Path | None = None
) -> dict[str, str]:
    async def database():
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            vector = await connection.scalar(
                text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
            )
            if revision != REVISION or not vector:
                raise RuntimeError("Schema not ready")

    async def worker():
        if not await redis.get(WORKER_KEY):
            raise RuntimeError("Worker not ready")

    async def gate_runner():
        if (
            gate_spool is None
            or time.time() - (gate_spool / "runner-heartbeat").stat().st_mtime > 30
        ):
            raise RuntimeError("Gate runner not ready")

    async def check(fn):
        try:
            await asyncio.wait_for(fn(), timeout)
            return "ok"
        except Exception:
            return "unavailable"

    names = ["database", "redis", "worker"]
    calls = [check(database), check(redis.ping), check(worker)]
    if gate_spool is not None:
        names.append("gate_runner")
        calls.append(check(gate_runner))
    values = await asyncio.gather(*calls)
    return dict(zip(names, values, strict=True))
