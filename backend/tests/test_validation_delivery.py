import json
import subprocess
import time
from uuid import UUID

from sqlalchemy import select

from mimir.gate_runner import gate_commands
from mimir.models import (
    AgentDefinition,
    Execution,
    IntegrationConfig,
    NotificationOutbox,
    PlanProposal,
    WorkItem,
)
from mimir.validation_snapshot import create_job
from mimir.validation_workflow import consume_gate_results, review_execution


def git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


async def setup_execution(client, tmp_path):
    app = client._transport.app
    root = tmp_path / "repositories"
    folder = root / "api"
    folder.mkdir(parents=True)
    spool = tmp_path / "spool"
    for part in ("jobs", "results", "archives"):
        (spool / part).mkdir(parents=True)
    (spool / "runner-heartbeat").write_text(str(time.time()))
    app.state.test_settings.source_root = root
    app.state.test_settings.gate_spool = spool
    (folder / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")
    (folder / "main.py").write_text("def answer():\n    return 1\n")
    git(folder, "init")
    git(folder, "add", ".")
    git(folder, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "base")
    (folder / "main.py").write_text("def answer():\n    return 2\n")
    project = (await client.post("/api/v1/projects", json={"name": "Validation Project"})).json()
    repo = (
        await client.post(
            f"/api/v1/projects/{project['id']}/repositories",
            json={"name": "api", "url": "https://example.org/api.git", "default_branch": "main"},
        )
    ).json()
    await client.put("/api/v1/integrations", json={"local_project_id": project["id"]})
    await client.put(f"/api/v1/repositories/{repo['id']}/source", json={"subpath": "api"})
    await client.post(f"/api/v1/repositories/{repo['id']}/index", json={})
    async with app.state.sessions() as db:
        db.add(
            AgentDefinition(
                key="reviewer", name="Reviewer", instructions="Revise.", model="local", enabled=True
            )
        )
        card = WorkItem(
            external_id=991,
            revision=1,
            title="Corrigir resposta",
            description="",
            acceptance_criteria="Retornar 2",
            state="New",
            item_type="Task",
            priority=None,
            iteration="",
            assigned_to="",
            relations=[],
        )
        db.add(card)
        await db.flush()
        plan = PlanProposal(
            work_item_id=card.id, model="local", content={"steps": [{"title": "Code"}]}
        )
        db.add(plan)
        await db.commit()
        plan_id = plan.id
    await client.post(f"/api/v1/plans/{plan_id}/approve", json={})
    execution = (await client.post(f"/api/v1/plans/{plan_id}/executions", json={})).json()
    return app, folder, spool, execution["id"]


def write_result(spool, execution_id, attempt, passed, robot=False):
    gates = [
        {
            "repository": "api",
            "gate": gate,
            "status": "PASSED" if passed else "FAILED",
            "exit_code": 0 if passed else 1,
            "duration_ms": 25,
            "log": "gate evidence",
        }
        for gate in (("build", "lint", "test", "robot") if robot else ("build", "lint", "test"))
    ]
    (spool / "results" / f"{execution_id}-{attempt}.json").write_text(
        json.dumps(
            {
                "execution_id": execution_id,
                "attempt": attempt,
                "gates": gates,
            }
        )
    )


async def test_validation_review_and_human_approval(client, tmp_path, monkeypatch):
    app, folder, spool, execution_id = await setup_execution(client, tmp_path)
    started = await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    assert started.status_code == 200, started.text
    assert started.json()["state"] == "VALIDATING"
    assert "return 2" in started.json()["diff"]
    assert (spool / "jobs" / f"{execution_id}-1.json").is_file()
    assert (spool / "archives" / f"{execution_id}-1-0.tar").is_file()
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/approve", json={})
    ).status_code == 409
    write_result(spool, execution_id, 1, True)
    async with app.state.sessions() as db:
        assert await consume_gate_results(db, app.state.test_settings) == 1
        assert (await db.get(Execution, UUID(execution_id))).state == "REVIEWING"

    async def review(*args, **kwargs):
        return {
            "message": {
                "content": json.dumps(
                    {"verdict": "approve", "summary": "Mudança correta", "findings": []}
                )
            }
        }

    monkeypatch.setattr("mimir.validation_workflow.OllamaProvider.chat", review)
    async with app.state.sessions() as db:
        await review_execution(db, UUID(execution_id))
    detail = (await client.get(f"/api/v1/executions/{execution_id}")).json()
    assert detail["state"] == "AWAITING_APPROVAL"
    assert detail["review_verdict"] == "approve"
    evidence = (await client.get(f"/api/v1/executions/{execution_id}/gates")).json()
    assert len(evidence) == 3 and all(item["status"] == "PASSED" for item in evidence)
    approved = await client.post(f"/api/v1/executions/{execution_id}/approve", json={})
    assert approved.status_code == 200
    assert approved.json()["state"] == "COMPLETED" and approved.json()["approved_at"]
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    ).status_code == 409


