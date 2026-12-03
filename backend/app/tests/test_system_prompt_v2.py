"""Tests for agent_system.yaml template (v1/v2 compat + v3 current)."""

import pytest
from pathlib import Path

from app.prompts.registry import PromptRegistry


TEMPLATES_DIR = Path(__file__).parent.parent / "prompts" / "templates"

# Variables for v2 rendering (explicit version)
_V2_VARS = {
    "soul": "Teste de soul",
    "agent_catalog": "- **Asaas**: cobranças",
    "current_datetime": "quinta-feira, 20/02/2026 14:30 (America/Sao_Paulo)",
}

# Variables for v3 (current) rendering
_V3_VARS = {
    "soul": "Teste de soul",
    "active_catalog": "- **Asaas**: cobranças",
    "available_catalog": "- **Slack**: mensagens",
    "current_datetime": "quinta-feira, 20/02/2026 14:30 (America/Sao_Paulo)",
}


@pytest.fixture
def registry():
    """Load the real prompt registry."""
    return PromptRegistry(templates_dir=TEMPLATES_DIR)


def test_v3_renders_with_variables(registry):
    """Template v3 substitutes all variables correctly."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "Teste de soul" in result
    assert "**Asaas**" in result
    assert "**Slack**" in result
    assert "quinta-feira, 20/02/2026" in result
    assert "{soul}" not in result
    assert "{active_catalog}" not in result
    assert "{available_catalog}" not in result
    assert "{current_datetime}" not in result


def test_v1_still_works(registry):
    """v1 renders without variables (backward compat)."""
    result = registry.render("agent_system", version="v1")
    assert "StackPilot" in result
    assert "BOLETO" in result


def test_v2_still_works(registry):
    """v2 renders with its own variables (backward compat)."""
    result = registry.render("agent_system", version="v2", **_V2_VARS)
    assert "StackPilot" in result
    assert "**Asaas**" in result
    assert "## Integrações Disponíveis" in result


def test_v3_has_persona_section(registry):
    """v3 includes the Persona section with soul placeholder."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "## Persona" in result
    assert "Teste de soul" in result


def test_v3_has_active_catalog(registry):
    """Current version includes the Integrações Ativas section."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "Integrações Ativas" in result
    assert "**Asaas**" in result


def test_v3_has_available_catalog(registry):
    """Current version includes the Integrações Disponíveis section."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "Integrações Disponíveis" in result
    assert "**Slack**" in result


def test_v3_has_behavior_instructions(registry):
    """Current version instructs LLM about active vs available behavior."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "start_integration_setup" in result
    assert "Não invente tools" in result


def test_v3_has_datetime(registry):
    """v3 includes current datetime in the prompt."""
    result = registry.render("agent_system", **_V3_VARS)
    assert "Agora:" in result
    assert "quinta-feira" in result
    assert "America/Sao_Paulo" in result


def test_v5_is_current_version(registry):
    """v5 is the current default version."""
    prompt_def = registry.get("agent_system")
    assert prompt_def.current_version == "v5"
