"""
Tests for LLM temperature centralization.

Validates that:
1. settings.DEFAULT_LLM_TEMPERATURE is 0.2 (not 0.7)
2. LoopConfig.temperature defaults to settings.DEFAULT_LLM_TEMPERATURE
3. LoopConfig picks up patched settings value (field(default_factory=...) contract)
4. Each provider resolves temperature=None to settings.DEFAULT_LLM_TEMPERATURE at runtime
5. Each provider respects explicit temperature overrides
6. GeminiProvider.__init__ no longer has dead self.generation_config
7. ConversationManager._get_orchestrator wires ai_config.temperature into LoopConfig
8. ConversationManager._get_orchestrator without ai_config uses settings default
"""

from unittest.mock import AsyncMock, MagicMock, patch
import pytest


# ---------------------------------------------------------------------------
# 1. Settings default value
# ---------------------------------------------------------------------------

def test_settings_default_temperature_is_low():
    from app.core.config import settings
    assert settings.DEFAULT_LLM_TEMPERATURE == 0.2, (
        f"Expected 0.2, got {settings.DEFAULT_LLM_TEMPERATURE}. "
        "Operational agents need low temperature to reduce hallucinations."
    )


def test_settings_default_temperature_not_0_7():
    """Explicit regression: 0.7 was the old scattered hardcode."""
    from app.core.config import settings
    assert settings.DEFAULT_LLM_TEMPERATURE != 0.7


# ---------------------------------------------------------------------------
# 2 & 3. LoopConfig defaults and picks up patched settings
# ---------------------------------------------------------------------------

def test_loop_config_default_uses_settings():
    from app.orchestrator.agentic_loop import LoopConfig
    from app.core.config import settings
    cfg = LoopConfig()
    assert cfg.temperature == settings.DEFAULT_LLM_TEMPERATURE


def test_loop_config_default_not_hardcoded_0_7():
    from app.orchestrator.agentic_loop import LoopConfig
    cfg = LoopConfig()
    assert cfg.temperature != 0.7


def test_loop_config_respects_patched_settings():
    """
    Validates field(default_factory=lambda: settings.DEFAULT_LLM_TEMPERATURE).
    If the default were evaluated at import time (e.g., temperature: float = settings.DEFAULT_LLM_TEMPERATURE),
    patching settings after import would have no effect.
    """
    from app.orchestrator import agentic_loop as loop_module
    with patch.object(loop_module.settings, "DEFAULT_LLM_TEMPERATURE", 0.9):
        from app.orchestrator.agentic_loop import LoopConfig
        cfg = LoopConfig()
        assert cfg.temperature == 0.9


def test_loop_config_explicit_override():
    from app.orchestrator.agentic_loop import LoopConfig
    cfg = LoopConfig(temperature=0.5)
    assert cfg.temperature == 0.5


# ---------------------------------------------------------------------------
# 4 & 5. ClaudeProvider: sentinela None resolved at runtime
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_claude_provider_uses_default_when_temperature_none():
    from app.llm.claude_provider import ClaudeProvider
    provider = ClaudeProvider(api_key="test-key")

    captured = {}

    async def mock_create(**kwargs):
        captured["temperature"] = kwargs.get("temperature")
        mock_response = MagicMock()
        mock_response.content = []
        mock_response.stop_reason = "end_turn"
        mock_response.usage = MagicMock(input_tokens=10, output_tokens=5)
        mock_response.model = "claude-test"
        return mock_response

    provider.client = MagicMock()
    provider.client.messages.create = mock_create

    from app.llm.base import LLMMessage
    await provider.generate(messages=[LLMMessage(role="user", content="hi")])

    from app.core.config import settings
    assert captured["temperature"] == settings.DEFAULT_LLM_TEMPERATURE
    assert captured["temperature"] == 0.2


@pytest.mark.asyncio
async def test_claude_provider_respects_explicit_temperature():
    from app.llm.claude_provider import ClaudeProvider
    provider = ClaudeProvider(api_key="test-key")

    captured = {}

    async def mock_create(**kwargs):
        captured["temperature"] = kwargs.get("temperature")
        mock_response = MagicMock()
        mock_response.content = []
        mock_response.stop_reason = "end_turn"
        mock_response.usage = MagicMock(input_tokens=10, output_tokens=5)
        mock_response.model = "claude-test"
        return mock_response

    provider.client = MagicMock()
    provider.client.messages.create = mock_create

    from app.llm.base import LLMMessage
    await provider.generate(
        messages=[LLMMessage(role="user", content="hi")],
        temperature=0.8
    )

    assert captured["temperature"] == 0.8


@pytest.mark.asyncio
async def test_claude_provider_runtime_patch():
    """Sentinela None is evaluated at call time, not import time."""
    from app.llm import claude_provider as claude_module
    from app.llm.claude_provider import ClaudeProvider

    provider = ClaudeProvider(api_key="test-key")
    captured = {}

    async def mock_create(**kwargs):
        captured["temperature"] = kwargs.get("temperature")
        mock_response = MagicMock()
        mock_response.content = []
        mock_response.stop_reason = "end_turn"
        mock_response.usage = MagicMock(input_tokens=10, output_tokens=5)
        mock_response.model = "claude-test"
        return mock_response

    provider.client = MagicMock()
    provider.client.messages.create = mock_create

    from app.llm.base import LLMMessage
    with patch.object(claude_module.settings, "DEFAULT_LLM_TEMPERATURE", 0.42):
        await provider.generate(messages=[LLMMessage(role="user", content="hi")])

    assert captured["temperature"] == 0.42


