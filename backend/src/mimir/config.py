from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MIMIR_", env_file=".env", extra="ignore")
    database_url: SecretStr = SecretStr("postgresql+asyncpg://mimir:mimir@localhost:5432/mimir")
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    api_token: SecretStr = SecretStr("")
    encryption_key: SecretStr = SecretStr("")
    azure_sync_interval_seconds: int = Field(default=120, ge=30, le=3600)
    source_root: Path = Path("/source-repositories")
    gate_spool: Path = Path("/gate-spool")
    cors_origins: list[str] = ["http://localhost:3000"]
    dependency_timeout: float = Field(default=3, gt=0, le=30)
    worker_interval: float = Field(default=5, ge=1, le=30)
    worker_ttl: int = Field(default=20, ge=10, le=120)


@lru_cache
def get_settings() -> Settings:
    return Settings()