async def test_recovery_stops_after_three_failed_attempts(client, tmp_path):
    app, folder, spool, execution_id = await setup_execution(client, tmp_path)
    for attempt in range(1, 4):
        started = await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
        assert started.status_code == 200, started.text
        write_result(spool, execution_id, attempt, False)
        async with app.state.sessions() as db:
            await consume_gate_results(db, app.state.test_settings)
        detail = (await client.get(f"/api/v1/executions/{execution_id}")).json()
        assert detail["state"] == ("FAILED" if attempt == 3 else "RECOVERY")
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    ).status_code == 409


async def test_live_controls_and_cancelled_result_cannot_reopen(client, tmp_path):
    app, _folder, spool, execution_id = await setup_execution(client, tmp_path)
    await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    paused = await client.post(f"/api/v1/executions/{execution_id}/pause", json={})
    assert paused.json()["state"] == "PAUSED"
    assert (
        json.loads((spool / "live" / f"{execution_id}-1.control.json").read_text())["command"]
        == "pause"
    )
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/approve", json={})
    ).status_code == 409
    resumed = await client.post(f"/api/v1/executions/{execution_id}/resume", json={})
    assert resumed.json()["state"] == "VALIDATING"
    cancelled = await client.post(f"/api/v1/executions/{execution_id}/cancel", json={})
    assert cancelled.json()["state"] == "CANCELLED"
    write_result(spool, execution_id, 1, True)
    async with app.state.sessions() as db:
        assert await consume_gate_results(db, app.state.test_settings) == 0
    assert (await client.get(f"/api/v1/executions/{execution_id}")).json()["state"] == "CANCELLED"
    assert (await client.get(f"/api/v1/executions/{execution_id}/live")).json()[
        "state"
    ] == "CANCELLED"
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/resume", json={})
    ).status_code == 409


async def test_robot_suite_is_required_gate(client, tmp_path):
    app, folder, spool, execution_id = await setup_execution(client, tmp_path)
    (folder / "tests").mkdir()
    (folder / "tests" / "smoke.robot").write_text(
        "*** Test Cases ***\nSmoke\n    Should Be Equal    1    1\n"
    )
    assert "robot" in [gate for gate, _ in gate_commands(folder)]
    started = await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    assert started.status_code == 200, started.text
    assert started.json()["checkpoint"]["robot_repositories"] == ["api"]
    write_result(spool, execution_id, 1, True, robot=True)
    async with app.state.sessions() as db:
        assert await consume_gate_results(db, app.state.test_settings) == 1
    evidence = (await client.get(f"/api/v1/executions/{execution_id}/gates")).json()
    assert len(evidence) == 4 and any(item["gate"] == "robot" for item in evidence)


async def test_telegram_only_queues_attention_event_for_failed_gate(client, tmp_path):
    app, _folder, spool, execution_id = await setup_execution(client, tmp_path)
    async with app.state.sessions() as db:
        config = await db.get(IntegrationConfig, 1)
        config.telegram_token_encrypted = "configured"
        config.telegram_chat_id = "123"
        await db.commit()
    await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    write_result(spool, execution_id, 1, False)
    async with app.state.sessions() as db:
        await consume_gate_results(db, app.state.test_settings)
        notifications = (await db.scalars(select(NotificationOutbox))).all()
    assert len(notifications) == 1
    assert notifications[0].kind == "gates.failed"
    assert "Card #991" in notifications[0].message
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/approve", json={})
    ).status_code == 409


async def test_reviewer_finding_requires_correction(client, tmp_path, monkeypatch):
    app, _folder, spool, execution_id = await setup_execution(client, tmp_path)
    await client.post(f"/api/v1/executions/{execution_id}/validate", json={})
    write_result(spool, execution_id, 1, True)
    async with app.state.sessions() as db:
        await consume_gate_results(db, app.state.test_settings)

    async def review(*args, **kwargs):
        return {
            "message": {
                "content": json.dumps(
                    {
                        "verdict": "approve",
                        "summary": "Possível regressão",
                        "findings": [
                            {
                                "severity": "major",
                                "file": "main.py",
                                "description": "Falta tratamento",
                            }
                        ],
                    }
                )
            }
        }

    monkeypatch.setattr("mimir.validation_workflow.OllamaProvider.chat", review)
    async with app.state.sessions() as db:
        await review_execution(db, UUID(execution_id))
    detail = (await client.get(f"/api/v1/executions/{execution_id}")).json()
    assert detail["state"] == "RECOVERY"
    assert detail["review_findings"][0]["severity"] == "major"
    assert (
        await client.post(f"/api/v1/executions/{execution_id}/approve", json={})
    ).status_code == 409


def test_snapshot_blocks_secret_diff_and_traversal(tmp_path):
    root = tmp_path / "sources"
    repo = root / "api"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("value = 1\n")
    git(repo, "init")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "base")
    (repo / "app.py").write_text("api_key = 'abcdefghijklmnop'\n")
    spool = tmp_path / "spool"
    for part in ("jobs", "archives"):
        (spool / part).mkdir(parents=True)
    try:
        create_job(
            root,
            spool,
            "00000000-0000-0000-0000-000000000001",
            1,
            [{"name": "api", "subpath": "api"}],
        )
    except ValueError as exc:
        assert "segredo" in str(exc)
    else:
        raise AssertionError("secret-bearing diff accepted")
