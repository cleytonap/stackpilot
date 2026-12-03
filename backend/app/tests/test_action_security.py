"""
Tests for ActionCategory declaration and BaseAgent.get_action_category().

V1 (heuristic-based get_action_category) has been removed in Confirmation V2.
These tests verify that agents declare categories explicitly and that
BaseAgent.get_action_category() respects explicit metadata.
"""

import pytest
from app.models.ai_config import ActionCategory
from app.agents.base import BaseAgent, AgentResponse
from typing import Dict, Any


class MockAgentWithCategories(BaseAgent):
    name = "mock"
    display_name = "Mock"
    description = "Test agent"
    version = "1.0.0"

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                "misleading_get": {"category": "create", "description": "Actually creates something"},
                "misleading_create": {"category": "read", "description": "Actually just reads"},
                "list_items": {"category": "read", "description": "Lists items"},
                "create_item": {"category": "create", "description": "Creates item"},
                "update_item": {"category": "modify", "description": "Updates item"},
                "delete_item": {"category": "delete", "description": "Deletes item"},
            }
        }

    async def execute_action(self, action, params, credentials):
        return AgentResponse(success=True)

    def validate_credentials(self, credentials):
        return True


def test_agent_explicit_metadata_overrides_name():
    """Explicit category in capabilities takes precedence over action name."""
    agent = MockAgentWithCategories()

    # Metadata says CREATE even though name starts with 'get'
    assert agent.get_action_category("misleading_get") == ActionCategory.CREATE

    # Metadata says READ even though name starts with 'create'
    assert agent.get_action_category("misleading_create") == ActionCategory.READ


def test_agent_all_categories():
    """All four categories are correctly returned from capabilities."""
    agent = MockAgentWithCategories()
    assert agent.get_action_category("list_items") == ActionCategory.READ
    assert agent.get_action_category("create_item") == ActionCategory.CREATE
    assert agent.get_action_category("update_item") == ActionCategory.MODIFY
    assert agent.get_action_category("delete_item") == ActionCategory.DELETE


def test_agent_unknown_action_defaults_to_create():
    """Unknown actions (not in capabilities) default to CREATE (require confirmation)."""
    agent = MockAgentWithCategories()
    assert agent.get_action_category("unknown_action_name") == ActionCategory.CREATE


def test_agent_missing_category_raises():
    """Actions declared without a category field raise ValueError at dev time."""

    class BadAgent(BaseAgent):
        name = "bad"
        display_name = "Bad"
        description = "Bad agent"
        version = "1.0.0"

        def get_capabilities(self):
            return {"actions": {"do_something": {"description": "Missing category!"}}}

        async def execute_action(self, action, params, credentials):
            return AgentResponse(success=True)

        def validate_credentials(self, credentials):
            return True

    agent = BadAgent()
    with pytest.raises(ValueError, match="missing required 'category' field"):
        agent.get_action_category("do_something")


def test_asaas_all_actions_have_category():
    """Every Asaas action must declare an explicit category."""
    from app.agents.asaas import AsaasAgent
    agent = AsaasAgent()
    caps = agent.get_capabilities()
    for action_name, action_info in caps["actions"].items():
        assert "category" in action_info, f"Asaas action '{action_name}' is missing 'category'"
        assert action_info["category"] in ("read", "create", "modify", "delete"), (
            f"Asaas action '{action_name}' has invalid category: {action_info['category']}"
        )
