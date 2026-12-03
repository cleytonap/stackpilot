"""
Tests for GeminiProvider — Bugs B and C fixes + review improvements.

Covers:
- format_tool_result(): returns role="user" (not role="tool")
- generate(): discriminates user messages vs tool results via tool_call_id
- ThinkingConfig: logs warning instead of silencing when unsupported
- _is_transient_error(): distinguishes retryable vs structural errors
- Fallback tool_name: uses "unknown_tool" for unresolved tool_call_ids
"""

import logging
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.llm.base import LLMMessage, ToolCall


# ─── Helpers ─────────────────────────────────────────────────────


def _make_provider():
    """Create a GeminiProvider with mocked SDK client."""
    with patch("app.llm.gemini_provider.genai") as mock_genai, \
         patch("app.llm.gemini_provider.types") as mock_types:

        mock_types.SafetySetting = MagicMock()
        mock_types.Content = MagicMock()
        mock_types.Part = MagicMock()
        mock_types.Tool = MagicMock()
        mock_types.FunctionDeclaration = MagicMock()
        mock_types.GenerateContentConfig = MagicMock()
        mock_types.ThinkingConfig = MagicMock()

        mock_client = MagicMock()
        mock_genai.Client.return_value = mock_client

        from app.llm.gemini_provider import GeminiProvider
        provider = GeminiProvider(api_key="test-key", model="gemini-2.0-flash")

    return provider


# ─── Bug B: format_tool_result role ──────────────────────────────


class TestFormatToolResult:

    def test_returns_role_user(self):
        provider = _make_provider()
        result = provider.format_tool_result(
            tool_call_id="call_123",
            result={"success": True, "data": {"balance": 100}}
        )
        assert result.role == "user"
        assert result.tool_call_id == "call_123"

    def test_returns_role_user_for_string_result(self):
        provider = _make_provider()
        result = provider.format_tool_result(
            tool_call_id="call_456",
            result="some string result"
        )
        assert result.role == "user"
        assert result.content == "some string result"


# ─── Bug B: generate() user vs tool_call_id discrimination ──────


class TestGenerateMessageDiscrimination:

    @pytest.mark.asyncio
    async def test_user_message_with_tool_call_id_becomes_function_response(self):
        """User message with tool_call_id should use Part.from_function_response."""
        provider = _make_provider()

        # Setup mock response
        mock_candidate = MagicMock()
        mock_candidate.content.parts = []
        mock_candidate.finish_reason = MagicMock()
        mock_candidate.finish_reason.name = "STOP"

        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]
        mock_response.usage_metadata = None

        provider.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        messages = [
            LLMMessage(role="system", content="You are a helper."),
            LLMMessage(
                role="assistant",
                content="",
                tool_calls=[ToolCall(id="call_1", name="get_balance", arguments={})]
            ),
            LLMMessage(
                role="user",
                content='{"success": true}',
                tool_call_id="call_1",
            ),
        ]

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()
            mock_types.ThinkingConfig = MagicMock()

            await provider.generate(messages=messages, tools=None)

            # Verify Part.from_function_response was called (not from_text)
            mock_types.Part.from_function_response.assert_called()

    @pytest.mark.asyncio
    async def test_plain_user_message_becomes_text(self):
        """Regular user message (no tool_call_id) should use Part.from_text."""
        provider = _make_provider()

        mock_candidate = MagicMock()
        mock_candidate.content.parts = []
        mock_candidate.finish_reason = MagicMock()
        mock_candidate.finish_reason.name = "STOP"

        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]
        mock_response.usage_metadata = None

        provider.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        messages = [
            LLMMessage(role="user", content="Qual meu saldo?"),
        ]

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()

            await provider.generate(messages=messages, tools=None)

            mock_types.Part.from_text.assert_called()


# ─── Bug C: ThinkingConfig warning ──────────────────────────────


