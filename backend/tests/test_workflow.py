from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from mimir.integrations import PlanDraft
from mimir.models import AuditEvent, WorkItem
from mimir.schemas import RefinementDraft


async def add_card(client, external_id=808):
    app = client._transport.app
    async with app.state.sessions() as db:
        card = WorkItem(
            external_id=external_id,
            revision=1,
            title="Melhorar login",
            description="Usuário deve conseguir entrar",
            acceptance_criteria="Login válido abre o painel",
            state="New",
            item_type="User Story",
            priority=2,
            iteration="Sprint 1",
            assigned_to="Julio",
            relations=[],
        )
        db.add(card)
        await db.commit()
        return str(card.id)


async def test_agent_create_edit_delete_and_audit(client):
    created = await client.post(
        "/api/v1/agents",
        json={
            "key": "security",
            "name": "Security Agent",
            "instructions": "Revisar riscos de autenticação e autorização.",
            "model": "local-model",
            "enabled": True,
        },
    )
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]
    assert (
        await client.post(
            "/api/v1/agents",
            json={
                "key": "security",
                "name": "Duplicate",
                "instructions": "Uma instrução suficientemente longa.",
            },
        )
    ).status_code == 409
    updated = await client.put(
        f"/api/v1/agents/{agent_id}",
        json={
            "key": "security",
            "name": "Security Reviewer",
            "instructions": "Verifique riscos, registre evidências e severidade.",
            "model": "",
            "enabled": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["instructions"].startswith("Verifique riscos")
    assert updated.json()["enabled"] is False
    assert (
        await client.put(
            f"/api/v1/agents/{agent_id}",
            json={
                "key": "renamed",
                "name": "Security Reviewer",
                "instructions": "Verifique riscos, registre evidências e severidade.",
            },
        )
    ).status_code == 409
    assert (await client.delete(f"/api/v1/agents/{agent_id}")).json() == {"deleted": True}
    assert all(a["key"] != "security" for a in (await client.get("/api/v1/agents")).json())
    app = client._transport.app
    async with app.state.sessions() as db:
        kinds = {event.kind for event in (await db.scalars(select(AuditEvent))).all()}
        assert {"agent.created", "agent.updated", "agent.deleted"}.issubset(kinds)


async def test_refinement_edit_approval_and_pipeline(client):
    card_id = await add_card(client)
    assert (await client.get("/api/v1/pipeline")).json()[0]["stage"] == "received"
    await client.put("/api/v1/integrations", json={"planner_model": "local-model"})
    draft = RefinementDraft(
        objective="Permitir login",
        confirmed=["Existe tela de login"],
        assumptions=["Sessão por cookie"],
        test_strategy=["Testar login válido"],
    )
    with patch("mimir.workflow_api.OllamaProvider.refine", AsyncMock(return_value=draft)) as refine:
        response = await client.post(f"/api/v1/cards/{card_id}/refinements", json={})
    assert response.status_code == 201, response.text
    assert refine.await_args.args[0] == "local-model"
    assert "Refine separando fatos" in refine.await_args.args[2]
    refinement_id = response.json()["id"]
    assert (await client.get("/api/v1/pipeline")).json()[0]["stage"] == "refinement"
    edited = draft.model_copy(update={"objective": "Permitir login seguro"})
    assert (
        await client.put(f"/api/v1/refinements/{refinement_id}", json=edited.model_dump())
    ).status_code == 200
    approved = await client.post(f"/api/v1/refinements/{refinement_id}/approve", json={})
    assert approved.json()["content"]["objective"] == "Permitir login seguro"
    assert approved.json()["approved_at"] is not None
    assert (await client.get("/api/v1/pipeline")).json()[0]["stage"] == "planning"
    assert (
        await client.put(f"/api/v1/refinements/{refinement_id}", json=edited.model_dump())
    ).status_code == 409
    assert (
        await client.post(f"/api/v1/refinements/{refinement_id}/reject", json={})
    ).status_code == 409


async def test_refinement_rejection_and_agent_instruction_update(client):
    card_id = await add_card(client, 809)
    agents = (await client.get("/api/v1/agents")).json()
    refinement_agent = next(a for a in agents if a["key"] == "refinement")
    body = {
        key: refinement_agent[key] for key in ("key", "name", "instructions", "model", "enabled")
    }
    body["instructions"] = "Pergunte sobre restrições e registre dúvidas do card."
    body["model"] = "dedicated-model"
    await client.put(f"/api/v1/agents/{refinement_agent['id']}", json=body)
    with patch(
        "mimir.workflow_api.OllamaProvider.refine",
        AsyncMock(
            return_value=RefinementDraft(objective="Login", test_strategy=["Teste de autenticação"])
        ),
    ) as refine:
        result = await client.post(f"/api/v1/cards/{card_id}/refinements", json={})
    assert result.status_code == 201
    assert refine.await_args.args[0] == "dedicated-model"
    assert refine.await_args.args[2] == body["instructions"]
    rid = result.json()["id"]
    rejected = await client.post(f"/api/v1/refinements/{rid}/reject", json={})
    assert rejected.json()["rejected_at"] is not None
    stage = (await client.get("/api/v1/pipeline")).json()[0]
    assert stage["refinement_status"] == "rejected"
    assert stage["stage"] == "received"


async def test_planner_uses_saved_instructions_and_model(client):
    card_id = await add_card(client, 810)
    planner = next(a for a in (await client.get("/api/v1/agents")).json() if a["key"] == "planner")
    body = {key: planner[key] for key in ("key", "name", "instructions", "model", "enabled")}
    body["instructions"] = "Priorize validação de API e revisão de segurança."
    body["model"] = "planner-dedicated"
    assert (await client.put(f"/api/v1/agents/{planner['id']}", json=body)).status_code == 200
    with patch(
        "mimir.integration_api.OllamaProvider.plan",
        AsyncMock(
            return_value=PlanDraft(
                objective="Entregar login",
                validation=["Rodar testes"],
                steps=[{"title": "Criar API", "agent": "backend", "done_when": "Passa"}],
            )
        ),
    ) as plan:
        result = await client.post(f"/api/v1/cards/{card_id}/plans", json={})
    assert result.status_code == 201, result.text
    assert plan.await_args.args[0] == "planner-dedicated"
    assert plan.await_args.args[2] == body["instructions"]
    assert {agent["key"] for agent in plan.await_args.args[1]["available_agents"]} >= {
        "planner",
        "refinement",
    }
