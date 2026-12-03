"""
Tests for V2 side-effect confirmation guardrail.

Covers:
- _is_confirmation(): token recognition (positive, negative, case, emoji)
- _check_side_effect_guard(): READ always allowed, CREATE/MODIFY/DELETE
  blocked without confirmation, allowed with confirmation
- to_tools(): [⚠️ SIDE-EFFECT] prefix in descriptions for side-effect tools,
  no prefix for READ tools
"""

import pytest
from unittest.mock import MagicMock
from typing import Any, Dict

from app.orchestrator.tool_executor import ToolExecutor, _is_confirmation
from app.agents.base import BaseAgent, AgentResponse
from app.models.ai_config import ActionCategory


# ─── Test agent ──────────────────────────────────────────────────


class FakeAgent(BaseAgent):
    name = "fake"
    display_name = "Fake Agent"
    description = "Test"
    version = "1.0.0"

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                "list_items": {"category": "read", "description": "List items", "parameters": {}},
                "create_item": {"category": "create", "description": "Create item", "parameters": {"name": "Name"}},
                "update_item": {"category": "modify", "description": "Update item", "parameters": {"id": "ID"}},
                "delete_item": {"category": "delete", "description": "Delete item", "parameters": {"id": "ID"}},
            }
        }

    async def execute_action(self, action, params, credentials):
        return AgentResponse(success=True, data={}, agent_name=self.name)

    def validate_credentials(self, credentials):
        return True


def _make_executor(db=None):
    registry = MagicMock()
    registry.get_agent.return_value = FakeAgent()
    registry.list_agents.return_value = ["fake"]
    return ToolExecutor(agent_registry=registry, db=db or MagicMock())


# ─── _is_confirmation ────────────────────────────────────────────


class TestIsConfirmation:

    def test_sim(self):
        assert _is_confirmation("sim")

    def test_yes(self):
        assert _is_confirmation("yes")

    def test_ok(self):
        assert _is_confirmation("ok")

    def test_confirmo(self):
        assert _is_confirmation("confirmo")

    def test_pode(self):
        assert _is_confirmation("pode")

    def test_thumbs_up_emoji(self):
        assert _is_confirmation("👍")

    def test_checkmark_emoji(self):
        assert _is_confirmation("✅")

    def test_single_number_1(self):
        assert _is_confirmation("1")

    def test_case_insensitive_SIM(self):
        assert _is_confirmation("SIM")

    def test_case_insensitive_YES(self):
        assert _is_confirmation("YES")

    def test_trailing_whitespace(self):
        assert _is_confirmation("  sim  ")

    def test_rejects_partial_match(self):
        """'sim, gostei' is not a bare confirmation token."""
        assert not _is_confirmation("sim, gostei do relatório")

    def test_rejects_nao(self):
        assert not _is_confirmation("não")

    def test_rejects_cancelar(self):
        assert not _is_confirmation("cancelar")

    def test_rejects_plain_query(self):
        assert not _is_confirmation("crie uma cobrança de 100 reais")

    def test_rejects_empty(self):
        assert not _is_confirmation("")

    def test_rejects_ajustar(self):
        assert not _is_confirmation("ajustar")


# ─── _check_side_effect_guard ────────────────────────────────────


