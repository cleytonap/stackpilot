"""Tests for the prompt builder module."""

import re
import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.prompts.builder import (
    _build_catalog,
    _build_catalogs,
    _format_current_datetime,
    _load_soul,
    build_system_prompt,
)


# --- SOUL tests ---


def test_soul_loads_successfully():
    """SOUL.md exists and has content."""
    _load_soul.cache_clear()
    soul = _load_soul()
    assert len(soul) > 0
    assert "## Identidade" in soul


def test_soul_has_no_braces():
    """SOUL.md must not contain { or } which break str.format()."""
    _load_soul.cache_clear()
    soul = _load_soul()
    assert "{" not in soul, "SOUL.md contains '{' which will break str.format()"
    assert "}" not in soul, "SOUL.md contains '}' which will break str.format()"


def test_soul_missing_file_returns_empty():
    """If SOUL.md is missing, return empty string gracefully."""
    _load_soul.cache_clear()
    with patch("app.prompts.builder._SOUL_PATH", Path("/nonexistent/SOUL.md")):
        _load_soul.cache_clear()
        result = _load_soul()
        assert result == ""
    # Restore cache
    _load_soul.cache_clear()


# --- Catalog tests ---


def _make_mock_agent(display_name: str, description: str):
    agent = MagicMock()
    agent.display_name = display_name
    agent.description = description
    return agent


def _make_mock_registry(agents: dict):
    registry = MagicMock()
    registry.get_agent = lambda name: agents.get(name)
    return registry


def test_catalog_empty_providers():
    """Empty provider list returns 'nenhuma integração' message."""
    registry = _make_mock_registry({})
    result = _build_catalog(registry, [])
    assert "Nenhuma integração configurada" in result


def test_catalog_single_provider():
    """Single provider returns catalog with one entry."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças, clientes, saldo"),
    })
    result = _build_catalog(registry, ["asaas"])
    assert "**Asaas**" in result
    assert "cobranças" in result


def test_catalog_multiple_providers():
    """Multiple providers returns catalog with all entries."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças, clientes"),
        "google_calendar": _make_mock_agent("Google Calendar", "agenda, eventos"),
    })
    result = _build_catalog(registry, ["asaas", "google_calendar"])
    assert "**Asaas**" in result
    assert "**Google Calendar**" in result


def test_catalog_unknown_provider_ignored():
    """Unknown providers don't crash, just get skipped."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças"),
    })
    result = _build_catalog(registry, ["asaas", "nonexistent_provider"])
    assert "**Asaas**" in result
    assert "nonexistent" not in result


def test_catalog_duplicates_deduplicated():
    """Duplicate provider names appear only once."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças"),
    })
    result = _build_catalog(registry, ["asaas", "asaas", "asaas"])
    assert result.count("**Asaas**") == 1


def test_catalog_no_braces_in_output():
    """Catalog output must not contain braces that break str.format()."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças e clientes"),
    })
    result = _build_catalog(registry, ["asaas"])
    assert "{" not in result
    assert "}" not in result


# --- _build_catalogs (v3) tests ---


def _make_full_registry(active: dict, available: dict):
    """Registry with both active and available agents."""
    all_agents = {**active, **available}
    registry = MagicMock()
    registry.get_agent = lambda name: all_agents.get(name)
    registry.list_agents = lambda: list(all_agents.keys())
    return registry


def test_build_catalogs_returns_tuple():
    """_build_catalogs returns a tuple of (active_catalog, available_catalog)."""
    registry = _make_full_registry(
        active={"asaas": _make_mock_agent("Asaas", "cobranças")},
        available={"slack": _make_mock_agent("Slack", "mensagens")},
    )
    result = _build_catalogs(registry, ["asaas"])
    assert isinstance(result, tuple)
    assert len(result) == 2


def test_build_catalogs_active_in_active_catalog():
    """Active provider appears in active_catalog and NOT in available_catalog."""
    registry = _make_full_registry(
        active={"asaas": _make_mock_agent("Asaas", "cobranças")},
        available={"slack": _make_mock_agent("Slack", "mensagens")},
    )
    active_catalog, available_catalog = _build_catalogs(registry, ["asaas"])
    assert "**Asaas**" in active_catalog
    assert "**Asaas**" not in available_catalog


def test_build_catalogs_available_not_in_active():
    """Non-active provider appears in available_catalog and NOT in active_catalog."""
    registry = _make_full_registry(
        active={"asaas": _make_mock_agent("Asaas", "cobranças")},
        available={"slack": _make_mock_agent("Slack", "mensagens")},
    )
    active_catalog, available_catalog = _build_catalogs(registry, ["asaas"])
    assert "**Slack**" in available_catalog
    assert "**Slack**" not in active_catalog


@patch("app.prompts.builder._HIDDEN_PROVIDERS", {"asaas_sandbox", "mercadopago_sandbox"})
def test_build_catalogs_hidden_provider_excluded():
    """asaas_sandbox (hidden) must not appear in either catalog section."""
    registry = _make_full_registry(
        active={},
        available={
            "asaas_sandbox": _make_mock_agent("Asaas Sandbox", "testes"),
            "slack": _make_mock_agent("Slack", "mensagens"),
        },
    )
    # Force production behavior where sandbox providers are hidden,
    # regardless of the DEBUG setting in the test environment.
    with patch("app.prompts.builder._HIDDEN_PROVIDERS", {"asaas_sandbox", "mercadopago_sandbox"}):
        active_catalog, available_catalog = _build_catalogs(registry, [])
    assert "asaas_sandbox" not in available_catalog
    assert "Asaas Sandbox" not in available_catalog
    assert "**Slack**" in available_catalog


def test_build_catalogs_zero_active():
    """With no active providers, active_catalog signals 'nenhuma integração'."""
    registry = _make_full_registry(
        active={},
        available={"slack": _make_mock_agent("Slack", "mensagens")},
    )
    active_catalog, available_catalog = _build_catalogs(registry, [])
    assert "Nenhuma integração" in active_catalog
    assert "**Slack**" in available_catalog


def test_build_catalogs_all_active():
    """When all providers are active, available_catalog signals all configured."""
    registry = _make_full_registry(
        active={"asaas": _make_mock_agent("Asaas", "cobranças")},
        available={},
    )
    active_catalog, available_catalog = _build_catalogs(registry, ["asaas"])
    assert "**Asaas**" in active_catalog
    assert "Todos os serviços" in available_catalog


# --- Datetime tests ---


def test_format_datetime_sao_paulo():
    """Default timezone produces pt-BR formatted datetime."""
    result = _format_current_datetime("America/Sao_Paulo")
    # Should contain a weekday in Portuguese
    weekdays = [
        "segunda-feira", "terça-feira", "quarta-feira",
        "quinta-feira", "sexta-feira", "sábado", "domingo",
    ]
    assert any(day in result for day in weekdays), f"No pt-BR weekday in: {result}"
    # Should contain date in DD/MM/YYYY format
    assert re.search(r"\d{2}/\d{2}/\d{4}", result), f"No DD/MM/YYYY in: {result}"
    # Should contain time in HH:MM format
    assert re.search(r"\d{2}:\d{2}", result), f"No HH:MM in: {result}"
    # Should contain timezone name
    assert "America/Sao_Paulo" in result


def test_format_datetime_london():
    """London timezone works correctly."""
    result = _format_current_datetime("Europe/London")
    assert "Europe/London" in result
    assert re.search(r"\d{2}/\d{2}/\d{4}", result)


def test_format_datetime_shanghai():
    """Shanghai timezone works correctly."""
    result = _format_current_datetime("Asia/Shanghai")
    assert "Asia/Shanghai" in result


def test_format_datetime_invalid_timezone_fallback():
    """Invalid timezone doesn't crash — falls back gracefully."""
    result = _format_current_datetime("Invalid/Timezone")
    # Should produce a valid datetime string regardless
    assert re.search(r"\d{2}/\d{2}/\d{4}", result), f"No valid date in: {result}"
    assert re.search(r"\d{2}:\d{2}", result), f"No valid time in: {result}"


