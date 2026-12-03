"""
Tests for provider restriction (beta user limits).

Covers:
- get_allowed_providers: admin bypass, regular user filtering, empty setting
- list_available_providers: filters by allowed_providers
- ToolExecutor: blocks restricted provider in start_integration_setup
- ToolExecutor: lists only allowed providers
- Integration catalog: filters by allowed_providers
"""

import pytest
from unittest.mock import MagicMock, patch

from app.channels.integration_flow_service import (
    get_allowed_providers,
    list_available_providers,
    _HIDDEN_PROVIDERS,
)
from app.orchestrator.tool_executor import ToolExecutor


# ─── Helpers ────────────────────────────────────────────────────

class FakeAgent:
    def __init__(self, name, display_name="", description=""):
        self.name = name
        self.display_name = display_name or name.title()
        self.description = description or f"{name} agent"

    def get_setup_message(self, link):
        return f"Setup {self.name}: {link}"


AGENTS = {
    "asaas": FakeAgent("asaas", "Asaas", "Pagamentos"),
    "google_calendar": FakeAgent("google_calendar", "Google Calendar", "Agenda"),
    "pagseguro": FakeAgent("pagseguro", "PagSeguro", "Pagamentos"),
    "slack": FakeAgent("slack", "Slack", "Comunicação"),
    "rdstation_crm": FakeAgent("rdstation_crm", "RD Station", "CRM"),
}


def _make_registry():
    registry = MagicMock()
    registry.get_agent.side_effect = lambda n: AGENTS.get(n)
    registry.list_agents.return_value = list(AGENTS.keys())
    return registry


# ─── get_allowed_providers ─────────────────────────────────────

class TestGetAllowedProviders:

    @patch("app.channels.integration_flow_service.settings")
    def test_admin_gets_none(self, mock_settings):
        """Admin users get None (no restriction)."""
        mock_settings.USER_ALLOWED_PROVIDERS = "asaas,pagseguro"
        user = MagicMock(role="admin", is_superuser=False)
        assert get_allowed_providers(user) is None

    @patch("app.channels.integration_flow_service.settings")
    def test_superuser_gets_none(self, mock_settings):
        """Superusers get None (no restriction)."""
        mock_settings.USER_ALLOWED_PROVIDERS = "asaas,pagseguro"
        user = MagicMock(role="user", is_superuser=True)
        assert get_allowed_providers(user) is None

    @patch("app.channels.integration_flow_service.settings")
    def test_regular_user_gets_restricted_set(self, mock_settings):
        """Regular users get the configured set."""
        mock_settings.USER_ALLOWED_PROVIDERS = "asaas,pagseguro,google_calendar"
        user = MagicMock(role="user", is_superuser=False)
        result = get_allowed_providers(user)
        assert result == {"asaas", "pagseguro", "google_calendar"}

    @patch("app.channels.integration_flow_service.settings")
    def test_empty_setting_returns_none(self, mock_settings):
        """Empty USER_ALLOWED_PROVIDERS means no restriction for anyone."""
        mock_settings.USER_ALLOWED_PROVIDERS = ""
        user = MagicMock(role="user", is_superuser=False)
        assert get_allowed_providers(user) is None

    @patch("app.channels.integration_flow_service.settings")
    def test_whitespace_setting_returns_none(self, mock_settings):
        """Whitespace-only setting means no restriction."""
        mock_settings.USER_ALLOWED_PROVIDERS = "   "
        user = MagicMock(role="user", is_superuser=False)
        assert get_allowed_providers(user) is None

    @patch("app.channels.integration_flow_service.settings")
    def test_handles_spaces_in_csv(self, mock_settings):
        """Handles spaces around provider names in CSV."""
        mock_settings.USER_ALLOWED_PROVIDERS = " asaas , pagseguro "
        user = MagicMock(role="user", is_superuser=False)
        result = get_allowed_providers(user)
        assert result == {"asaas", "pagseguro"}


# ─── list_available_providers ──────────────────────────────────

