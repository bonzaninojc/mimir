import re
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=10000)


class TimestampRead(BaseModel):
    @field_validator(
        "created_at",
        "updated_at",
        "indexed_at",
        "approved_at",
        "rejected_at",
        "changed_at",
        check_fields=False,
    )
    @classmethod
    def utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ProjectRead(ProjectCreate, TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime


class RepositoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(max_length=2048)
    default_branch: str = Field(default="main", min_length=1, max_length=255)

    @field_validator("url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Use URL HTTPS sem credenciais, query ou fragmento")
        return value.rstrip("/")

    @field_validator("default_branch")
    @classmethod
    def safe_branch(cls, value: str) -> str:
        if (
            not re.fullmatch(r"[A-Za-z0-9_/-]+(?:\.[A-Za-z0-9_/-]+)*", value)
            or ".." in value
            or "//" in value
            or value.startswith("/")
            or value.endswith(("/", ".lock"))
        ):
            raise ValueError("Branch inválida")
        return value


class RepositoryRead(RepositoryCreate, TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    created_at: datetime
    source_subpath: str


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, Literal["ok", "unavailable"]]


class AuditRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: str
    entity_id: UUID
    payload: dict
    created_at: datetime


class IntegrationConfigUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    organization: str = Field(default="", max_length=120, pattern=r"^[A-Za-z0-9-]*$")
    azure_project: str = Field(default="", max_length=120)
    local_project_id: UUID | None = None
    azure_pat: str | None = Field(default=None, max_length=2048)
    telegram_bot_token: str | None = Field(default=None, max_length=255)
    telegram_chat_id: str = Field(default="", max_length=40, pattern=r"^(?:|-[0-9]+|[0-9]+)$")
    ollama_base_url: str = Field(default="http://host.docker.internal:11434", max_length=255)
    planner_model: str = Field(default="", max_length=255)
    auto_sync: bool = False
    sync_interval_seconds: int = Field(default=120, ge=30, le=3600)


class IntegrationConfigRead(BaseModel):
    organization: str
    azure_project: str
    local_project_id: UUID | None
    azure_pat_configured: bool
    telegram_bot_configured: bool
    telegram_chat_id: str
    ollama_base_url: str
    planner_model: str
    auto_sync: bool
    sync_interval_seconds: int
    initial_sync_done: bool


class WorkItemRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    external_id: int
    revision: int
    title: str
    description: str
    acceptance_criteria: str
    state: str
    item_type: str
    priority: int | None
    iteration: str
    assigned_to: str
    changed_at: datetime | None
    relations: list[dict]
    created_at: datetime


class PlanRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_item_id: UUID
    model: str
    content: dict
    approved_at: datetime | None
    created_at: datetime


class SyncResult(BaseModel):
    scanned: int
    created: int
    updated: int
    notifications_queued: int


class TelegramChat(BaseModel):
    id: str
    name: str


class MessageResult(BaseModel):
    delivered: bool


class NotificationSummary(BaseModel):
    pending: int
    sent: int
    failed: int
    recent_errors: list[str]


class RelatedCard(BaseModel):
    external_id: int
    title: str
    state: str
    item_type: str
    relation_type: str


class AgentWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=120)
    instructions: str = Field(min_length=10, max_length=20000)
    model: str = Field(default="", max_length=255)
    enabled: bool = True


class AgentRead(AgentWrite, TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class RefinementDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(min_length=1, max_length=2000)
    confirmed: list[str] = Field(default_factory=list, max_length=30)
    assumptions: list[str] = Field(default_factory=list, max_length=30)
    functional_requirements: list[str] = Field(default_factory=list, max_length=30)
    nonfunctional_requirements: list[str] = Field(default_factory=list, max_length=30)
    missing_information: list[str] = Field(default_factory=list, max_length=30)
    questions: list[str] = Field(default_factory=list, max_length=30)
    risks: list[str] = Field(default_factory=list, max_length=30)
    suggested_acceptance: list[str] = Field(default_factory=list, max_length=30)
    technical_tasks: list[str] = Field(default_factory=list, max_length=30)
    dependencies: list[str] = Field(default_factory=list, max_length=30)
    test_strategy: list[str] = Field(min_length=1, max_length=30)


class RefinementRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_item_id: UUID
    agent_id: UUID | None
    model: str
    content: dict
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PipelineCard(BaseModel):
    card_id: UUID
    external_id: int
    title: str
    azure_state: str
    stage: Literal[
        "received", "refinement", "planning", "development", "validation", "review", "delivery"
    ]
    refinement_status: Literal["none", "proposed", "approved", "rejected"]
    plan_status: Literal["none", "proposed", "approved"]
    blocker: str
    updated_at: datetime
    plan_id: UUID | None = None
    execution_id: UUID | None = None
    execution_state: str | None = None


class SourceMapping(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    subpath: str = Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class MemoryRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    repository_id: UUID
    path: str
    sha256: str
    language: str
    excerpt: str
    indexed_at: datetime
    created_at: datetime


class IndexResult(BaseModel):
    scanned: int
    created: int
    updated: int
    removed: int


class ExecutionRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    plan_id: UUID
    work_item_id: UUID
    state: str
    blocked_reason: str
    checkpoint: dict
    attempt_count: int
    diff: str
    diff_sha256: str
    review_verdict: str
    review_summary: str
    review_findings: list
    approved_at: datetime | None
    started_at: datetime | None
    paused_at: datetime | None
    paused_seconds: int
    created_at: datetime
    updated_at: datetime


class GateEvidenceRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    execution_id: UUID
    attempt: int
    repository: str
    gate: str
    status: str
    exit_code: int | None
    duration_ms: int
    log: str
    created_at: datetime


class ExecutionEventRead(TimestampRead):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    execution_id: UUID
    kind: str
    payload: dict
    created_at: datetime
