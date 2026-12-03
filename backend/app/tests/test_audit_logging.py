"""
Tests for tool call audit logging in ToolExecutor.

Covers:
- Audit log is written when AUDIT_TOOL_CALLS is True
- Audit log is skipped when AUDIT_TOOL_CALLS is False
- user_query is included in audit metadata
- Audit log captures success and error states
"""

import json
import pytest
from dataclasses import dataclass
from typing import Any, Dict, Optional
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.tool_executor import ToolExecutor, ToolExecutionResult
from app.models.usage_log import UsageLog, UsageType
from app.agents.base import AgentResponse


@dataclass
class FakeToolCall:
    id: str = "call_audit_001"
    name: str = "asaas_get_balance"
    arguments: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        if self.arguments is None:
            self.arguments = {}


def _make_executor(db, agent_name="asaas", actions=None):
    """Create a ToolExecutor with a fake registry containing one agent."""
    fake_agent = MagicMock()
    fake_agent.name = agent_name
    fake_agent.display_name = "Asaas"
    fake_agent.get_capabilities.return_value = {
        "actions": actions or {"get_balance": {"category": "read", "description": "Get balance"}}
    }
    fake_agent.get_action_category.return_value = MagicMock(value="read")
    fake_agent.is_token_expired.return_value = False
    fake_agent.execute_action = AsyncMock(return_value=AgentResponse(
        success=True, data={"balance": 1000}, agent_name="asaas"
    ))

    registry = MagicMock()
    registry.get_agent.return_value = fake_agent
    registry.list_agents.return_value = [agent_name]

    return ToolExecutor(agent_registry=registry, db=db)


class TestAuditLogging:

    @pytest.mark.asyncio
    @patch("app.orchestrator.tool_executor.encryption_service")
    async def test_audit_log_written_when_enabled(self, mock_enc, db, create_user):
        """When AUDIT_TOOL_CALLS=True, a UsageLog row is created."""
        mock_enc.decrypt.return_value = "fake_api_key"

        from app.core.config import settings
        original = settings.AUDIT_TOOL_CALLS
        settings.AUDIT_TOOL_CALLS = True

        try:
            from app.models.api_credential import APICredential
            user = create_user()
            cred = APICredential(
                user_id=user.id,
                provider="asaas",
                encrypted_token="enc",
                is_active=True,
            )
            db.add(cred)
            db.flush()

            executor = _make_executor(db)
            executor.set_user_query("Qual meu saldo?")

            tool_call = FakeToolCall()
            user.current_workspace_id = None

            await executor.execute(user, [tool_call])

            logs = db.query(UsageLog).filter(
                UsageLog.usage_type == UsageType.AGENT_ACTION.value,
                UsageLog.user_id == user.id,
            ).all()
            assert len(logs) == 1
            log = logs[0]
            assert log.provider == "asaas"
            assert log.action == "get_balance"
            assert log.status == "success"

            extra = json.loads(log.extra_data)
            assert extra["user_query"] == "Qual meu saldo?"
            assert extra["tool_name"] == "asaas_get_balance"
        finally:
            settings.AUDIT_TOOL_CALLS = original

    @pytest.mark.asyncio
    @patch("app.orchestrator.tool_executor.encryption_service")
    async def test_audit_log_skipped_when_disabled(self, mock_enc, db, create_user):
        """When AUDIT_TOOL_CALLS=False, no UsageLog row is created."""
        mock_enc.decrypt.return_value = "fake_api_key"

        from app.core.config import settings
        original = settings.AUDIT_TOOL_CALLS
        settings.AUDIT_TOOL_CALLS = False

        try:
            from app.models.api_credential import APICredential
            user = create_user()
            cred = APICredential(
                user_id=user.id,
                provider="asaas",
                encrypted_token="enc",
                is_active=True,
            )
            db.add(cred)
            db.flush()

            executor = _make_executor(db)
            user.current_workspace_id = None

            await executor.execute(user, [FakeToolCall()])

            logs = db.query(UsageLog).filter(
                UsageLog.usage_type == UsageType.AGENT_ACTION.value,
                UsageLog.user_id == user.id,
            ).all()
            assert len(logs) == 0
        finally:
            settings.AUDIT_TOOL_CALLS = original

    @pytest.mark.asyncio
    @patch("app.orchestrator.tool_executor.encryption_service")
    async def test_audit_captures_error_state(self, mock_enc, db, create_user):
        """When tool execution fails, audit log captures error status."""
        mock_enc.decrypt.return_value = "fake_api_key"

        from app.core.config import settings
        original = settings.AUDIT_TOOL_CALLS
        settings.AUDIT_TOOL_CALLS = True

        try:
            from app.models.api_credential import APICredential
            user = create_user()
            cred = APICredential(
                user_id=user.id,
                provider="asaas",
                encrypted_token="enc",
                is_active=True,
            )
            db.add(cred)
            db.flush()

            executor = _make_executor(db)
            agent = executor.registry.get_agent("asaas")
            agent.execute_action = AsyncMock(return_value=AgentResponse(
                success=False, error="API timeout", agent_name="asaas"
            ))
            user.current_workspace_id = None

            await executor.execute(user, [FakeToolCall()])

            log = db.query(UsageLog).filter(
                UsageLog.usage_type == UsageType.AGENT_ACTION.value,
            ).first()
            assert log is not None
            assert log.status == "error"
            assert log.error_message == "API timeout"
        finally:
            settings.AUDIT_TOOL_CALLS = original

    def test_set_user_query_persists(self, db):
        """set_user_query stores the query for later use in audit."""
        executor = _make_executor(db)
        assert executor._current_user_query is None
        executor.set_user_query("Cancele a cobrança")
        assert executor._current_user_query == "Cancele a cobrança"

    def test_reset_session_keeps_user_query(self, db):
        """reset_session_context does NOT clear _current_user_query."""
        executor = _make_executor(db)
        executor.set_user_query("test query")
        executor.reset_session_context()
        assert executor._current_user_query == "test query"