# ---------------------------------------------------------------------------
# 4 & 5. OpenAIProvider: sentinela None resolved at runtime
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_openai_provider_uses_default_when_temperature_none():
    from app.llm.openai_provider import OpenAIProvider
    provider = OpenAIProvider(api_key="test-key")

    captured = {}

    async def mock_create(**kwargs):
        captured["temperature"] = kwargs.get("temperature")
        choice = MagicMock()
        choice.message.content = "ok"
        choice.message.tool_calls = None
        choice.finish_reason = "stop"
        response = MagicMock()
        response.choices = [choice]
        response.usage = MagicMock(prompt_tokens=10, completion_tokens=5)
        response.model = "gpt-4"
        return response

    provider.client = MagicMock()
    provider.client.chat.completions.create = mock_create

    from app.llm.base import LLMMessage
    await provider.generate(messages=[LLMMessage(role="user", content="hi")])

    from app.core.config import settings
    assert captured["temperature"] == settings.DEFAULT_LLM_TEMPERATURE


@pytest.mark.asyncio
async def test_openai_provider_respects_explicit_temperature():
    from app.llm.openai_provider import OpenAIProvider
    provider = OpenAIProvider(api_key="test-key")

    captured = {}

    async def mock_create(**kwargs):
        captured["temperature"] = kwargs.get("temperature")
        choice = MagicMock()
        choice.message.content = "ok"
        choice.message.tool_calls = None
        choice.finish_reason = "stop"
        response = MagicMock()
        response.choices = [choice]
        response.usage = MagicMock(prompt_tokens=10, completion_tokens=5)
        response.model = "gpt-4"
        return response

    provider.client = MagicMock()
    provider.client.chat.completions.create = mock_create

    from app.llm.base import LLMMessage
    await provider.generate(
        messages=[LLMMessage(role="user", content="hi")],
        temperature=0.6
    )

    assert captured["temperature"] == 0.6


# ---------------------------------------------------------------------------
# 6. GeminiProvider: dead self.generation_config removed from __init__
# ---------------------------------------------------------------------------

def test_gemini_provider_no_dead_generation_config():
    """
    self.generation_config was hardcoded in __init__ but never used in generate().
    It should be removed to avoid confusion.
    """
    import importlib
    import sys
    import types as py_types

    fake_google = py_types.ModuleType("google")
    fake_google.__path__ = []  # Mark as package

    fake_genai = py_types.ModuleType("google.genai")
    fake_genai_types = py_types.ModuleType("google.genai.types")

    fake_genai.Client = MagicMock(return_value=MagicMock())
    fake_genai_types.SafetySetting = MagicMock()
    fake_genai.types = fake_genai_types

    # Force re-import under patched modules to avoid env dependency.
    sys.modules.pop("app.llm.gemini_provider", None)

    with patch.dict(
        sys.modules,
        {
            "google": fake_google,
            "google.genai": fake_genai,
            "google.genai.types": fake_genai_types,
        },
    ):
        GeminiProvider = importlib.import_module("app.llm.gemini_provider").GeminiProvider
        provider = GeminiProvider(api_key="test-key")
        assert not hasattr(provider, "generation_config"), (
            "GeminiProvider.__init__ should not set self.generation_config "
            "(dead code — generate() creates its own GenerationConfig inline)"
        )


# ---------------------------------------------------------------------------
# 7 & 8. ConversationManager._get_orchestrator wiring
# ---------------------------------------------------------------------------

def test_get_orchestrator_with_ai_config_uses_its_temperature():
    """When ai_config is provided, orchestrator uses ai_config.temperature.

    LLMFactory, LoopConfig, QueryOrchestrator are imported locally inside
    _get_orchestrator(), so we patch at their original module paths.
    """
    ai_config = MagicMock()
    ai_config.temperature = 0.5

    with (
        patch("app.llm.factory.LLMFactory.create_from_config", return_value=MagicMock()),
        patch("app.agents.registry.get_agent_registry", return_value=MagicMock()),
        patch("app.orchestrator.query_orchestrator.QueryOrchestrator"),
        patch("app.orchestrator.agentic_loop.LoopConfig") as mock_loop_cfg,
    ):
        from app.channels.conversation_manager import ConversationManager
        cm = MagicMock(spec=ConversationManager)
        cm.db = MagicMock()

        ConversationManager._get_orchestrator(cm, ai_config=ai_config)

        mock_loop_cfg.assert_called_once_with(temperature=0.5, max_tokens=ai_config.max_tokens)


def test_get_orchestrator_without_ai_config_uses_settings_default():
    """When ai_config is None, orchestrator uses settings.DEFAULT_LLM_TEMPERATURE."""
    from app.core.config import settings

    with (
        patch("app.llm.factory.LLMFactory.create_from_config", return_value=MagicMock()),
        patch("app.agents.registry.get_agent_registry", return_value=MagicMock()),
        patch("app.orchestrator.query_orchestrator.QueryOrchestrator"),
        patch("app.orchestrator.agentic_loop.LoopConfig") as mock_loop_cfg,
    ):
        from app.channels.conversation_manager import ConversationManager
        cm = MagicMock(spec=ConversationManager)
        cm.db = MagicMock()

        ConversationManager._get_orchestrator(cm, ai_config=None)

        mock_loop_cfg.assert_called_once_with(
            temperature=settings.DEFAULT_LLM_TEMPERATURE,
            max_tokens=4000,
        )
