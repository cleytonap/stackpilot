"""
Tests for Confirmation V2 enforcement.

Covers:
- to_tools() does NOT expose _confirmed parameter in any action
- _check_action_guard() returns BLOCK for explicitly blocked actions (PolicyBLOCK)
- _check_action_guard() returns None (allow) for ALLOW policy — confirmation
  is now handled by _check_side_effect_guard (see test_side_effect_guard.py)
- _check_action_guard() returns None when no AIConfig exists
- Asaas cancel_payment action metadata
"""

import pytest
from typing import Any, Dict
from unittest.mock import MagicMock

from app.orchestrator.tool_executor import ToolExecutor
from app.agents.base import BaseAgent, AgentResponse


# ─── Helpers ────────────────────────────────────────────────────


class FakeAgentWithCategories(BaseAgent):
    name = "test_agent"
    display_name = "Test Agent"
    description = "Test"
    version = "1.0.0"

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                "list_items": {
                    "category": "read",
                    "description": "List items",
                    "parameters": {},
                },
                "create_item": {
                    "category": "create",
                    "description": "Create item",
                    "parameters": {"name": "Item name"},
                    "required": ["name"],
                },
                "update_item": {
                    "category": "modify",
                    "description": "Update item",
                    "parameters": {"id": "Item ID", "name": "New name"},
                    "required": ["id"],
                },
                "delete_item": {
                    "category": "delete",
                    "description": "Delete item",
                    "parameters": {"id": "Item ID"},
                    "required": ["id"],
                },
            }
        }

    async def execute_action(self, action, params, credentials):
        return AgentResponse(success=True, data={}, agent_name=self.name)

    def validate_credentials(self, credentials):
        return True


def _make_executor_with_agent(db, agent):
    registry = MagicMock()
    registry.get_agent.return_value = agent
    registry.list_agents.return_value = [agent.name]
    return ToolExecutor(agent_registry=registry, db=db)


# ─── to_tools(): _confirmed must NOT be in schema ──────────────


class TestToToolsNoConfirmedParam:

    def test_read_action_has_no_confirmed(self):
        """READ actions must NOT have _confirmed parameter."""
        agent = FakeAgentWithCategories()
        tools = agent.to_tools()
        read_tool = next(t for t in tools if t["name"] == "test_agent_list_items")
        assert "_confirmed" not in read_tool["parameters"]["properties"]

    def test_create_action_has_no_confirmed(self):
        """CREATE actions must NOT have _confirmed parameter (server-side confirmation)."""
        agent = FakeAgentWithCategories()
        tools = agent.to_tools()
        create_tool = next(t for t in tools if t["name"] == "test_agent_create_item")
        assert "_confirmed" not in create_tool["parameters"]["properties"]

    def test_modify_action_has_no_confirmed(self):
        """MODIFY actions must NOT have _confirmed parameter."""
        agent = FakeAgentWithCategories()
        tools = agent.to_tools()
        modify_tool = next(t for t in tools if t["name"] == "test_agent_update_item")
        assert "_confirmed" not in modify_tool["parameters"]["properties"]

    def test_delete_action_has_no_confirmed(self):
        """DELETE actions must NOT have _confirmed parameter."""
        agent = FakeAgentWithCategories()
        tools = agent.to_tools()
        delete_tool = next(t for t in tools if t["name"] == "test_agent_delete_item")
        assert "_confirmed" not in delete_tool["parameters"]["properties"]

    def test_asaas_schema_has_no_confirmed(self):
        """No Asaas agent tool should expose _confirmed in its schema."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        tools = agent.to_tools()
        for tool in tools:
            assert "_confirmed" not in tool["parameters"]["properties"], (
                f"Tool {tool['name']} still has _confirmed parameter"
            )


# ─── _check_action_guard V2: hard guardrails only ──────────────


class TestCheckActionGuardV2:

    def test_read_allowed_without_aiconfig(self):
        """READ actions are allowed when no AIConfig exists."""
        agent = FakeAgentWithCategories()
        db = MagicMock()
        executor = _make_executor_with_agent(db, agent)

        # No AIConfig in db
        db.query.return_value.filter.return_value.first.return_value = None

        result = executor._check_action_guard(
            workspace_id=1,
            agent=agent,
            action_name="list_items",
            tool_name="test_agent_list_items",
            params={},
        )
        assert result is None  # No AIConfig → no hard guardrails

    def test_create_returns_none_without_aiconfig(self):
        """CREATE actions return None (no block) when no AIConfig exists — side-effect guard handles confirmation."""
        agent = FakeAgentWithCategories()
        db = MagicMock()
        executor = _make_executor_with_agent(db, agent)

        db.query.return_value.filter.return_value.first.return_value = None

        result = executor._check_action_guard(
            workspace_id=1,
            agent=agent,
            action_name="create_item",
            tool_name="test_agent_create_item",
            params={"name": "test"},
        )
        assert result is None  # Hard guardrail allows; side-effect guard handles confirmation

    def test_blocked_action_returns_error(self):
        """Actions with BLOCK policy return a failed ToolExecutionResult."""
        from app.models.ai_config import AIConfig, ActionPolicy

        agent = FakeAgentWithCategories()
        db = MagicMock()
        executor = _make_executor_with_agent(db, agent)

        ai_config = MagicMock(spec=AIConfig)
        ai_config.get_action_policy.return_value = ActionPolicy.BLOCKED
        ai_config.get_limit.return_value = None
        db.query.return_value.filter.return_value.first.return_value = ai_config

        result = executor._check_action_guard(
            workspace_id=1,
            agent=agent,
            action_name="delete_item",
            tool_name="test_agent_delete_item",
            params={"id": "123"},
        )
        assert result is not None
        assert result.success is False
        assert result.error is not None


# ─── Asaas cancel_payment metadata ────────────────────────────


class TestAsaasCancelPayment:

    def test_cancel_payment_exists_in_capabilities(self):
        """Asaas agent has cancel_payment action."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        caps = agent.get_capabilities()
        assert "cancel_payment" in caps["actions"]

    def test_cancel_payment_category_is_modify(self):
        """cancel_payment is categorized as modify."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        caps = agent.get_capabilities()
        assert caps["actions"]["cancel_payment"]["category"] == "modify"

    def test_cancel_payment_requires_id(self):
        """cancel_payment has id as a parameter."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        caps = agent.get_capabilities()
        assert "id" in caps["actions"]["cancel_payment"]["parameters"]

    def test_cancel_payment_tool_has_no_confirmed(self):
        """cancel_payment tool schema must NOT include _confirmed."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        tools = agent.to_tools()
        cancel_tool = next(
            (t for t in tools if t["name"] == "asaas_cancel_payment"), None
        )
        assert cancel_tool is not None
        assert "_confirmed" not in cancel_tool["parameters"]["properties"]

    @pytest.mark.asyncio
    async def test_cancel_payment_missing_id_returns_error(self):
        """cancel_payment without id returns error."""
        from app.agents.asaas import AsaasAgent
        agent = AsaasAgent()
        result = await agent.execute_action(
            action="cancel_payment",
            params={},
            credentials={"api_key": "fake"},
        )
        assert result.success is False
        assert "id" in result.error.lower()
