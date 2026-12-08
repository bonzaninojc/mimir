"""Local source indexing and durable, non-executing run preparation."""

import asyncio
import hashlib
import time
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from mimir.config import Settings
from mimir.live_pipeline import live_path, log_tail, read_json, utc, write_json
from mimir.models import (
    AuditEvent,
    Execution,
    ExecutionEvent,
    GateEvidence,
    MemorySource,
    PlanProposal,
    Repository,
)
from mimir.schemas import (
    ExecutionEventRead,
    ExecutionRead,
    GateEvidenceRead,
    IndexResult,
    MemoryRead,
    RepositoryRead,
    SourceMapping,
)
from mimir.source_memory import scan_repository, source_directory
from mimir.validation_snapshot import create_job, publish_job
from mimir.workflows import get_config


class Rejection(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


def router(settings: Settings, authorize, session) -> APIRouter:
    api = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])

    @api.put("/repositories/{repository_id}/source", response_model=RepositoryRead)
    async def map_source(repository_id: UUID, body: SourceMapping, db=Depends(session)):
        repo = await db.get(Repository, repository_id)
        if not repo:
            raise HTTPException(404, "Repositório não encontrado")
        await asyncio.to_thread(source_directory, settings.source_root, body.subpath)
        if repo.source_subpath != body.subpath:
            repo.source_subpath = body.subpath
            await db.execute(delete(MemorySource).where(MemorySource.repository_id == repo.id))
            db.add(
                AuditEvent(
                    kind="repository.source_mapped",
                    entity_id=repo.id,
                    payload={"subpath": body.subpath},
                )
            )
            await db.commit()
        return repo

    @api.post("/repositories/{repository_id}/index", response_model=IndexResult)
    async def index_source(repository_id: UUID, db=Depends(session)):
        repo = await db.get(Repository, repository_id)
        if not repo:
            raise HTTPException(404, "Repositório não encontrado")
        if not repo.source_subpath:
            raise HTTPException(422, "Vincule primeiro uma pasta local ao repositório")
        documents = await asyncio.to_thread(
            scan_repository, settings.source_root, repo.source_subpath
        )
        if not documents:
            raise HTTPException(
                422, "Nenhum arquivo de código ou documentação elegível foi encontrado"
            )
        existing = {
            row.path: row
            for row in (
                await db.scalars(select(MemorySource).where(MemorySource.repository_id == repo.id))
            ).all()
        }
        seen = set()
        created = updated = removed = 0
        now = datetime.now(UTC)
        for doc in documents:
            seen.add(doc["path"])
            row = existing.get(doc["path"])
            if row is None:
                db.add(MemorySource(repository_id=repo.id, indexed_at=now, **doc))
                created += 1
            elif row.sha256 != doc["sha256"]:
                row.sha256 = doc["sha256"]
                row.language = doc["language"]
                row.excerpt = doc["excerpt"]
                row.indexed_at = now
                updated += 1
        for path, row in existing.items():
            if path not in seen:
                await db.delete(row)
                removed += 1
        db.add(
            AuditEvent(
                kind="repository.indexed",
                entity_id=repo.id,
                payload={
                    "scanned": len(documents),
                    "created": created,
                    "updated": updated,
                    "removed": removed,
                },
            )
        )
        await db.commit()
        return IndexResult(
            scanned=len(documents), created=created, updated=updated, removed=removed
        )

    @api.get("/repositories/{repository_id}/memory", response_model=list[MemoryRead])
    async def memory(repository_id: UUID, db=Depends(session)):
        if not await db.get(Repository, repository_id):
            raise HTTPException(404, "Repositório não encontrado")
        return (
            await db.scalars(
                select(MemorySource)
                .where(MemorySource.repository_id == repository_id)
                .order_by(MemorySource.path)
                .limit(500)
            )
        ).all()

    @api.post("/plans/{plan_id}/executions", response_model=ExecutionRead, status_code=201)
    async def prepare_execution(plan_id: UUID, db=Depends(session)):
        plan = await db.scalar(
            select(PlanProposal).where(PlanProposal.id == plan_id).with_for_update()
        )
        if not plan:
            raise HTTPException(404, "Plano não encontrado")
        if not plan.approved_at:
            raise HTTPException(409, "Aprove o plano antes de preparar a execução")
        previous = await db.scalar(
            select(Execution)
            .where(Execution.plan_id == plan_id)
            .order_by(Execution.created_at.desc())
            .limit(1)
        )
        if previous:
            return previous
        config = await get_config(db)
        if not config.local_project_id:
            raise HTTPException(422, "Associe um projeto local na Configuração")
        repos = (
            await db.scalars(
                select(Repository).where(
                    Repository.project_id == config.local_project_id,
                    Repository.source_subpath != "",
                )
            )
        ).all()
        if not repos:
            raise HTTPException(422, "Vincule uma pasta local a um repositório do projeto")
        if len(repos) > 5:
            raise HTTPException(422, "Associe no máximo cinco repositórios à execução")
        count = await db.scalar(
            select(func.count())
            .select_from(MemorySource)
            .where(MemorySource.repository_id.in_([repo.id for repo in repos]))
        )
        if not count:
            raise HTTPException(422, "Indexe o repositório antes de preparar a execução")
        labels = [
            repo.name
            if sum(other.name == repo.name for other in repos) == 1
            else f"{repo.name} ({str(repo.id)[:8]})"
            for repo in repos
        ]
        now = datetime.now(UTC)
        execution = Execution(
            plan_id=plan.id,
            work_item_id=plan.work_item_id,
            state="PREPARED",
            blocked_reason="Executar build, lint e testes no runner isolado",
            checkpoint={
                "repository_ids": [str(repo.id) for repo in repos],
                "repository_names": labels,
                "indexed_files": count,
                "plan_steps": len(plan.content.get("steps", [])),
            },
            updated_at=now,
        )
        db.add(execution)
        await db.flush()
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.prepared",
                payload={"plan_id": str(plan.id), "indexed_files": count},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.prepared", entity_id=execution.id, payload={"plan_id": str(plan.id)}
            )
        )
        await db.commit()
        return execution

    @api.get("/executions", response_model=list[ExecutionRead])
    async def executions(db=Depends(session)):
        return (
            await db.scalars(select(Execution).order_by(Execution.created_at.desc()).limit(100))
        ).all()

    @api.get("/executions/{execution_id}", response_model=ExecutionRead)
    async def execution_detail(execution_id: UUID, db=Depends(session)):
        execution = await db.get(Execution, execution_id)
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        return execution

    @api.get("/executions/{execution_id}/gates", response_model=list[GateEvidenceRead])
    async def gate_evidence(execution_id: UUID, db=Depends(session)):
        if not await db.get(Execution, execution_id):
            raise HTTPException(404, "Execução não encontrada")
        return (
            await db.scalars(
                select(GateEvidence)
                .where(GateEvidence.execution_id == execution_id)
                .order_by(GateEvidence.attempt, GateEvidence.created_at)
                .limit(100)
            )
        ).all()

    @api.get("/executions/{execution_id}/live")
    async def execution_live(execution_id: UUID, db=Depends(session)):
        execution = await db.get(Execution, execution_id)
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        attempt = execution.attempt_count
        progress = (
            read_json(live_path(settings.gate_spool, str(execution_id), attempt, "progress.json"))
            if attempt and execution.state in {"VALIDATING", "PAUSED"}
            else {}
        )
        now = datetime.now(UTC)
        stopped_at = execution.paused_at or (
            execution.updated_at if execution.state in {"COMPLETED", "FAILED", "CANCELLED"} else now
        )
        elapsed = (
            max(
                0,
                int((utc(stopped_at) - utc(execution.started_at)).total_seconds())
                - execution.paused_seconds,
            )
            if execution.started_at
            else 0
        )
        return {
            "state": execution.state,
            "repository": str(progress.get("repository", ""))[:120],
            "gate": str(progress.get("gate", ""))[:40],
            "gate_status": str(progress.get("status", ""))[:40],
            "elapsed_seconds": elapsed,
            "log": log_tail(live_path(settings.gate_spool, str(execution_id), attempt, "log"))
            if attempt
            else "",
        }

    @api.post("/executions/{execution_id}/validate", response_model=ExecutionRead)
    async def validate_execution(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state not in {"PREPARED", "RECOVERY"}:
            raise HTTPException(409, "Execução não está pronta para validar")
        if execution.attempt_count >= 3:
            raise HTTPException(409, "Limite de três tentativas atingido")
        try:
            runner_age = time.time() - (settings.gate_spool / "runner-heartbeat").stat().st_mtime
        except OSError:
            runner_age = 999
        if runner_age > 30:
            raise HTTPException(503, "Runner de gates indisponível")
        ids = [UUID(value) for value in execution.checkpoint.get("repository_ids", [])]
        repos = [await db.get(Repository, repo_id) for repo_id in ids]
        if not repos or any(repo is None or not repo.source_subpath for repo in repos):
            raise HTTPException(422, "Repositórios locais da execução indisponíveis")
        labels = execution.checkpoint.get("repository_names") or [repo.name for repo in repos]
        if len(labels) != len(repos) or len(set(labels)) != len(labels):
            labels = [f"{repo.name} ({str(repo.id)[:8]})" for repo in repos]
        execution.checkpoint = {**execution.checkpoint, "repository_names": labels}
        attempt = execution.attempt_count + 1
        try:
            diff, digest, job = await asyncio.to_thread(
                create_job,
                settings.source_root,
                settings.gate_spool,
                str(execution.id),
                attempt,
                [
                    {"name": label, "subpath": repo.source_subpath}
                    for repo, label in zip(repos, labels, strict=True)
                ],
            )
        except (ValueError, OSError) as exc:
            raise HTTPException(422, str(exc)[:500]) from exc
        execution.attempt_count = attempt
        execution.checkpoint = {
            **execution.checkpoint,
            "robot_repositories": [
                entry["name"] for entry in job["repositories"] if entry["robot"]
            ],
        }
        execution.diff = diff
        execution.diff_sha256 = digest
        execution.review_verdict = ""
        execution.review_summary = ""
        execution.review_findings = []
        execution.state = "VALIDATING"
        execution.blocked_reason = "Build, lint e testes em execução isolada"
        execution.updated_at = datetime.now(UTC)
        execution.started_at = execution.started_at or execution.updated_at
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="gates.started",
                payload={"attempt": attempt, "diff_sha256": digest},
            )
        )
        db.add(
            AuditEvent(
                kind="gates.started",
                entity_id=execution.id,
                payload={"attempt": attempt, "diff_sha256": digest},
            )
        )
        await db.commit()
        try:
            await asyncio.to_thread(publish_job, settings.gate_spool, job)
        except OSError:
            execution.state = "BLOCKED"
            execution.blocked_reason = "Não foi possível enviar o job ao runner de gates"
            execution.updated_at = datetime.now(UTC)
            await db.commit()
        return execution

    @api.post("/executions/{execution_id}/pause", response_model=ExecutionRead)
    async def pause_execution(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state != "VALIDATING":
            raise HTTPException(409, "Somente gates em execução podem ser pausados")
        write_json(
            live_path(
                settings.gate_spool, str(execution_id), execution.attempt_count, "control.json"
            ),
            {"command": "pause"},
        )
        execution.state = "PAUSED"
        execution.paused_at = datetime.now(UTC)
        execution.updated_at = execution.paused_at
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.paused",
                payload={"attempt": execution.attempt_count},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.paused",
                entity_id=execution.id,
                payload={"attempt": execution.attempt_count},
            )
        )
        await db.commit()
        return execution

    @api.post("/executions/{execution_id}/resume", response_model=ExecutionRead)
    async def resume_execution(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state != "PAUSED":
            raise HTTPException(409, "Execução não está pausada")
        now = datetime.now(UTC)
        execution.paused_seconds += max(0, int((now - utc(execution.paused_at)).total_seconds()))
        execution.paused_at = None
        execution.state = "VALIDATING"
        execution.updated_at = now
        write_json(
            live_path(
                settings.gate_spool, str(execution_id), execution.attempt_count, "control.json"
            ),
            {"command": "run"},
        )
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.resumed",
                payload={"attempt": execution.attempt_count},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.resumed",
                entity_id=execution.id,
                payload={"attempt": execution.attempt_count},
            )
        )
        await db.commit()
        return execution

    @api.post("/executions/{execution_id}/cancel", response_model=ExecutionRead)
    async def cancel_execution(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state in {"COMPLETED", "CANCELLED", "FAILED"}:
            raise HTTPException(409, "Execução já encerrada")
        if execution.attempt_count:
            write_json(
                live_path(
                    settings.gate_spool, str(execution_id), execution.attempt_count, "control.json"
                ),
                {"command": "cancel"},
            )
        now = datetime.now(UTC)
        if execution.paused_at:
            execution.paused_seconds += max(
                0, int((now - utc(execution.paused_at)).total_seconds())
            )
            execution.paused_at = None
        execution.state = "CANCELLED"
        execution.blocked_reason = "Cancelada por você"
        execution.updated_at = now
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.cancelled",
                payload={"attempt": execution.attempt_count},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.cancelled",
                entity_id=execution.id,
                payload={"attempt": execution.attempt_count},
            )
        )
        await db.commit()
        return execution

    @api.post("/executions/{execution_id}/review/retry", response_model=ExecutionRead)
    async def retry_review(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state != "BLOCKED" or not execution.blocked_reason.startswith(
            ("Revisão", "Configure")
        ):
            raise HTTPException(409, "Revisão não está aguardando nova tentativa")
        execution.state = "REVIEWING"
        execution.blocked_reason = "Aguardando revisor independente"
        execution.updated_at = datetime.now(UTC)
        await db.commit()
        return execution

    @api.post("/executions/{execution_id}/approve", response_model=ExecutionRead)
    async def approve_execution(execution_id: UUID, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state != "AWAITING_APPROVAL" or execution.review_verdict != "approve":
            raise HTTPException(409, "Gates e revisão precisam aprovar antes da entrega")
        gates = (
            await db.scalars(
                select(GateEvidence).where(
                    GateEvidence.execution_id == execution.id,
                    GateEvidence.attempt == execution.attempt_count,
                )
            )
        ).all()
        if (
            len(gates)
            != 3 * len(execution.checkpoint.get("repository_ids", []))
            + len(execution.checkpoint.get("robot_repositories", []))
            or any(gate.status != "PASSED" for gate in gates)
            or hashlib.sha256(execution.diff.encode()).hexdigest() != execution.diff_sha256
        ):
            raise HTTPException(409, "Evidências ou hash do diff inválidos")
        execution.state = "COMPLETED"
        execution.blocked_reason = ""
        execution.approved_at = datetime.now(UTC)
        execution.updated_at = execution.approved_at
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.approved",
                payload={"diff_sha256": execution.diff_sha256},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.approved",
                entity_id=execution.id,
                payload={"diff_sha256": execution.diff_sha256},
            )
        )
        await db.commit()
        return execution

    @api.post("/executions/{execution_id}/reject", response_model=ExecutionRead)
    async def reject_execution(execution_id: UUID, body: Rejection, db=Depends(session)):
        execution = await db.scalar(
            select(Execution).where(Execution.id == execution_id).with_for_update()
        )
        if not execution:
            raise HTTPException(404, "Execução não encontrada")
        if execution.state != "AWAITING_APPROVAL":
            raise HTTPException(409, "Execução não aguarda aprovação")
        execution.state = "RECOVERY" if execution.attempt_count < 3 else "FAILED"
        execution.blocked_reason = (
            "Corrija os pontos rejeitados no checkout e valide novamente"
            if execution.state == "RECOVERY"
            else "Limite de três tentativas atingido"
        )
        execution.updated_at = datetime.now(UTC)
        db.add(
            ExecutionEvent(
                execution_id=execution.id,
                kind="execution.rejected",
                payload={"reason": body.reason},
            )
        )
        db.add(
            AuditEvent(
                kind="execution.rejected", entity_id=execution.id, payload={"reason": body.reason}
            )
        )
        await db.commit()
        return execution

    @api.get("/executions/{execution_id}/events", response_model=list[ExecutionEventRead])
    async def execution_events(execution_id: UUID, db=Depends(session)):
        if not await db.get(Execution, execution_id):
            raise HTTPException(404, "Execução não encontrada")
        return (
            await db.scalars(
                select(ExecutionEvent)
                .where(ExecutionEvent.execution_id == execution_id)
                .order_by(ExecutionEvent.created_at)
                .limit(500)
            )
        ).all()

    return api