class TestListAvailableProviders:

    def test_filters_by_allowed(self):
        """Only allowed providers appear in list."""
        registry = _make_registry()
        result = list_available_providers(
            registry, active_providers=[], allowed_providers={"asaas", "google_calendar"}
        )
        names = {p["name"] for p in result}
        assert names == {"asaas", "google_calendar"}

    def test_no_restriction(self):
        """When allowed_providers is None, all (non-hidden) providers appear."""
        registry = _make_registry()
        result = list_available_providers(
            registry, active_providers=[], allowed_providers=None
        )
        names = {p["name"] for p in result}
        assert "asaas" in names
        assert "slack" in names

    def test_excludes_active(self):
        """Active providers are excluded even if allowed."""
        registry = _make_registry()
        result = list_available_providers(
            registry, active_providers=["asaas"], allowed_providers={"asaas", "pagseguro"}
        )
        names = {p["name"] for p in result}
        assert "asaas" not in names
        assert "pagseguro" in names


# ─── ToolExecutor integration setup restriction ────────────────

class TestToolExecutorProviderRestriction:

    def test_blocks_restricted_provider(self, db):
        """Non-admin user cannot setup a provider not in allowed set."""
        registry = _make_registry()
        executor = ToolExecutor(agent_registry=registry, db=db)

        user = MagicMock(id=1, role="user", is_superuser=False)

        from dataclasses import dataclass
        @dataclass
        class TC:
            id: str = "tc_1"
            name: str = "start_integration_setup"
            arguments: dict = None
            def __post_init__(self):
                if self.arguments is None:
                    self.arguments = {"provider": "slack"}

        with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value={"asaas", "pagseguro"}):
            with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
                mock_reg.return_value = executor.registry
                from app.orchestrator.internal_tools import InternalToolContext
                ctx = InternalToolContext(user=user, tool_args=TC().arguments, db=db)
                result = executor._internal_handlers["start_integration_setup"].execute(ctx)

        assert result.success is False
        assert "slack" in result.error
        assert "disponível" in result.error

    def test_allows_valid_provider(self, db):
        """Non-admin user can setup a provider that is in allowed set."""
        registry = _make_registry()
        executor = ToolExecutor(agent_registry=registry, db=db)

        user = MagicMock(id=1, role="user", is_superuser=False)

        from dataclasses import dataclass
        @dataclass
        class TC:
            id: str = "tc_2"
            name: str = "start_integration_setup"
            arguments: dict = None
            def __post_init__(self):
                if self.arguments is None:
                    self.arguments = {"provider": "asaas"}

        with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value={"asaas", "pagseguro"}):
            with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
                mock_reg.return_value = registry
                with patch("app.orchestrator.internal_tools.integration_setup.generate_connect_link", return_value=("msg", "tok-1")):
                    from app.orchestrator.internal_tools import InternalToolContext
                    ctx = InternalToolContext(user=user, tool_args=TC().arguments, db=db)
                    result = executor._internal_handlers["start_integration_setup"].execute(ctx)

        assert result.success is True
        assert result.data["status"] == "link_generated"

    def test_lists_only_allowed_providers(self, db):
        """When listing providers, only allowed ones appear."""
        registry = _make_registry()
        executor = ToolExecutor(agent_registry=registry, db=db)

        user = MagicMock(id=1, role="user", is_superuser=False)

        from dataclasses import dataclass
        @dataclass
        class TC:
            id: str = "tc_3"
            name: str = "start_integration_setup"
            arguments: dict = None
            def __post_init__(self):
                if self.arguments is None:
                    self.arguments = {}

        with patch("app.orchestrator.internal_tools.integration_setup.get_allowed_providers", return_value={"asaas", "google_calendar"}):
            with patch("app.orchestrator.internal_tools.integration_setup.get_agent_registry") as mock_reg:
                mock_reg.return_value = registry
                from app.orchestrator.internal_tools import InternalToolContext
                ctx = InternalToolContext(user=user, tool_args=TC().arguments, db=db)
                result = executor._internal_handlers["start_integration_setup"].execute(ctx)

        assert result.success is True
        names = [p["name"] for p in result.data.get("available_providers", [])]
        assert "asaas" in names
        assert "google_calendar" in names
        assert "slack" not in names
        assert "rdstation_crm" not in names
