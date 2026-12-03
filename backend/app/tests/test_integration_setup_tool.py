"""
Tests for start_integration_setup internal tool.

Pós-F2: lógica migrada para IntegrationSetupHandler em
app/orchestrator/internal_tools/integration_setup.py.

Cobre:
- Listing available providers (no provider specified)
- Generating connect link (provider specified) — bypass_llm_synthesis=True
- Already-active provider — bypass_llm_synthesis=False
- Unknown provider
- All providers already configured
- ToolExecutor dispatch via _execute_internal_tool
- AgenticLoop bypass via bypass_llm_synthesis flag
"""

import pytest
from dataclasses import dataclass
from typing import Any, Dict, Optional
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.tool_executor import ToolExecutor
from app.orchestrator.internal_tools import InternalToolContext
from app.orchestrator.internal_tools.integration_setup import IntegrationSetupHandler


# ─── Helpers ────────────────────────────────────────────────────

@dataclass
class FakeToolCall:
    """Minimal tool call for testing."""
    id: str = "call_001"
    name: str = "start_integration_setup"
    arguments: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        if self.arguments is None:
            self.arguments = {}


class FakeAgent:
    def __init__(self, name: str, display_name: str, description: str):
        self.name = name
        self.display_name = display_name
        self.description = description


def _make_registry(agents: Dict[str, FakeAgent]) -> MagicMock:
    registry = MagicMock()
    registry.get_agent.side_effect = lambda name: agents.get(name)
    registry.list_agents.return_value = list(agents.keys())
    return registry


CATALOG_AGENTS = {
    "asaas": FakeAgent("asaas", "Asaas", "Gestão de cobranças"),
    "google_calendar": FakeAgent("google_calendar", "Google Calendar", "Gestão de agenda"),
    "slack": FakeAgent("slack", "Slack", "Mensageria"),
}


def _make_ctx(db, user, args=None) -> InternalToolContext:
    return InternalToolContext(user=user, tool_args=args or {}, db=db)


@pytest.fixture
def executor(db):
    registry = _make_registry(CATALOG_AGENTS)
    return ToolExecutor(agent_registry=registry, db=db)


# ─── Tests: list providers (no provider param) ─────────────────

class TestListProviders:

    def test_lists_all_when_none_active(self, db):
        """With no active credentials, all providers are listed."""
        user = MagicMock(id=999)
        handler = IntegrationSetupHandler()

        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                ctx = _make_ctx(db, user, args={})
                result = handler.execute(ctx)

        assert result.success is True
        assert result.data["status"] == "providers_listed"
        names = [p["name"] for p in result.data["available_providers"]]
        assert "asaas" in names
        assert "google_calendar" in names

    def test_excludes_active_providers(self, db, create_user):
        """Active providers are excluded from the list."""
        from app.models.api_credential import APICredential

        user = create_user()
        db.add(APICredential(user_id=user.id, provider="asaas", encrypted_token="x", is_active=True))
        db.flush()

        handler = IntegrationSetupHandler()
        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result = handler.execute(_make_ctx(db, user))

        names = [p["name"] for p in result.data["available_providers"]]
        assert "asaas" not in names
        assert "google_calendar" in names

    def test_all_configured_returns_message(self, db, create_user):
        """When all providers are active, returns all_configured status."""
        from app.models.api_credential import APICredential

        user = create_user()
        for provider in CATALOG_AGENTS:
            db.add(APICredential(user_id=user.id, provider=provider, encrypted_token="x", is_active=True))
        db.flush()

        handler = IntegrationSetupHandler()
        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result = handler.execute(_make_ctx(db, user))

        assert result.data["status"] == "all_configured"


# ─── Tests: specific provider ──────────────────────────────────

class TestSpecificProvider:

    @patch("app.orchestrator.internal_tools.integration_setup.generate_connect_link")
    def test_generates_link_for_valid_provider(self, mock_gen, db):
        mock_gen.return_value = ("Setup msg with link", "token-123")
        user = MagicMock(id=999)
        handler = IntegrationSetupHandler()

        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result = handler.execute(_make_ctx(db, user, args={"provider": "google_calendar"}))

        assert result.success is True
        assert result.data["status"] == "link_generated"
        assert result.data["token_id"] == "token-123"
        assert result.bypass_llm_synthesis is True
        assert result.user_message == "Setup msg with link"

    def test_unknown_provider_returns_error(self, db):
        user = MagicMock(id=999)
        handler = IntegrationSetupHandler()

        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result = handler.execute(_make_ctx(db, user, args={"provider": "nubank"}))

        assert result.success is False
        assert "nubank" in result.error.lower()

    def test_already_active_provider(self, db, create_user):
        from app.models.api_credential import APICredential

        user = create_user()
        db.add(APICredential(user_id=user.id, provider="asaas", encrypted_token="x", is_active=True))
        db.flush()

        handler = IntegrationSetupHandler()
        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result = handler.execute(_make_ctx(db, user, args={"provider": "asaas"}))

        assert result.success is True
        assert result.data["status"] == "already_active"
        assert result.bypass_llm_synthesis is False


# ─── Tests: internal tool dispatch ─────────────────────────────

