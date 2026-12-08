"""Interfaces das próximas fases; nenhuma integração simulada."""

from typing import Any, Protocol


class ModelProvider(Protocol):
    async def models(self) -> list[dict[str, Any]]: ...
    async def structured(self, role: str, context: str, schema: dict) -> dict: ...


class WorkItemConnector(Protocol):
    async def assigned(self, identity: str, filters: dict) -> list[dict]: ...


class ContextRetriever(Protocol):
    async def retrieve(self, repository_id: str, query: str, token_budget: int) -> list[dict]: ...


class GateRunner(Protocol):
    async def validate(self, execution_id: str, gate_id: str) -> dict: ...
