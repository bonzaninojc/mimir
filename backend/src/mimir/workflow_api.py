"""Editable agents, structured refinement and the factual development pipeline."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from mimir.config import Settings
from mimir.integrations import OllamaProvider
from mimir.models import (
    AgentDefinition,
    AuditEvent,
    Execution,
    NotificationOutbox,
    PlanProposal,
    RefinementProposal,
    WorkItem,
)
from mimir.schemas import AgentRead, AgentWrite, PipelineCard, RefinementDraft, RefinementRead
from mimir.workflows import config_view, get_config


def router(settings: Settings, authorize, session) -> APIRouter:
    api = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])

    @api.get("/agents", response_model=list[AgentRead])
    async def agents(db=Depends(session)):
        return (
            await db.scalars(select(AgentDefinition).order_by(AgentDefinition.created_at))
        ).all()

    @api.post("/agents", response_model=AgentRead, status_code=201)
    async def create_agent(body: AgentWrite, db=Depends(session)):
        agent = AgentDefinition(**body.model_dump())
        db.add(agent)
        try:
            await db.flush()
            db.add(AuditEvent(kind="agent.created", entity_id=agent.id, payload={"key": agent.key}))
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "Já existe um agente com esta chave") from None
        return agent

    @api.put("/agents/{agent_id}", response_model=AgentRead)
    async def update_agent(agent_id: UUID, body: AgentWrite, db=Depends(session)):
        agent = await db.get(AgentDefinition, agent_id)
        if not agent:
            raise HTTPException(404, "Agente não encontrado")
        if agent.key != body.key:
            raise HTTPException(409, "A chave de um agente não pode ser alterada")
        for field in ("name", "instructions", "model", "enabled"):
            setattr(agent, field, getattr(body, field))
        agent.updated_at = datetime.now(UTC)
        db.add(AuditEvent(kind="agent.updated", entity_id=agent.id, payload={"key": agent.key}))
        await db.commit()
        return agent

    @api.delete("/agents/{agent_id}")
    async def delete_agent(agent_id: UUID, db=Depends(session)):
        agent = await db.get(AgentDefinition, agent_id)
        if not agent:
            raise HTTPException(404, "Agente não encontrado")
        key = agent.key
        await db.delete(agent)
        db.add(AuditEvent(kind="agent.deleted", entity_id=agent_id, payload={"key": key}))
        await db.commit()
        return {"deleted": True}

    @api.get("/cards/{card_id}/refinements", response_model=list[RefinementRead])
    async def refinements(card_id: UUID, db=Depends(session)):
        if not await db.get(WorkItem, card_id):
            raise HTTPException(404, "Card não encontrado")
        return (
            await db.scalars(
                select(RefinementProposal)
                .where(RefinementProposal.work_item_id == card_id)
                .order_by(RefinementProposal.created_at.desc())
                .limit(20)
            )
        ).all()

    @api.post("/cards/{card_id}/refinements", response_model=RefinementRead, status_code=201)
    async def create_refinement(card_id: UUID, db=Depends(session)):
        item = await db.get(WorkItem, card_id)
        if not item:
            raise HTTPException(404, "Card não encontrado")
        agent = await db.scalar(select(AgentDefinition).where(AgentDefinition.key == "refinement"))
        if not agent or not agent.enabled:
            raise HTTPException(422, "Ative ou cadastre o Refinement Agent")
        config = await get_config(db)
        model = agent.model or config.planner_model
        draft = await OllamaProvider(config_view(config)["ollama_base_url"]).refine(
            model,
            {
                "title": item.title,
                "description": item.description,
                "acceptance_criteria": item.acceptance_criteria,
                "type": item.item_type,
                "priority": item.priority,
                "iteration": item.iteration,
                "related_ids": [relation["id"] for relation in item.relations],
            },
            agent.instructions,
        )
        proposal = RefinementProposal(
            work_item_id=card_id, agent_id=agent.id, model=model, content=draft.model_dump()
        )
        db.add(proposal)
        await db.flush()
        db.add(
            AuditEvent(
                kind="refinement.created",
                entity_id=proposal.id,
                payload={"work_item_id": str(card_id), "model": model},
            )
        )
        if config.telegram_token_encrypted and config.telegram_chat_id:
            db.add(
                NotificationOutbox(
                    dedupe_key=f"refinement:{proposal.id}",
                    kind="refinement.created",
                    message=f"Refinamento proposto para card #{item.external_id}: {item.title}"[
                        :4000
                    ],
                )
            )
        await db.commit()
        return proposal

    @api.put("/refinements/{refinement_id}", response_model=RefinementRead)
    async def update_refinement(refinement_id: UUID, body: RefinementDraft, db=Depends(session)):
        proposal = await db.get(RefinementProposal, refinement_id)
        if not proposal:
            raise HTTPException(404, "Refinamento não encontrado")
        if proposal.approved_at or proposal.rejected_at:
            raise HTTPException(409, "Refinamento encerrado não pode ser editado")
        proposal.content = body.model_dump()
        proposal.updated_at = datetime.now(UTC)
        db.add(AuditEvent(kind="refinement.updated", entity_id=proposal.id, payload={}))
        await db.commit()
        return proposal

    @api.post("/refinements/{refinement_id}/approve", response_model=RefinementRead)
    async def approve_refinement(refinement_id: UUID, db=Depends(session)):
        proposal = await db.get(RefinementProposal, refinement_id)
        if not proposal:
            raise HTTPException(404, "Refinamento não encontrado")
        if proposal.approved_at:
            return proposal
        if proposal.rejected_at:
            raise HTTPException(409, "Refinamento rejeitado não pode ser aprovado")
        proposal.approved_at = datetime.now(UTC)
        proposal.updated_at = proposal.approved_at
        db.add(AuditEvent(kind="refinement.approved", entity_id=proposal.id, payload={}))
        await db.commit()
        return proposal

    @api.post("/refinements/{refinement_id}/reject", response_model=RefinementRead)
    async def reject_refinement(refinement_id: UUID, db=Depends(session)):
        proposal = await db.get(RefinementProposal, refinement_id)
        if not proposal:
            raise HTTPException(404, "Refinamento não encontrado")
        if proposal.rejected_at:
            return proposal
        if proposal.approved_at:
            raise HTTPException(409, "Refinamento aprovado não pode ser rejeitado")
        proposal.rejected_at = datetime.now(UTC)
        proposal.updated_at = proposal.rejected_at
        db.add(AuditEvent(kind="refinement.rejected", entity_id=proposal.id, payload={}))
        await db.commit()
        return proposal

    @api.get("/pipeline", response_model=list[PipelineCard])
    async def pipeline(db=Depends(session)):
        items = (
            await db.scalars(select(WorkItem).order_by(WorkItem.changed_at.desc()).limit(200))
        ).all()
        if not items:
            return []
        card_ids = [item.id for item in items]
        refinements = (
            await db.scalars(
                select(RefinementProposal)
                .where(RefinementProposal.work_item_id.in_(card_ids))
                .order_by(RefinementProposal.created_at.desc())
            )
        ).all()
        plans = (
            await db.scalars(
                select(PlanProposal)
                .where(PlanProposal.work_item_id.in_(card_ids))
                .order_by(PlanProposal.created_at.desc())
            )
        ).all()
        executions = (
            await db.scalars(
                select(Execution)
                .where(Execution.work_item_id.in_(card_ids))
                .order_by(Execution.created_at.desc())
            )
        ).all()
        latest_refinement = {}
        latest_plan = {}
        latest_execution = {}
        for proposal in refinements:
            latest_refinement.setdefault(proposal.work_item_id, proposal)
        for proposal in plans:
            latest_plan.setdefault(proposal.work_item_id, proposal)
        for execution in executions:
            latest_execution.setdefault(execution.work_item_id, execution)
        result = []
        for item in items:
            refinement = latest_refinement.get(item.id)
            plan = latest_plan.get(item.id)
            execution = latest_execution.get(item.id)
            if execution and (not plan or execution.plan_id != plan.id):
                execution = None
            refinement_status = (
                "approved"
                if refinement and refinement.approved_at
                else "rejected"
                if refinement and refinement.rejected_at
                else "proposed"
                if refinement
                else "none"
            )
            plan_status = (
                "approved" if plan and plan.approved_at else "proposed" if plan else "none"
            )
            if plan_status == "approved":
                if execution and execution.state in {"VALIDATING", "PAUSED"}:
                    stage = "validation"
                elif execution and execution.state == "REVIEWING":
                    stage = "review"
                elif execution and execution.state in {"AWAITING_APPROVAL", "COMPLETED"}:
                    stage = "delivery"
                else:
                    stage = "development"
                blocker = (
                    execution.blocked_reason
                    if execution
                    else "Preparar execução com contexto indexado"
                )
            elif plan_status == "proposed" or refinement_status == "approved":
                stage, blocker = (
                    "planning",
                    "Aguardando aprovação do plano" if plan else "Gerar plano técnico",
                )
            elif refinement_status == "proposed":
                stage, blocker = "refinement", "Aguardando revisão e aprovação do refinamento"
            else:
                stage, blocker = "received", "Gerar refinamento do card"
            result.append(
                PipelineCard(
                    card_id=item.id,
                    external_id=item.external_id,
                    title=item.title,
                    azure_state=item.state,
                    stage=stage,
                    refinement_status=refinement_status,
                    plan_status=plan_status,
                    blocker=blocker,
                    plan_id=plan.id if plan else None,
                    execution_id=execution.id if execution else None,
                    execution_state=execution.state if execution else None,
                    updated_at=execution.updated_at
                    if execution
                    else (plan.approved_at or plan.created_at)
                    if plan
                    else refinement.updated_at
                    if refinement
                    else item.changed_at or item.created_at,
                )
            )
        return result

    return api