def test_datetime_injected_in_prompt():
    """System prompt contains current datetime."""
    registry = _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças"),
    })
    result = build_system_prompt(registry, ["asaas"], timezone="America/Sao_Paulo")
    # Should contain "Agora:" followed by datetime
    assert "Agora:" in result
    assert "America/Sao_Paulo" in result


def test_datetime_no_braces():
    """Datetime output doesn't contain braces."""
    result = _format_current_datetime("America/Sao_Paulo")
    assert "{" not in result
    assert "}" not in result


# --- build_system_prompt tests ---


def _make_test_registry():
    """Create a registry mock for builder tests."""
    return _make_mock_registry({
        "asaas": _make_mock_agent("Asaas", "cobranças, clientes, saldo"),
        "slack": _make_mock_agent("Slack", "mensagens e canais"),
    })


def test_build_prompt_without_overrides():
    """REST API path: no ai_config, just base prompt."""
    registry = _make_test_registry()
    result = build_system_prompt(registry, ["asaas"])
    assert "StackPilot" in result
    assert "**Asaas**" in result
    assert "## Persona" in result
    assert "Agora:" in result


def test_build_prompt_with_overrides():
    """WhatsApp path: with ai_config overrides."""
    registry = _make_test_registry()
    ai_config = MagicMock()
    ai_config.build_channel_overrides.return_value = "## Configuração do Assistente\nNome: Meu Bot"

    result = build_system_prompt(
        registry,
        ["asaas"],
        ai_config=ai_config,
        contact_name="João",
        channel_type="whatsapp",
    )
    assert "**Asaas**" in result
    assert "Meu Bot" in result
    ai_config.build_channel_overrides.assert_called_once_with(
        contact_name="João", channel_type="whatsapp"
    )


def test_build_prompt_with_knowledge():
    """Knowledge context is appended to the prompt."""
    registry = _make_test_registry()
    result = build_system_prompt(
        registry,
        ["asaas"],
        knowledge_context="Nosso horário de atendimento é 8h às 18h.",
    )
    assert "horário de atendimento" in result
    assert "informações acima" in result


def test_build_prompt_empty_overrides_not_appended():
    """If ai_config.build_channel_overrides returns empty, don't append."""
    registry = _make_test_registry()
    ai_config = MagicMock()
    ai_config.build_channel_overrides.return_value = ""

    result = build_system_prompt(
        registry, ["asaas"], ai_config=ai_config
    )
    # Should have base prompt but no extra empty section
    assert result.count("\n\n\n") == 0


def test_soul_in_persona_section():
    """SOUL content appears inside Persona section, not as main block."""
    registry = _make_test_registry()
    result = build_system_prompt(registry, ["asaas"])
    # Find Persona section
    persona_idx = result.find("## Persona")
    assert persona_idx > 0, "## Persona section not found"
    # SOUL content should come after Persona header
    soul_content_idx = result.find("Coach financeiro")
    assert soul_content_idx > persona_idx, "SOUL content should be inside Persona section"
    # Identity line should come before Persona
    identity_idx = result.find("StackPilot, assistente")
    assert identity_idx < persona_idx, "Identity should come before Persona"


def test_build_prompt_with_explicit_timezone():
    """Explicit timezone is used in the prompt."""
    registry = _make_test_registry()
    result = build_system_prompt(
        registry, ["asaas"], timezone="Europe/London"
    )
    assert "Europe/London" in result
