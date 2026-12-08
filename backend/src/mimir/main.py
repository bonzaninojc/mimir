import secrets
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from mimir.config import Settings, get_settings
from mimir.database import create_database
from mimir.health import readiness
from mimir.integration_api import router as integration_router
from mimir.integrations import IntegrationError
from mimir.memory_execution_api import router as memory_execution_router
from mimir.models import AuditEvent, Project, Repository
from mimir.schemas import (
    AuditRead,
    Health,
    ProjectCreate,
    ProjectRead,
    RepositoryCreate,
    RepositoryRead,
)
from mimir.workflow_api import router as workflow_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app):
        app.state.engine, app.state.sessions = create_database(settings)
        app.state.redis = Redis.from_url(settings.redis_url.get_secret_value())
        try:
            yield
        finally:
            await app.state.redis.aclose()
            await app.state.engine.dispose()

    app = FastAPI(title="Mimir API", version="0.3.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(request: Request, exc: SQLAlchemyError):
        return JSONResponse(status_code=503, content={"detail": "Banco de dados indisponível"})

    @app.exception_handler(IntegrationError)
    async def integration_error(request: Request, exc: IntegrationError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message})

    bearer = HTTPBearer(auto_error=False)

    async def authorize(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        token = settings.api_token.get_secret_value()
        if len(token) < 32:
            raise HTTPException(503, "Configure MIMIR_API_TOKEN com pelo menos 32 caracteres")
        if not credentials or not secrets.compare_digest(credentials.credentials, token):
            raise HTTPException(401, "Token inválido", headers={"WWW-Authenticate": "Bearer"})

    async def session(request: Request):
        async with request.app.state.sessions() as db:
            yield db

    @app.get("/health/live", response_model=Health)
    async def live():
        return Health(status="ok", checks={"api": "ok"})

    @app.get("/health/ready", response_model=Health)
    async def ready(request: Request, response: Response):
        checks = await readiness(
            request.app.state.engine,
            request.app.state.redis,
            settings.dependency_timeout,
            settings.gate_spool,
        )
        healthy = all(v == "ok" for v in checks.values())
        response.status_code = 200 if healthy else 503
        return Health(status="ok" if healthy else "degraded", checks=checks)

    protected = [Depends(authorize)]

    @app.get("/api/v1/projects", response_model=list[ProjectRead], dependencies=protected)
    async def projects(db=Depends(session)):
        return (
            await db.scalars(select(Project).order_by(Project.created_at.desc()).limit(100))
        ).all()

    @app.post(
        "/api/v1/projects", response_model=ProjectRead, status_code=201, dependencies=protected
    )
    async def create_project(body: ProjectCreate, db=Depends(session)):
        project = Project(**body.model_dump())
        db.add(project)
        try:
            await db.flush()
            db.add(AuditEvent(kind="project.created", entity_id=project.id, payload={}))
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "Já existe um projeto com esse nome") from None
        return project

    @app.get(
        "/api/v1/projects/{project_id}/repositories",
        response_model=list[RepositoryRead],
        dependencies=protected,
    )
    async def repositories(project_id: UUID, db=Depends(session)):
        if not await db.get(Project, project_id):
            raise HTTPException(404, "Projeto não encontrado")
        return (
            await db.scalars(
                select(Repository)
                .where(Repository.project_id == project_id)
                .order_by(Repository.created_at.desc())
                .limit(100)
            )
        ).all()

    @app.post(
        "/api/v1/projects/{project_id}/repositories",
        response_model=RepositoryRead,
        status_code=201,
        dependencies=protected,
    )
    async def create_repository(project_id: UUID, body: RepositoryCreate, db=Depends(session)):
        if not await db.get(Project, project_id):
            raise HTTPException(404, "Projeto não encontrado")
        repository = Repository(project_id=project_id, **body.model_dump())
        db.add(repository)
        try:
            await db.flush()
            db.add(
                AuditEvent(
                    kind="repository.created",
                    entity_id=repository.id,
                    payload={"project_id": str(project_id)},
                )
            )
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "Repositório já cadastrado neste projeto") from None
        return repository

    @app.get("/api/v1/audit", response_model=list[AuditRead], dependencies=protected)
    async def audit(db=Depends(session)):
        return (
            await db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(100))
        ).all()

    app.include_router(integration_router(settings, authorize, session))
    app.include_router(workflow_router(settings, authorize, session))
    app.include_router(memory_execution_router(settings, authorize, session))
    return app


app = create_app()