class TestSideEffectGuard:

    def test_read_always_allowed(self):
        """READ actions bypass the guard regardless of last user message."""
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.READ,
            last_user_message="crie uma cobrança",  # non-confirmation
            tool_name="fake_list_items",
        )
        assert result is None

    def test_create_blocked_without_confirmation(self):
        """CREATE action is blocked when last message is not a confirmation."""
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.CREATE,
            last_user_message="crie uma cobrança de R$100",
            tool_name="fake_create_item",
        )
        assert result is not None
        assert result.success is True
        assert result.data["status"] == "confirmation_required"

    def test_create_allowed_with_confirmation(self):
        """CREATE action is allowed when last message is a confirmation token."""
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.CREATE,
            last_user_message="sim",
            tool_name="fake_create_item",
        )
        assert result is None

    def test_modify_blocked_without_confirmation(self):
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.MODIFY,
            last_user_message="cancele a cobrança",
            tool_name="fake_update_item",
        )
        assert result is not None
        assert result.data["status"] == "confirmation_required"

    def test_modify_allowed_with_confirmation(self):
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.MODIFY,
            last_user_message="confirmo",
            tool_name="fake_update_item",
        )
        assert result is None

    def test_delete_blocked_without_confirmation(self):
        """DELETE actions now require confirmation (not permanently blocked)."""
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.DELETE,
            last_user_message="delete o cliente",
            tool_name="fake_delete_item",
        )
        assert result is not None
        assert result.data["status"] == "confirmation_required"

    def test_delete_allowed_with_confirmation(self):
        """DELETE actions are allowed with explicit user confirmation."""
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.DELETE,
            last_user_message="sim",
            tool_name="fake_delete_item",
        )
        assert result is None

    def test_emoji_confirmation_allowed(self):
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.CREATE,
            last_user_message="👍",
            tool_name="fake_create_item",
        )
        assert result is None

    def test_uppercase_confirmation(self):
        executor = _make_executor()
        result = executor._check_side_effect_guard(
            category=ActionCategory.MODIFY,
            last_user_message="SIM",
            tool_name="fake_update_item",
        )
        assert result is None


# ─── to_tools() SIDE-EFFECT prefix ──────────────────────────────


class TestToToolsSideEffectPrefix:

    def test_read_tool_has_no_prefix(self):
        """READ tools must NOT have the [⚠️ SIDE-EFFECT] prefix."""
        agent = FakeAgent()
        tools = agent.to_tools()
        read_tool = next(t for t in tools if t["name"] == "fake_list_items")
        assert "[⚠️ SIDE-EFFECT]" not in read_tool["description"]
        assert read_tool["description"] == "List items"

    def test_create_tool_has_prefix(self):
        agent = FakeAgent()
        tools = agent.to_tools()
        create_tool = next(t for t in tools if t["name"] == "fake_create_item")
        assert create_tool["description"].startswith("[⚠️ SIDE-EFFECT: CREATE]")

    def test_modify_tool_has_prefix(self):
        agent = FakeAgent()
        tools = agent.to_tools()
        modify_tool = next(t for t in tools if t["name"] == "fake_update_item")
        assert modify_tool["description"].startswith("[⚠️ SIDE-EFFECT: MODIFY]")

    def test_delete_tool_has_prefix(self):
        agent = FakeAgent()
        tools = agent.to_tools()
        delete_tool = next(t for t in tools if t["name"] == "fake_delete_item")
        assert delete_tool["description"].startswith("[⚠️ SIDE-EFFECT: DELETE]")

    def test_asaas_create_payment_has_prefix(self):
        """Asaas create_payment tool must have the SIDE-EFFECT prefix."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        tools = agent.to_tools()
        create_tool = next(t for t in tools if t["name"] == "asaas_create_payment")
        assert create_tool["description"].startswith("[⚠️ SIDE-EFFECT: CREATE]")

    def test_asaas_list_customers_has_no_prefix(self):
        """Asaas list_customers tool must NOT have the SIDE-EFFECT prefix."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        tools = agent.to_tools()
        read_tool = next(t for t in tools if t["name"] == "asaas_list_customers")
        assert "[⚠️ SIDE-EFFECT]" not in read_tool["description"]

    def test_asaas_cancel_payment_has_modify_prefix(self):
        """Asaas cancel_payment has category=modify → SIDE-EFFECT: MODIFY prefix."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        tools = agent.to_tools()
        cancel_tool = next(t for t in tools if t["name"] == "asaas_cancel_payment")
        assert cancel_tool["description"].startswith("[⚠️ SIDE-EFFECT: MODIFY]")
