from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from mimir.config import Settings
from mimir.main import create_app


async def test_persistence_audit_and_conflicts(client):
    created = await client.post("/api/v1/projects", json={"name": "Mimir", "description": "real"})
    assert created.status_code == 201
    project = created.json()
    assert (await client.get("/api/v1/projects")).json()[0] == project
    assert (await client.post("/api/v1/projects", json={"name": "Mimir"})).status_code == 409
    route = f"/api/v1/projects/{project['id']}/repositories"
    payload = {"name": "app", "url": "https://example.org/app.git", "default_branch": "main"}
    assert (await client.post(route, json=payload)).status_code == 201
    assert (await client.post(route, json=payload)).status_code == 409
    assert len((await client.get(route)).json()) == 1
    events = (await client.get("/api/v1/audit")).json()
    assert len(events) == 2
    assert {event["kind"] for event in events} == {"project.created", "repository.created"}
    assert "example.org" not in str(events)


async def test_auth_and_validation(client):
    assert (
        await client.get("/api/v1/projects", headers={"Authorization": "Bearer wrong"})
    ).status_code == 401
    assert (await client.post("/api/v1/projects", json={"name": "  "})).status_code == 422
    assert (await client.get(f"/api/v1/projects/{uuid4()}/repositories")).status_code == 404
    assert (await client.get("/api/v1/projects/not-uuid/repositories")).status_code == 422


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org/repo",
        "https://user:secret@example.org/r",
        "https://example.org/r?token=x",
    ],
)
async def test_reject_credential_urls(client, url):
    project = (await client.post("/api/v1/projects", json={"name": "App"})).json()
    response = await client.post(
        f"/api/v1/projects/{project['id']}/repositories", json={"name": "r", "url": url}
    )
    assert response.status_code == 422


async def test_missing_token_fails_closed():
    app = create_app(Settings(api_token=""))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/v1/projects")).status_code == 503
        assert (await client.get("/health/live")).status_code == 200


async def test_ready_reports_unavailable_without_secret(client):
    with patch(
        "mimir.main.readiness",
        AsyncMock(return_value={"database": "unavailable", "redis": "ok", "worker": "unavailable"}),
    ):
        response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"


async def test_database_errors_return_sanitized_503(client):
    from sqlalchemy.exc import SQLAlchemyError

    with patch(
        "sqlalchemy.ext.asyncio.AsyncSession.scalars",
        AsyncMock(side_effect=SQLAlchemyError("secret-password")),
    ):
        response = await client.get("/api/v1/projects")
    assert response.status_code == 503
    assert response.json() == {"detail": "Banco de dados indisponível"}
    assert "secret-password" not in response.text
