"""Contract and persistence tests never contact Azure, Ollama or Telegram."""

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from mimir.config import Settings
from mimir.integrations import (
    AzureDevOpsClient,
    IntegrationError,
    OllamaProvider,
    PlanDraft,
    TelegramClient,
    normalize_card,
    seal,
    unseal,
)
from mimir.models import IntegrationConfig, NotificationOutbox, WorkItem, WorkItemSnapshot
from mimir.workflows import deliver_notifications


async def test_settings_encrypt_secrets_and_never_return_them(client):
    payload = {
        "organization": "mimir-org",
        "azure_project": "Mimir Project",
        "azure_pat": "private-azure-pat",
        "telegram_bot_token": "12345:privateBotToken",
        "telegram_chat_id": "98765",
        "ollama_base_url": "http://host.docker.internal:11434",
        "planner_model": "qwen:local",
        "auto_sync": True,
        "sync_interval_seconds": 60,
    }
    response = await client.put("/api/v1/integrations", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["azure_pat_configured"] is True
    assert response.json()["telegram_bot_configured"] is True
    assert "private-azure-pat" not in response.text
    assert "privateBotToken" not in response.text
    saved = (await client.get("/api/v1/integrations")).json()
    assert saved["planner_model"] == "qwen:local"
    assert "private" not in json.dumps(saved)
    app = client._transport.app
    async with app.state.sessions() as db:
        row = await db.get(IntegrationConfig, 1)
        assert row.azure_pat_encrypted != payload["azure_pat"]
        assert row.telegram_token_encrypted != payload["telegram_bot_token"]
        assert unseal(app.state.test_settings, row.azure_pat_encrypted) == payload["azure_pat"]
    assert (
        await client.put(
            "/api/v1/integrations", json={**payload, "azure_pat": None, "telegram_bot_token": None}
        )
    ).status_code == 200
    async with app.state.sessions() as db:
        row = await db.get(IntegrationConfig, 1)
        assert unseal(app.state.test_settings, row.azure_pat_encrypted) == payload["azure_pat"]


async def test_reject_remote_ollama_and_org_change_after_cards(client):
    body = {"ollama_base_url": "http://attacker.example:11434"}
    assert (await client.put("/api/v1/integrations", json=body)).status_code == 422
    app = client._transport.app
    async with app.state.sessions() as db:
        db.add(
            WorkItem(
                external_id=1,
                revision=1,
                title="One",
                description="",
                acceptance_criteria="",
                state="New",
                item_type="Task",
                priority=None,
                iteration="",
                assigned_to="",
                relations=[],
            )
        )
        await db.commit()
    assert (
        await client.put("/api/v1/integrations", json={"organization": "other"})
    ).status_code == 409


def test_wrong_encryption_key_cannot_read_secret():
    a = Settings(encryption_key=SecretStr(Fernet.generate_key().decode()))
    b = Settings(encryption_key=SecretStr(Fernet.generate_key().decode()))
    with pytest.raises(IntegrationError):
        unseal(b, seal(a, "secret"))


def azure_transport(request: httpx.Request) -> httpx.Response:
    assert request.url.host == "dev.azure.com"
    assert request.headers["Authorization"].startswith("Basic ")
    if request.url.path.endswith("/wiql"):
        assert "@Me" in json.loads(request.content)["query"]
        return httpx.Response(200, json={"workItems": [{"id": 42}]})
    return httpx.Response(
        200,
        json={
            "value": [
                {
                    "id": 42,
                    "rev": 1,
                    "fields": {
                        "System.Title": "Corrigir login",
                        "System.State": "New",
                        "System.WorkItemType": "Task",
                        "System.AssignedTo": {"displayName": "Julio"},
                        "System.ChangedDate": "2026-10-12T20:00:00Z",
                    },
                    "relations": [],
                }
            ]
        },
    )


async def test_azure_client_real_http_contract_with_mock_transport():
    client = AzureDevOpsClient(
        "my-org", "My Project", "secret", httpx.MockTransport(azure_transport)
    )
    cards = await client.assigned()
    assert len(cards) == 1
    assert normalize_card(cards[0])["changed_at"].tzinfo is not None


async def test_sync_idempotency_revision_and_outbox(client):
    config = {
        "organization": "my-org",
        "azure_project": "My Project",
        "azure_pat": "secret",
        "telegram_bot_token": "12345:botToken",
        "telegram_chat_id": "98765",
    }
    assert (await client.put("/api/v1/integrations", json=config)).status_code == 200
    card = {"id": 42, "rev": 1, "fields": {"System.Title": "Corrigir login", "System.State": "New"}}
    updated = {
        "id": 42,
        "rev": 2,
        "fields": {"System.Title": "Corrigir login", "System.State": "Active"},
    }
    with patch("mimir.integrations.AzureDevOpsClient.assigned", new_callable=AsyncMock) as assigned:
        assigned.side_effect = [[card], [card], [updated]]
        first = await client.post("/api/v1/cards/sync", json={})
        second = await client.post("/api/v1/cards/sync", json={})
        third = await client.post("/api/v1/cards/sync", json={})
    assert first.json()["created"] == 1
    assert first.json()["notifications_queued"] == 0
    assert second.json()["updated"] == 0
    assert third.json()["updated"] == 1
    assert third.json()["notifications_queued"] == 1
    app = client._transport.app
    async with app.state.sessions() as db:
        assert len((await db.scalars(select(WorkItem))).all()) == 1
        assert len((await db.scalars(select(WorkItemSnapshot))).all()) == 2
        notifications = (await db.scalars(select(NotificationOutbox))).all()
        assert len(notifications) == 1
        assert "Active" in notifications[0].message


async def test_new_card_after_baseline_queues_notification(client):
    await client.put(
        "/api/v1/integrations",
        json={
            "organization": "my-org",
            "azure_project": "My Project",
            "azure_pat": "secret",
            "telegram_bot_token": "12345:botToken",
            "telegram_chat_id": "98765",
        },
    )
    cards = [{"id": 42, "rev": 1, "fields": {"System.Title": "Novo", "System.State": "New"}}]
    with patch("mimir.integrations.AzureDevOpsClient.assigned", new_callable=AsyncMock) as assigned:
        assigned.side_effect = [[], cards]
        await client.post("/api/v1/cards/sync", json={})
        result = await client.post("/api/v1/cards/sync", json={})
    assert result.json()["notifications_queued"] == 1


async def test_telegram_send_and_retry_outbox(client):
    app = client._transport.app
    await client.put(
        "/api/v1/integrations",
        json={"telegram_bot_token": "12345:botToken", "telegram_chat_id": "98765"},
    )
    async with app.state.sessions() as db:
        db.add(NotificationOutbox(dedupe_key="manual:1", kind="test", message="Plano criado"))
        await db.commit()
    with patch("mimir.workflows.TelegramClient.send", new_callable=AsyncMock) as send:
        send.side_effect = [IntegrationError("Telegram indisponível"), "22"]
        async with app.state.sessions() as db:
            config = await db.get(IntegrationConfig, 1)
            assert await deliver_notifications(db, config, app.state.test_settings) == 0
        async with app.state.sessions() as db:
            item = await db.scalar(select(NotificationOutbox))
            assert item.attempts == 1 and item.sent_at is None
            item.next_attempt_at = item.created_at
            await db.commit()
        async with app.state.sessions() as db:
            config = await db.get(IntegrationConfig, 1)
            assert await deliver_notifications(db, config, app.state.test_settings) == 1
    assert send.await_count == 2


async def test_telegram_http_payload():
    def handler(request: httpx.Request):
        assert request.url.host == "api.telegram.org"
        assert json.loads(request.content)["chat_id"] == "98765"
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 5}})

    client = TelegramClient("12345:botToken", "98765", httpx.MockTransport(handler))
    assert await client.send("Olá") == "5"


