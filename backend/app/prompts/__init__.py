"""
Prompt Registry - Versioned prompt management via YAML files.

Usage:
    from app.prompts import get_prompt_registry

    registry = get_prompt_registry()
    system_prompt = registry.render("agent_system")
    standard_prompt = registry.render("judge_standard",
        user_input=query,
        tool_call_data=data,
        response=resp,
    )
"""

from app.prompts.registry import PromptRegistry, get_prompt_registry
from app.prompts.models import PromptDefinition, PromptVersion

__all__ = [
    "PromptRegistry",
    "get_prompt_registry",
    "PromptDefinition",
    "PromptVersion",
]