class TestInternalToolDispatch:

    @pytest.mark.asyncio
    async def test_internal_tool_bypasses_credential_flow(self, executor):
        """start_integration_setup should not require credentials."""
        user = MagicMock(id=999)
        tool_call = FakeToolCall(arguments={})

        with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
            mock_reg.return_value = _make_registry(CATALOG_AGENTS)
            with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value=None):
                result, provenance = await executor._execute_single(user, tool_call)

        assert result.success is True
        assert provenance is None

    @pytest.mark.asyncio
    async def test_unknown_internal_tool_returns_error(self, executor):
        """Unknown internal tool name returns error."""
        from app.orchestrator.tool_executor import ToolExecutionResult

        class ErrorHandler:
            tool_name = "bogus_internal"
            def execute(self, ctx):
                return ToolExecutionResult(
                    tool_name="bogus_internal", success=False,
                    error="Unknown internal tool: bogus_internal"
                )

        executor._internal_handlers["bogus_internal"] = ErrorHandler()
        try:
            user = MagicMock(id=999)
            tool_call = FakeToolCall(name="bogus_internal")
            result, _ = await executor._execute_single(user, tool_call)
            assert result.success is False
            assert "Unknown internal tool" in result.error
        finally:
            executor._internal_handlers.pop("bogus_internal", None)


# ─── Tests: AgenticLoop bypass ─────────────────────────────────

class TestBypassBehavior:

    def _make_tool_call(self, name="start_integration_setup", args=None):
        tc = MagicMock()
        tc.id = "tc_bypass_001"
        tc.name = name
        tc.arguments = args or {}
        return tc

    def _make_llm_response(self, tool_calls=None, content=""):
        resp = MagicMock()
        resp.content = content
        resp.tool_calls = tool_calls or []
        resp.usage = {"input_tokens": 10, "output_tokens": 5}
        resp.model = "test-model"
        return resp

    @pytest.mark.asyncio
    async def test_loop_bypasses_synthesis_on_link_generated(self):
        """
        Quando result.bypass_llm_synthesis=True, o loop termina imediatamente com
        terminated_reason='bypass_llm_synthesis' sem chamar LLM novamente.
        """
        from app.orchestrator.agentic_loop import AgenticLoop, LoopConfig
        from app.orchestrator.tool_executor import ToolExecutionBatchResult, ToolExecutionResult
        from app.verification.data_provenance import DataProvenance

        tool_message = "Para conectar o Asaas, acesse: https://app.stackpilot.com/connect/real-token-id"
        tc = self._make_tool_call()

        llm = MagicMock()
        llm.provider_name = "openai"
        llm.model = "test-model"
        llm.generate = AsyncMock(return_value=self._make_llm_response(tool_calls=[tc]))

        tool_executor = MagicMock()
        tool_executor.reset_session_context = MagicMock()
        tool_executor.execute = AsyncMock(return_value=ToolExecutionBatchResult(
            results=[
                ToolExecutionResult(
                    tool_name="start_integration_setup",
                    success=True,
                    data={"status": "link_generated", "message": tool_message},
                    bypass_llm_synthesis=True,
                    user_message=tool_message,
                )
            ],
            provenance=DataProvenance(),
            trace_steps=[],
        ))

        loop = AgenticLoop(llm=llm, tool_executor=tool_executor, config=LoopConfig())
        from app.llm.base import LLMMessage
        result = await loop.run(
            messages=[LLMMessage(role="user", content="Quero conectar o Asaas")],
            tools=[],
            user=MagicMock(id=1),
        )

        assert result.terminated_reason == "bypass_llm_synthesis"
        assert result.content == tool_message
        assert llm.generate.call_count == 1

    @pytest.mark.asyncio
    async def test_loop_does_not_bypass_on_providers_listed(self):
        """
        Quando bypass_llm_synthesis=False, o loop continua para síntese do LLM.
        """
        from app.orchestrator.agentic_loop import AgenticLoop, LoopConfig
        from app.orchestrator.tool_executor import ToolExecutionBatchResult, ToolExecutionResult
        from app.verification.data_provenance import DataProvenance

        tc = self._make_tool_call()
        final_response = "Aqui estão as integrações disponíveis: 1. Asaas 2. Google Calendar"

        llm = MagicMock()
        llm.provider_name = "openai"
        llm.model = "test-model"
        llm.generate = AsyncMock(side_effect=[
            self._make_llm_response(tool_calls=[tc]),
            self._make_llm_response(content=final_response),
        ])

        tool_executor = MagicMock()
        tool_executor.reset_session_context = MagicMock()
        tool_executor.execute = AsyncMock(return_value=ToolExecutionBatchResult(
            results=[
                ToolExecutionResult(
                    tool_name="start_integration_setup",
                    success=True,
                    data={"status": "providers_listed", "message": "1. Asaas\n2. Google Calendar"},
                    bypass_llm_synthesis=False,
                )
            ],
            provenance=DataProvenance(),
            trace_steps=[],
        ))

        loop = AgenticLoop(llm=llm, tool_executor=tool_executor, config=LoopConfig())
        from app.llm.base import LLMMessage
        result = await loop.run(
            messages=[LLMMessage(role="user", content="Quais integrações posso configurar?")],
            tools=[],
            user=MagicMock(id=1),
        )

        assert result.terminated_reason == "natural"
        assert result.content == final_response
        assert llm.generate.call_count == 2