async def test_ollama_structured_plan_and_invalid_dag():
    body = {
        "objective": "Implementar",
        "confirmed": [],
        "assumptions": [],
        "questions": [],
        "risks": [],
        "validation": ["pytest"],
        "steps": [
            {
                "title": "Criar API",
                "agent": "backend",
                "depends_on": [],
                "files": [],
                "done_when": "teste passa",
            }
        ],
    }

    def handler(request: httpx.Request):
        if request.url.path.endswith("/tags"):
            return httpx.Response(200, json={"models": [{"name": "local-model"}]})
        payload = json.loads(request.content)
        assert payload["stream"] is False
        assert isinstance(payload["format"], dict)
        return httpx.Response(200, json={"message": {"content": json.dumps(body)}})

    provider = OllamaProvider("http://localhost:11434", httpx.MockTransport(handler))
    assert (await provider.plan("local-model", {"title": "Card"})).steps[0].agent == "backend"
    with pytest.raises(ValueError):
        PlanDraft.model_validate({**body, "steps": [{**body["steps"][0], "depends_on": [0]}]})


async def test_plan_persisted_and_requires_explicit_approval(client):
    await client.put(
        "/api/v1/integrations",
        json={
            "planner_model": "local-model",
            "telegram_bot_token": "12345:botToken",
            "telegram_chat_id": "98765",
        },
    )
    app = client._transport.app
    async with app.state.sessions() as db:
        db.add(
            WorkItem(
                external_id=5,
                revision=1,
                title="Card",
                description="",
                acceptance_criteria="",
                state="New",
                item_type="Task",
                priority=None,
                iteration="",
                assigned_to="",
                relations=[],
            )
        )
        await db.commit()
        item = await db.scalar(select(WorkItem))
        card_id = str(item.id)
    draft = PlanDraft.model_validate(
        {
            "objective": "Entregar",
            "validation": ["Rodar testes"],
            "steps": [{"title": "Testar", "agent": "qa", "done_when": "passa"}],
        }
    )
    with patch("mimir.integration_api.OllamaProvider.plan", AsyncMock(return_value=draft)):
        created = await client.post(f"/api/v1/cards/{card_id}/plans", json={})
    assert created.status_code == 201, created.text
    assert created.json()["approved_at"] is None
    plan_id = created.json()["id"]
    approved = await client.post(f"/api/v1/plans/{plan_id}/approve", json={})
    assert approved.status_code == 200
    assert approved.json()["approved_at"] is not None
    assert (await client.post(f"/api/v1/plans/{plan_id}/approve", json={})).json()[
        "approved_at"
    ] == approved.json()["approved_at"]

    async with app.state.sessions() as db:
        notifications = (await db.scalars(select(NotificationOutbox))).all()
        assert {n.kind for n in notifications} == {"plan.created", "plan.approved"}


