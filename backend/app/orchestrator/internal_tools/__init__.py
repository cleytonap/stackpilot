"""Internal tools — tools que executam lógica determinística no backend, sem API externa."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from sqlalchemy.orm import Session

from app.models.user import User
from app.orchestrator.tool_executor import ToolExecutionResult


@dataclass
class InternalToolContext:
    """Contexto passado a um InternalToolHandler. Schema mínimo — não vaza
    estado do pipeline (provenance, messages). Handlers são puros sobre user
    + args + DB session."""
    user: User
    tool_args: dict
    db: Session


@runtime_checkable
class InternalToolHandler(Protocol):
    """Tool que executa lógica determinística no backend, sem API externa."""
    tool_name: str

    def execute(self, ctx: InternalToolContext) -> ToolExecutionResult: ...