class TestThinkingConfig:

    @pytest.mark.asyncio
    async def test_unsupported_logs_warning(self, caplog):
        """ThinkingConfig failure should log warning, not silently pass."""
        provider = _make_provider()

        mock_candidate = MagicMock()
        mock_candidate.content.parts = []
        mock_candidate.finish_reason = MagicMock()
        mock_candidate.finish_reason.name = "STOP"

        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]
        mock_response.usage_metadata = None

        provider.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        messages = [LLMMessage(role="user", content="test")]

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()
            mock_types.ThinkingConfig.side_effect = Exception("not supported")

            with caplog.at_level(logging.WARNING, logger="app.llm.gemini_provider"):
                result = await provider.generate(
                    messages=messages,
                    tools=None,
                    thinking_budget=2000,
                )

            assert result is not None  # did not raise
            assert any("ThinkingConfig" in record.message for record in caplog.records)

    @pytest.mark.asyncio
    async def test_unsupported_does_not_raise(self):
        """ThinkingConfig failure should not propagate exception."""
        provider = _make_provider()

        mock_candidate = MagicMock()
        mock_candidate.content.parts = []
        mock_candidate.finish_reason = MagicMock()
        mock_candidate.finish_reason.name = "STOP"

        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]
        mock_response.usage_metadata = None

        provider.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        messages = [LLMMessage(role="user", content="test")]

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()
            mock_types.ThinkingConfig.side_effect = TypeError("unknown arg")

            # Should not raise
            result = await provider.generate(
                messages=messages,
                tools=None,
                thinking_budget=1000,
            )
            assert result is not None


# ─── _is_transient_error: retryable vs structural ─────────────


class TestIsTransientError:

    def test_timeout_is_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(TimeoutError("deadline exceeded")) is True

    def test_connection_error_is_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(ConnectionError("connection reset")) is True

    def test_429_is_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(Exception("429 Too Many Requests")) is True

    def test_503_is_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(Exception("503 Service Unavailable")) is True

    def test_resource_exhausted_is_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(Exception("RESOURCE_EXHAUSTED: quota")) is True

    def test_invalid_argument_is_not_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(Exception("INVALID_ARGUMENT: bad schema")) is False

    def test_permission_denied_is_not_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(Exception("PERMISSION_DENIED")) is False

    def test_generic_error_is_not_transient(self):
        provider = _make_provider()
        assert provider._is_transient_error(ValueError("unknown")) is False


# ─── Transient errors re-raised from generate() ───────────────


class TestTransientErrorReRaise:

    @pytest.mark.asyncio
    async def test_transient_error_re_raised(self):
        """Transient errors should be re-raised (not caught as finish_reason='error')."""
        provider = _make_provider()

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()

            provider.client.aio.models.generate_content = AsyncMock(
                side_effect=TimeoutError("deadline exceeded")
            )

            with pytest.raises(TimeoutError):
                await provider.generate(
                    messages=[LLMMessage(role="user", content="test")],
                    tools=None,
                )

    @pytest.mark.asyncio
    async def test_structural_error_returns_finish_reason_error(self):
        """Structural errors should return LLMResponse with finish_reason='error'."""
        provider = _make_provider()

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()

            provider.client.aio.models.generate_content = AsyncMock(
                side_effect=Exception("INVALID_ARGUMENT: bad schema")
            )

            result = await provider.generate(
                messages=[LLMMessage(role="user", content="test")],
                tools=None,
            )

            assert result.finish_reason == "error"
            assert "INVALID_ARGUMENT" in result.content


# ─── Fallback tool_name uses safe default ──────────────────────


class TestFallbackToolName:

    @pytest.mark.asyncio
    async def test_unresolved_tool_call_id_uses_unknown_tool(self):
        """When tool_call_id is not in the map, name should be 'unknown_tool'."""
        provider = _make_provider()

        mock_candidate = MagicMock()
        mock_candidate.content.parts = []
        mock_candidate.finish_reason = MagicMock()
        mock_candidate.finish_reason.name = "STOP"

        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]
        mock_response.usage_metadata = None

        provider.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        # User message with tool_call_id that has NO matching assistant tool_call
        messages = [
            LLMMessage(
                role="user",
                content='{"success": true}',
                tool_call_id="call_unknown_uuid-with-hyphens",
            ),
        ]

        with patch("app.llm.gemini_provider.types") as mock_types:
            mock_types.Content = MagicMock()
            mock_types.Part = MagicMock()
            mock_types.SafetySetting = MagicMock()
            mock_types.GenerateContentConfig = MagicMock()

            await provider.generate(messages=messages, tools=None)

            # Verify the name passed to from_function_response is safe
            call_args = mock_types.Part.from_function_response.call_args
            assert call_args is not None
            assert call_args.kwargs.get("name") == "unknown_tool" or \
                   call_args[1].get("name") == "unknown_tool"
