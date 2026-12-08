import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Identity:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class Project(Identity, Base):
    __tablename__ = "projects"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")


class Repository(Identity, Base):
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("project_id", "url", name="uq_repository_project_url"),)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2048))
    default_branch: Mapped[str] = mapped_column(String(255))
    source_subpath: Mapped[str] = mapped_column(String(255), default="")


class AuditEvent(Identity, Base):
    __tablename__ = "audit_events"
    kind: Mapped[str] = mapped_column(String(120))
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )


class IntegrationConfig(Base):
    __tablename__ = "integration_config"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    organization: Mapped[str] = mapped_column(String(120), default="")
    azure_project: Mapped[str] = mapped_column(String(120), default="")
    local_project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    azure_pat_encrypted: Mapped[str] = mapped_column(Text, default="")
    telegram_token_encrypted: Mapped[str] = mapped_column(Text, default="")
    telegram_chat_id: Mapped[str] = mapped_column(String(40), default="")
    ollama_base_url: Mapped[str] = mapped_column(
        String(255), default="http://host.docker.internal:11434"
    )
    planner_model: Mapped[str] = mapped_column(String(255), default="")
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=120)
    initial_sync_done: Mapped[bool] = mapped_column(Boolean, default=False)


class WorkItem(Identity, Base):
    __tablename__ = "work_items"
    external_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    revision: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="")
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(120), default="")
    item_type: Mapped[str] = mapped_column(String(120), default="")
    priority: Mapped[int | None] = mapped_column(Integer, nullable=True)
    iteration: Mapped[str] = mapped_column(String(500), default="")
    assigned_to: Mapped[str] = mapped_column(String(255), default="")
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relations: Mapped[list] = mapped_column(JSON, default=list)


class WorkItemSnapshot(Identity, Base):
    __tablename__ = "work_item_snapshots"
    __table_args__ = (
        UniqueConstraint("work_item_id", "revision", name="uq_snapshot_item_revision"),
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("work_items.id", ondelete="CASCADE"), index=True
    )
    revision: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)


class PlanProposal(Identity, Base):
    __tablename__ = "plan_proposals"
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("work_items.id", ondelete="CASCADE"), index=True
    )
    model: Mapped[str] = mapped_column(String(255))
    content: Mapped[dict] = mapped_column(JSON)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentDefinition(Identity, Base):
    __tablename__ = "agent_definitions"
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(255), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class RefinementProposal(Identity, Base):
    __tablename__ = "refinement_proposals"
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("work_items.id", ondelete="CASCADE"), index=True
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_definitions.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(255))
    content: Mapped[dict] = mapped_column(JSON)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class MemorySource(Identity, Base):
    __tablename__ = "memory_sources"
    __table_args__ = (UniqueConstraint("repository_id", "path", name="uq_memory_repository_path"),)
    repository_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(1000))
    sha256: Mapped[str] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(40), default="")
    excerpt: Mapped[str] = mapped_column(Text)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Execution(Identity, Base):
    __tablename__ = "executions"
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_proposals.id", ondelete="RESTRICT"), index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("work_items.id", ondelete="RESTRICT"), index=True
    )
    state: Mapped[str] = mapped_column(String(40))
    blocked_reason: Mapped[str] = mapped_column(String(500), default="")
    checkpoint: Mapped[dict] = mapped_column(JSON, default=dict)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    diff: Mapped[str] = mapped_column(Text, default="")
    diff_sha256: Mapped[str] = mapped_column(String(64), default="")
    review_verdict: Mapped[str] = mapped_column(String(40), default="")
    review_summary: Mapped[str] = mapped_column(Text, default="")
    review_findings: Mapped[list] = mapped_column(JSON, default=list)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_seconds: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExecutionEvent(Identity, Base):
    __tablename__ = "execution_events"
    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("executions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class GateEvidence(Identity, Base):
    __tablename__ = "gate_evidence"
    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("executions.id", ondelete="CASCADE"), index=True
    )
    attempt: Mapped[int] = mapped_column(Integer)
    repository: Mapped[str] = mapped_column(String(120))
    gate: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40))
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[str] = mapped_column(Text, default="")


class NotificationOutbox(Identity, Base):
    __tablename__ = "notification_outbox"
    dedupe_key: Mapped[str] = mapped_column(String(255), unique=True)
    kind: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(String(4000))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    last_error: Mapped[str] = mapped_column(String(120), default="")
