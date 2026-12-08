from pathlib import Path

from sqlalchemy import select

from mimir.models import Execution, ExecutionEvent, MemorySource, PlanProposal, WorkItem
from mimir.source_memory import scan_repository, source_directory


async def setup_project(client, tmp_path):
    app = client._transport.app
    root = tmp_path / "sources"
    root.mkdir()
    app.state.test_settings.source_root = root
    project = (await client.post("/api/v1/projects", json={"name": "Local Project"})).json()
    repo = (
        await client.post(
            f"/api/v1/projects/{project['id']}/repositories",
            json={"name": "api", "url": "https://example.org/api.git", "default_branch": "main"},
        )
    ).json()
    await client.put("/api/v1/integrations", json={"local_project_id": project["id"]})
    return root, repo


def test_scanner_rejects_traversal_symlink_and_secrets(tmp_path):
    root = tmp_path / "sources"
    repo = root / "api"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("def hello():\n    return 'world'\n")
    (repo / ".env").write_text("API_KEY=private-value")
    (repo / "secrets.py").write_text("secret = 'abcdefghijklmnopqrst'\n")
    (repo / "external.py").symlink_to(Path(__file__))
    assert [d["path"] for d in scan_repository(root, "api")] == ["app.py"]
    for bad in ("../api", "/tmp", "api/../../tmp"):
        try:
            source_directory(root, bad)
        except Exception:
            pass
        else:
            raise AssertionError(f"unsafe source accepted: {bad}")


async def test_local_index_is_idempotent_and_plan_uses_code_context(client, tmp_path):
    root, repo = await setup_project(client, tmp_path)
    folder = root / "api"
    folder.mkdir()
    (folder / "auth.py").write_text("def authenticate(user):\n    return user.is_active\n")
    (folder / "README.md").write_text("API de autenticação local.\n")
    (folder / ".env").write_text("API_KEY=abcdefghijklmnop")
    mapped = await client.put(f"/api/v1/repositories/{repo['id']}/source", json={"subpath": "api"})
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["source_subpath"] == "api"
    first = (await client.post(f"/api/v1/repositories/{repo['id']}/index", json={})).json()
    assert first == {"scanned": 2, "created": 2, "updated": 0, "removed": 0}
    second = (await client.post(f"/api/v1/repositories/{repo['id']}/index", json={})).json()
    assert second["created"] == 0 and second["updated"] == 0
    memory = (await client.get(f"/api/v1/repositories/{repo['id']}/memory")).json()
    assert {m["path"] for m in memory} == {"auth.py", "README.md"}
    (folder / "auth.py").write_text("def authenticate(user):\n    return user.is_verified\n")
    (folder / "README.md").unlink()
    third = (await client.post(f"/api/v1/repositories/{repo['id']}/index", json={})).json()
    assert third == {"scanned": 1, "created": 0, "updated": 1, "removed": 1}
    app = client._transport.app
    async with app.state.sessions() as db:
        assert len((await db.scalars(select(MemorySource))).all()) == 1


async def test_execution_preparation_requires_approval_and_index(client, tmp_path):
    root, repo = await setup_project(client, tmp_path)
    app = client._transport.app
    async with app.state.sessions() as db:
        card = WorkItem(
            external_id=99,
            revision=1,
            title="Auth",
            description="",
            acceptance_criteria="",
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
        plan_id = str(plan.id)
    assert (await client.post(f"/api/v1/plans/{plan_id}/executions", json={})).status_code == 409
    assert (await client.post(f"/api/v1/plans/{plan_id}/approve", json={})).status_code == 200
    assert (await client.post(f"/api/v1/plans/{plan_id}/executions", json={})).status_code == 422
    (root / "api").mkdir()
    (root / "api" / "main.py").write_text("print('safe source')\n")
    await client.put(f"/api/v1/repositories/{repo['id']}/source", json={"subpath": "api"})
    assert (await client.post(f"/api/v1/plans/{plan_id}/executions", json={})).status_code == 422
    await client.post(f"/api/v1/repositories/{repo['id']}/index", json={})
    prepared = await client.post(f"/api/v1/plans/{plan_id}/executions", json={})
    assert prepared.status_code == 201, prepared.text
    assert prepared.json()["state"] == "PREPARED"
    assert prepared.json()["checkpoint"]["indexed_files"] == 1
    again = await client.post(f"/api/v1/plans/{plan_id}/executions", json={})
    assert again.json()["id"] == prepared.json()["id"]
    events = (await client.get(f"/api/v1/executions/{prepared.json()['id']}/events")).json()
    assert [event["kind"] for event in events] == ["execution.prepared"]
    pipeline = (await client.get("/api/v1/pipeline")).json()
    assert pipeline[0]["execution_state"] == "PREPARED"
    async with app.state.sessions() as db:
        assert len((await db.scalars(select(Execution))).all()) == 1
        assert len((await db.scalars(select(ExecutionEvent))).all()) == 1
