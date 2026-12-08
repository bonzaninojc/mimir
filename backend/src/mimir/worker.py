"""Heartbeat, periodic Azure sync and durable Telegram outbox dispatch."""

import asyncio
import logging
import signal
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy import select

from mimir.config import get_settings
from mimir.database import create_database
from mimir.health import WORKER_KEY
from mimir.models import Execution
from mimir.validation_workflow import consume_gate_results, review_execution
from mimir.workflows import deliver_notifications, get_config, sync_cards

logger = logging.getLogger("mimir.worker")


async def heartbeat(redis, settings):
    await redis.set(WORKER_KEY, datetime.now(UTC).isoformat(), ex=settings.worker_ttl)


async def review_job(sessions, execution_id):
    try:
        async with sessions() as db:
            await review_execution(db, execution_id)
    except Exception:
        logger.warning("Independent review failed")
        async with sessions() as db:
            execution = await db.get(Execution, execution_id)
            if execution and execution.state == "REVIEWING":
                execution.state = "BLOCKED"
                execution.blocked_reason = "Revisão indisponível; tente novamente"
                execution.updated_at = datetime.now(UTC)
                await db.commit()


async def run():
    settings = get_settings()
    stopped = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stopped.set)
    redis = Redis.from_url(settings.redis_url.get_secret_value())
    engine, sessions = create_database(settings)
    last_sync = 0.0
    review_task = None
    try:
        while not stopped.is_set():
            try:
                await asyncio.wait_for(heartbeat(redis, settings), settings.dependency_timeout)
            except Exception:
                logger.warning("Worker heartbeat unavailable; retrying")
            try:
                async with sessions() as db:
                    config = await get_config(db)
                    now = loop.time()
                    if config.auto_sync and now - last_sync >= config.sync_interval_seconds:
                        last_sync = now
                        try:
                            await sync_cards(db, redis, settings)
                        except Exception:
                            logger.warning("Azure sync failed; will retry next interval")
                    await deliver_notifications(db, config, settings)
                    await consume_gate_results(db, settings)
                    if review_task is None or review_task.done():
                        pending = await db.scalar(
                            select(Execution.id)
                            .where(Execution.state == "REVIEWING")
                            .order_by(Execution.updated_at)
                            .limit(1)
                        )
                        if pending:
                            review_task = asyncio.create_task(review_job(sessions, pending))
            except Exception:
                logger.warning("Worker cycle failed; will retry")
            try:
                await asyncio.wait_for(stopped.wait(), settings.worker_interval)
            except TimeoutError:
                pass
    finally:
        if review_task and not review_task.done():
            review_task.cancel()
            try:
                await review_task
            except asyncio.CancelledError:
                pass
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())
