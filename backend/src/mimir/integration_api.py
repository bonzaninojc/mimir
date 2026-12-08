"""Protected integration, card and draft planning endpoints."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select

from mimir.config import Settings
from mimir.integrations import OllamaProvider, TelegramClient, seal
from mimir.models import (
    AgentDefinition,
    AuditEvent,
    IntegrationConfig,
    MemorySource,
    NotificationOutbox,
    PlanProposal,
    Project,
    Repository,
    WorkItem,
)
from mimir.schemas import (
    IntegrationConfigRead,
    IntegrationConfigUpdate,
    MessageResult,
    NotificationSummary,
    PlanRead,
    RelatedCard,
    SyncResult,
    TelegramChat,
    WorkItemRead,
)
from mimir.workflows import azure_client, config_view, get_config, sync_cards, telegram_client


def router(settings: Settings, authorize, session) -> APIRouter:
    api = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])

    @api.get("/integrations", response_model=IntegrationConfigRead)
    async def read_integrations(db=Depends(session)):
        return config_view(await get_config(db))

    @api.put("/integrations", response_model=IntegrationConfigRead)
    async def update_integrations(body: IntegrationConfigUpdate, db=Depends(session)):
        OllamaProvider(body.ollama_base_url)
        config = await db.get(IntegrationConfig, 1)
        if config is None:
            config = IntegrationConfig(id=1)
            db.add(config)
        if (config.organization or "", config.azure_project or "") != (
            body.organization,
            body.azure_project,
        ):
            has_cards = await db.scalar(select(WorkItem.id).limit(1))
            if has_cards:
                raise HTTPException(
                    409, "Não é possível mudar a organização ou projeto com cards já sincronizados"
                )
        if body.local_project_id and not await db.get(Project, body.local_project_id):
            raise HTTPException(422, "Projeto local não encontrado")
        changed = []
        for name in (
            "organization",
            "azure_project",
            "local_project_id",
            "telegram_chat_id",
            "ollama_base_url",
            "planner_model",
            "auto_sync",
            "sync_interval_seconds",
        ):
            value = getattr(body, name)
            if getattr(config, name) != value:
                setattr(config, name, value)
                changed.append(name)
        for field, target in (
            ("azure_pat", "azure_pat_encrypted"),
            ("telegram_bot_token", "telegram_token_encrypted"),
        ):
            if field in body.model_fields_set and getattr(body, field) is not None:
                value = getattr(body, field)
                if field == "telegram_bot_token" and value:
                    TelegramClient(value)
                setattr(config, target, seal(settings, value) if value else "")
                changed.append(field)
        if changed:
            db.add(
                AuditEvent(
                    kind="integration.updated", entity_id=uuid4(), payload={"fields": changed}
                )
            )
        await db.commit()
        return config_view(config)

    @api.get("/ollama/models")
    async def ollama_models(db=Depends(session)):
        config = await get_config(db)
        return await OllamaProvider(config_view(config)["ollama_base_url"]).models()

    @api.get("/azure/test")
    async def azure_test(db=Depends(session)):
        config = await get_config(db)
        cards = await azure_client(config, settings).assigned()
        return {"connected": True, "assigned_count": len(cards)}

    @api.get("/telegram/chats", response_model=list[TelegramChat])
    async def telegram_chats(db=Depends(session)):
        return await telegram_client(await get_config(db), settings).chats()

    @api.post("/telegram/test", response_model=MessageResult)
    async def telegram_test(db=Depends(session)):
        await telegram_client(await get_config(db), settings).send(
            "Mimir conectado. Você receberá avisos de novos cards, mudanças de estado e planos gerados."
        )
        return MessageResult(delivered=True)

    @api.get("/notifications", response_model=NotificationSummary)
    async def notification_summary(db=Depends(session)):
        pending = await db.scalar(
            select(func.count())
            .select_from(NotificationOutbox)
            .where(NotificationOutbox.sent_at.is_(None), NotificationOutbox.attempts < 5)
        )
        sent = await db.scalar(
            select(func.count())
            .select_from(NotificationOutbox)
            .where(NotificationOutbox.sent_at.is_not(None))
        )
        failed = await db.scalar(
            select(func.count())
            .select_from(NotificationOutbox)
            .where(NotificationOutbox.sent_at.is_(None), NotificationOutbox.attempts >= 5)
        )
        errors = (
            await db.scalars(
                select(NotificationOutbox.last_error)
                .where(NotificationOutbox.last_error != "")
                .order_by(NotificationOutbox.created_at.desc())
                .limit(3)
            )
        ).all()
        return NotificationSummary(
            pending=pending or 0, sent=sent or 0, failed=failed or 0, recent_errors=errors
        )

    @api.post("/notifications/retry", response_model=NotificationSummary)
    async def retry_notifications(db=Depends(session)):
        rows = (
            await db.scalars(
                select(NotificationOutbox).where(
                    NotificationOutbox.sent_at.is_(None), NotificationOutbox.attempts >= 5
                )
            )
        ).all()
        for row in rows:
            row.attempts = 0
            row.next_attempt_at = datetime.now(UTC)
            row.last_error = ""
        if rows:
            db.add(
                AuditEvent(
                    kind="notifications.retry", entity_id=uuid4(), payload={"count": len(rows)}
                )
            )
        await db.commit()
        return await notification_summary(db)

    @api.post("/cards/sync", response_model=SyncResult)
    async def sync(request: Request, db=Depends(session)):
        return await sync_cards(db, request.app.state.redis, settings)

    @api.get("/cards", response_model=list[WorkItemRead])
    async def cards(
        state: str | None = Query(default=None, max_length=120),
        item_type: str | None = Query(default=None, max_length=120),
        priority: int | None = None,
        iteration: str | None = Query(default=None, max_length=500),
        db=Depends(session),
    ):
        query = select(WorkItem)
        if state:
            query = query.where(WorkItem.state == state)
        if item_type:
            query = query.where(WorkItem.item_type == item_type)
        if priority is not None:
            query = query.where(WorkItem.priority == priority)
        if iteration:
            query = query.where(WorkItem.iteration == iteration)
        return (await db.scalars(query.order_by(WorkItem.changed_at.desc()).limit(200))).all()

    @api.get("/cards/{card_id}", response_model=WorkItemRead)
    async def card(card_id: UUID, db=Depends(session)):
        item = await db.get(WorkItem, card_id)
        if not item:
            raise HTTPException(404, "Card não encontrado")
        return item

    @api.get("/cards/{card_id}/comments")
    async def comments(card_id: UUID, db=Depends(session)):
        item = await db.get(WorkItem, card_id)
        if not item:
            raise HTTPException(404, "Card não encontrado")
        return await azure_client(await get_config(db), settings).comments(item.external_id)

    @api.get("/cards/{card_id}/related", response_model=list[RelatedCard])
    async def related(card_id: UUID, db=Depends(session)):
        item = await db.get(WorkItem, card_id)
        if not item:
            raise HTTPException(404, "Card não encontrado")
        client = azure_client(await get_config(db), settings)
        found = []
        for relation in item.relations[:10]:
            raw = await client.card(relation["id"])
            fields = raw.get("fields") or {}
            found.append(
                RelatedCard(
                    external_id=int(raw["id"]),
                    title=str(fields.get("System.Title", ""))[:500],
                    state=str(fields.get("System.State", ""))[:120],
                    item_type=str(fields.get("System.WorkItemType", ""))[:120],
                    relation_type=relation["type"],
                )
            )
        return found

    @api.get("/cards/{card_id}/plans", response_model=list[PlanRead])
    async def plans(card_id: UUID, db=Depends(session)):
        if not await db.get(WorkItem, card_id):
            raise HTTPException(404, "Card não encontrado")
        return (
            await db.scalars(
                select(PlanProposal)
                .where(PlanProposal.work_item_id == card_id)
                .order_by(PlanProposal.created_at.desc())
                .limit(20)
            )
        ).all()

    @api.post("/cards/{card_id}/plans", response_model=PlanRead, status_code=201)
    async def create_plan(card_id: UUID, db=Depends(session)):
        item = await db.get(WorkItem, card_id)
        if not item:
            raise HTTPException(404, "Card não encontrado")
        config = await get_config(db)
        planner = await db.scalar(select(AgentDefinition).where(AgentDefinition.key == "planner"))
        if not planner or not planner.enabled:
            raise HTTPException(422, "Ative ou cadastre o Planner Agent")
        model = planner.model or config.planner_model
        repos = (
            (
                await db.scalars(
                    select(Repository)
                    .where(Repository.project_id == config.local_project_id)
                    .limit(20)
                )
            ).all()
            if config.local_project_id
            else []
        )
        sources = (
            (
                await db.scalars(
                    select(MemorySource)
                    .where(MemorySource.repository_id.in_([repo.id for repo in repos]))
                    .limit(500)
                )
            ).all()
            if repos
            else []
        )
        terms = {word.lower() for word in item.title.split() if len(word) >= 4}
        sources.sort(
            key=lambda source: sum(
                3
                if term in source.path.lower()
                else 1
                if term in source.excerpt[:1000].lower()
                else 0
                for term in terms
            ),
            reverse=True,
        )
        repo_names = {repo.id: repo.name for repo in repos}
        context = {
            "title": item.title,
            "description": item.description,
            "acceptance_criteria": item.acceptance_criteria,
            "state": item.state,
            "type": item.item_type,
            "priority": item.priority,
            "iteration": item.iteration,
            "related_ids": [relation["id"] for relation in item.relations],
            "repository_references": [
                {"name": r.name, "url": r.url, "default_branch": r.default_branch} for r in repos
            ],
            "source_context": [
                {
                    "repository": repo_names[source.repository_id],
                    "path": source.path,
                    "sha256": source.sha256,
                    "excerpt": source.excerpt[:1200],
                }
                for source in sources[:10]
            ],
            "available_agents": [
                {"key": agent.key, "name": agent.name}
                for agent in (
                    await db.scalars(
                        select(AgentDefinition).where(AgentDefinition.enabled.is_(True))
                    )
                ).all()
            ],
        }
        draft = await OllamaProvider(config_view(config)["ollama_base_url"]).plan(
            model, context, planner.instructions
        )
        plan = PlanProposal(work_item_id=item.id, model=model, content=draft.model_dump())
        db.add(plan)
        await db.flush()
        db.add(
            AuditEvent(
                kind="plan.created",
                entity_id=plan.id,
                payload={"work_item_id": str(item.id), "model": plan.model},
            )
        )
        if config.telegram_token_encrypted and config.telegram_chat_id:
            steps = "\n".join(f"{i + 1}. {step.title}" for i, step in enumerate(draft.steps))
            db.add(
                NotificationOutbox(
                    dedupe_key=f"plan:{plan.id}",
                    kind="plan.created",
                    message=f"Plano proposto para card #{item.external_id}: {item.title}\n{draft.objective}\n{steps}"[
                        :4000
                    ],
                )
            )
        await db.commit()
        return plan

    @api.post("/plans/{plan_id}/approve", response_model=PlanRead)
    async def approve_plan(plan_id: UUID, db=Depends(session)):
        plan = await db.get(PlanProposal, plan_id)
        if not plan:
            raise HTTPException(404, "Plano não encontrado")
        if plan.approved_at:
            return plan
        plan.approved_at = datetime.now(UTC)
        db.add(AuditEvent(kind="plan.approved", entity_id=plan.id, payload={}))
        config = await get_config(db)
        if config.telegram_token_encrypted and config.telegram_chat_id:
            item = await db.get(WorkItem, plan.work_item_id)
            db.add(
                NotificationOutbox(
                    dedupe_key=f"plan.approved:{plan.id}",
                    kind="plan.approved",
                    message=f"Plano do card #{item.external_id} aprovado. Execução de código ainda não iniciada.",
                )
            )
        await db.commit()
        return plan

    return api