async def test_invalid_telegram_token_and_clear_saved_secret(client):
    invalid = await client.put("/api/v1/integrations", json={"telegram_bot_token": "not-a-token"})
    assert invalid.status_code == 422
    saved = await client.put("/api/v1/integrations", json={"telegram_bot_token": "12345:botToken"})
    assert saved.json()["telegram_bot_configured"] is True
    cleared = await client.put("/api/v1/integrations", json={"telegram_bot_token": ""})
    assert cleared.json()["telegram_bot_configured"] is False


async def test_failed_notification_can_be_requeued(client):
    app = client._transport.app
    async with app.state.sessions() as db:
        db.add(
            NotificationOutbox(
                dedupe_key="failed:1",
                kind="card.new",
                message="Novo card",
                attempts=5,
                last_error="Telegram indisponível",
            )
        )
        await db.commit()
    summary = (await client.get("/api/v1/notifications")).json()
    assert summary["failed"] == 1
    assert summary["recent_errors"] == ["Telegram indisponível"]
    retried = (await client.post("/api/v1/notifications/retry", json={})).json()
    assert retried["pending"] == 1 and retried["failed"] == 0


async def test_ollama_streaming_tools_embeddings_and_capabilities():
    def handler(request: httpx.Request):
        if request.url.path.endswith("/show"):
            return httpx.Response(200, json={"capabilities": ["completion", "tools"]})
        if request.url.path.endswith("/embed"):
            assert json.loads(request.content)["input"] == ["source"]
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})
        if request.url.path.endswith("/chat"):
            body = json.loads(request.content)
            if body["stream"]:
                return httpx.Response(200, content=b'{"message":{"content":"ok"}}\n{"done":true}\n')
            assert body["tools"] == [{"type": "function"}]
            return httpx.Response(200, json={"message": {"tool_calls": []}})
        return httpx.Response(404)

    provider = OllamaProvider("http://localhost:11434", httpx.MockTransport(handler))
    assert "tools" in (await provider.show("local"))["capabilities"]
    assert (
        await provider.chat(
            "local", [{"role": "user", "content": "hi"}], tools=[{"type": "function"}]
        )
    )["message"]["tool_calls"] == []
    assert (await provider.embed("embed", ["source"]))[0] == [0.1, 0.2]
    chunks = [
        chunk async for chunk in provider.stream_chat("local", [{"role": "user", "content": "hi"}])
    ]
    assert chunks[-1]["done"] is True


async def test_related_cards_are_fetched_from_azure(client):
    await client.put(
        "/api/v1/integrations",
        json={"organization": "org", "azure_project": "project", "azure_pat": "secret"},
    )
    app = client._transport.app
    async with app.state.sessions() as db:
        db.add(
            WorkItem(
                external_id=7,
                revision=1,
                title="Base",
                description="",
                acceptance_criteria="",
                state="New",
                item_type="Task",
                priority=None,
                iteration="",
                assigned_to="",
                relations=[{"id": 8, "type": "System.LinkTypes.Hierarchy-Forward"}],
            )
        )
        await db.commit()
        card = await db.scalar(select(WorkItem))
    with patch(
        "mimir.integrations.AzureDevOpsClient.card",
        AsyncMock(
            return_value={
                "id": 8,
                "fields": {
                    "System.Title": "Relacionado",
                    "System.State": "Active",
                    "System.WorkItemType": "Bug",
                },
            }
        ),
    ):
        response = await client.get(f"/api/v1/cards/{card.id}/related")
    assert response.status_code == 200
    assert response.json()[0]["title"] == "Relacionado"
