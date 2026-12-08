"""Persist Azure sync and notification intents in the same database transaction."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from mimir.config import Settings
from mimir.integrations import (
    AzureDevOpsClient,
    IntegrationError,
    TelegramClient,
    normalize_card,
    unseal,
)
from mimir.models import (
    AuditEvent,
    IntegrationConfig,
    NotificationOutbox,
    WorkItem,
    WorkItemSnapshot,
)
from mimir.schemas import SyncResult


async def get_config(db) -> IntegrationConfig:
    config = await db.get(IntegrationConfig, 1)
    if config is None:
        return IntegrationConfig(id=1)
    return config


def config_view(config: IntegrationConfig) -> dict:
    return {
        "organization": config.organization or "",
        "azure_project": config.azure_project or "",
        "local_project_id": config.local_project_id,
        "azure_pat_configured": bool(config.azure_pat_encrypted),
        "telegram_bot_configured": bool(config.telegram_token_encrypted),
        "telegram_chat_id": config.telegram_chat_id or "",
        "ollama_base_url": config.ollama_base_url or "http://host.docker.internal:11434",
        "planner_model": config.planner_model or "",
        "auto_sync": bool(config.auto_sync),
        "sync_interval_seconds": config.sync_interval_seconds or 120,
        "initial_sync_done": bool(config.initial_sync_done),
    }


def azure_client(config: IntegrationConfig, settings: Settings) -> AzureDevOpsClient:
    if not (config.organization and config.azure_project and config.azure_pat_encrypted):
        raise IntegrationError("Configure organização, projeto e token Azure", 422)
    return AzureDevOpsClient(
        config.organization, config.azure_project, unseal(settings, config.azure_pat_encrypted)
    )


def telegram_client(config: IntegrationConfig, settings: Settings) -> TelegramClient:
    if not config.telegram_token_encrypted:
        raise IntegrationError("Configure o token do bot Telegram", 422)
    return TelegramClient(
        unseal(settings, config.telegram_token_encrypted), config.telegram_chat_id or ""
    )


async def sync_cards(db, redis, settings: Settings) -> SyncResult:
    lock_key = "mimir:azure:sync"
    lock_value = str(datetime.now(UTC).timestamp())
    if not await redis.set(lock_key, lock_value, nx=True, ex=120):
        raise IntegrationError("Sincronização já em andamento", 409)
    try:
        config = await get_config(db)
        cards = await azure_client(config, settings).assigned()
        created = updated = queued = 0
        for raw in cards:
            data = normalize_card(raw)
            existing = await db.scalar(
                select(WorkItem).where(WorkItem.external_id == data["external_id"])
            )
            old_state = existing.state if existing else None
            if existing and existing.revision >= data["revision"]:
                continue
            if existing:
                for key, value in data.items():
                    setattr(existing, key, value)
                updated += 1
            else:
                existing = WorkItem(**data)
                db.add(existing)
                await db.flush()
                created += 1
            snapshot = {
                **data,
                "changed_at": data["changed_at"].isoformat() if data["changed_at"] else None,
            }
            db.add(
                WorkItemSnapshot(work_item_id=existing.id, revision=data["revision"], data=snapshot)
            )
            db.add(
                AuditEvent(
                    kind="work_item.synced",
                    entity_id=existing.id,
                    payload={"external_id": data["external_id"], "revision": data["revision"]},
                )
            )
            notification = None
            kind = ""
            if config.initial_sync_done and old_state is None:
                kind = "card.new"
                notification = f"Novo card atribuído: #{data['external_id']} {data['title']}\nEstado: {data['state']}"
            elif config.initial_sync_done and old_state != data["state"]:
                kind = "card.status"
                notification = f"Card #{data['external_id']} {data['title']}\nStatus: {old_state} → {data['state']}"
            if notification and config.telegram_token_encrypted and config.telegram_chat_id:
                db.add(
                    NotificationOutbox(
                        dedupe_key=f"{kind}:{data['external_id']}:{data['revision']}",
                        kind=kind,
                        message=notification[:4000],
                    )
                )
                queued += 1
        if not config.initial_sync_done:
            config.initial_sync_done = True
        await db.commit()
        return SyncResult(
            scanned=len(cards), created=created, updated=updated, notifications_queued=queued
        )
    except Exception:
        await db.rollback()
        raise
    finally:
        # Only release the lock if still ours; expiry may have transferred ownership.
        await redis.eval(
            "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
            1,
            lock_key,
            lock_value,
        )


async def deliver_notifications(db, config: IntegrationConfig, settings: Settings) -> int:
    if not (config.telegram_token_encrypted and config.telegram_chat_id):
        return 0
    now = datetime.now(UTC)
    pending = (
        await db.scalars(
            select(NotificationOutbox)
            .where(
                NotificationOutbox.sent_at.is_(None),
                NotificationOutbox.next_attempt_at <= now,
                NotificationOutbox.attempts < 5,
            )
            .order_by(NotificationOutbox.created_at)
            .limit(10)
            .with_for_update(skip_locked=True)
        )
    ).all()
    count = 0
    client = telegram_client(config, settings)
    for item in pending:
        try:
            await client.send(item.message)
            item.sent_at = datetime.now(UTC)
            item.last_error = ""
            count += 1
        except IntegrationError as exc:
            item.attempts += 1
            item.last_error = exc.message[:120]
            item.next_attempt_at = now + timedelta(seconds=min(60 * (2**item.attempts), 3600))
    await db.commit()
    return count
