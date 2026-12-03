"""
Tests for AgenticLoop error handling and credential invalidation.

Covers:
- Bug A: finish_reason="error" raises LLMCallFailedError (no retry)
- Bug B: _append_tool_results Gemini branch uses format_tool_result (role="user")
- Bug D: Loop aborts when credential is invalidated mid-loop
- Review fix: batch abort includes successful mutations in message
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import field

from app.llm.base import LLMMessage, LLMResponse, ToolCall
from app.orchestrator.agentic_loop import (
    AgenticLoop,
    LLMCallFailedError,
    LoopConfig,
)
from app.orchestrator.tool_executor import (
    ToolExecutionBatchResult,
    ToolExecutionResult,
)
from app.verification.data_provenance import DataProvenance


# ─── Helpers ─────────────────────────────────────────────────────


def _make_loop(llm_mock=None, executor_mock=None, config=None, provider_name="gemini"):
    """Create an AgenticLoop with mocked dependencies."""
    llm = llm_mock or MagicMock()
    llm.provider_name = provider_name
    executor = executor_mock or MagicMock()
    return AgenticLoop(
        llm=llm,
        tool_executor=executor,
        config=config or LoopConfig(max_rounds=3, max_retries_total=1),
    )


def _make_text_response(content="Resposta", finish_reason="stop"):
    return LLMResponse(
        content=content,
        tool_calls=None,
        finish_reason=finish_reason,
        usage={"input_tokens": 10, "output_tokens": 20, "total_tokens": 30},
    )


def _make_tool_response(tool_name="test_tool", args=None):
    return LLMResponse(
        content="",
        tool_calls=[ToolCall(id="call_1", name=tool_name, arguments=args or {})],
        finish_reason="tool_calls",
        usage={"input_tokens": 10, "output_tokens": 20, "total_tokens": 30},
    )


def _make_batch_result(success=True, invalidated_providers=None):
    return ToolExecutionBatchResult(
        results=[ToolExecutionResult(
            tool_name="test_tool",
            success=success,
            data={"ok": True} if success else None,
            error=None if success else "Unauthorized",
            invalidated_provider=invalidated_providers[0] if invalidated_providers else None,
        )],
        provenance=DataProvenance(),
        trace_steps=[{
            "type": "tool_call",
            "tool_name": "test_tool",
            "arguments": {},
            "result": {"success": success},
        }],
        invalidated_providers=invalidated_providers or [],
    )


def _make_mixed_batch_result(invalidated_providers):
    """Batch with one successful tool and one failed (credential invalidated)."""
    return ToolExecutionBatchResult(
        results=[
            ToolExecutionResult(
                tool_name="asaas_create_customer",
                success=True,
                data={"id": "cust_123"},
            ),
            ToolExecutionResult(
                tool_name="mercadopago_get_balance",
                success=False,
                error="Unauthorized",
                invalidated_provider=invalidated_providers[0],
            ),
        ],
        provenance=DataProvenance(),
        trace_steps=[
            {"type": "tool_call", "tool_name": "asaas_create_customer",
             "arguments": {}, "result": {"success": True}},
            {"type": "tool_call", "tool_name": "mercadopago_get_balance",
             "arguments": {}, "result": {"success": False}},
        ],
        invalidated_providers=invalidated_providers,
    )


# ─── Bug A: finish_reason="error" ───────────────────────────────


class TestFinishReasonError:

    @pytest.mark.asyncio
    async def test_error_finish_reason_raises_llm_call_failed(self):
        """finish_reason='error' should raise LLMCallFailedError immediately."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.generate = AsyncMock(return_value=LLMResponse(
            content="Error calling Gemini API: INVALID_ARGUMENT",
            finish_reason="error",
            usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        ))

        loop = _make_loop(llm_mock=llm)

        with pytest.raises(LLMCallFailedError, match="LLM API retornou erro"):
            await loop._call_llm_with_retry(
                messages=[LLMMessage(role="user", content="test")],
                tools=None,
                retries_remaining=2,
            )

    @pytest.mark.asyncio
    async def test_error_finish_reason_not_retried(self):
        """finish_reason='error' should NOT trigger retry — LLM called exactly once."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.generate = AsyncMock(return_value=LLMResponse(
            content="Error",
            finish_reason="error",
            usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        ))

        loop = _make_loop(llm_mock=llm)

        with pytest.raises(LLMCallFailedError):
            await loop._call_llm_with_retry(
                messages=[LLMMessage(role="user", content="test")],
                tools=None,
                retries_remaining=3,
            )

        assert llm.generate.call_count == 1

    @pytest.mark.asyncio
    async def test_error_finish_reason_sets_is_failed_in_loop(self):
        """Full loop run with finish_reason='error' should set is_failed=True."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=LLMResponse(
            content="Error calling Gemini API: bad request",
            finish_reason="error",
            usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        ))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        loop = _make_loop(llm_mock=llm, executor_mock=executor)

        user = MagicMock()
        result = await loop.run(
            messages=[LLMMessage(role="user", content="test")],
            tools=None,
            user=user,
        )

        assert result.is_failed is True
        assert result.terminated_reason == "error"

    @pytest.mark.asyncio
    async def test_none_response_still_retried(self):
        """None response should be retried (transient failure)."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.generate = AsyncMock(side_effect=[
            None,  # First attempt: None (transient)
            _make_text_response("OK"),  # Second attempt: success
        ])

        loop = _make_loop(
            llm_mock=llm,
            config=LoopConfig(max_rounds=3, max_retries_total=2, retry_delay_seconds=0),
        )

        response, retries = await loop._call_llm_with_retry(
            messages=[LLMMessage(role="user", content="test")],
            tools=None,
            retries_remaining=2,
        )

        assert response.content == "OK"
        assert retries == 1
        assert llm.generate.call_count == 2


# ─── Bug B: _append_tool_results Gemini branch ──────────────────


class TestAppendToolResultsGemini:

    def test_gemini_uses_format_tool_result(self):
        """Gemini branch should delegate to llm.format_tool_result."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.format_tool_result.return_value = LLMMessage(
            role="user",
            content='{"success": true}',
            tool_call_id="call_1",
        )

        loop = _make_loop(llm_mock=llm)

        response = MagicMock()
        response.content = ""
        response.tool_calls = [ToolCall(id="call_1", name="get_balance", arguments={})]

        messages = [LLMMessage(role="user", content="test")]
        result = loop._append_tool_results(
            messages=messages,
            response=response,
            results=[{"success": True, "data": {"balance": 100}, "error": None}],
        )

        llm.format_tool_result.assert_called_once_with(
            tool_call_id="call_1",
            result={"success": True, "data": {"balance": 100}, "error": None},
        )
        # Last message should be the formatted result with role="user"
        assert result[-1].role == "user"
        assert result[-1].tool_call_id == "call_1"

    def test_openai_branch_uses_role_tool(self):
        """OpenAI branch should keep role='tool' (unchanged behavior)."""
        llm = MagicMock()
        loop = _make_loop(llm_mock=llm, provider_name="openai")

        response = MagicMock()
        response.content = ""
        response.tool_calls = [ToolCall(id="call_1", name="get_balance", arguments={})]

        messages = [LLMMessage(role="user", content="test")]
        result = loop._append_tool_results(
            messages=messages,
            response=response,
            results=[{"success": True, "data": {}, "error": None}],
        )

        # Last message should have role="tool" for OpenAI
        assert result[-1].role == "tool"
        assert result[-1].tool_call_id == "call_1"


# ─── Bug D: Credential invalidation abort ────────────────────────


class TestCredentialInvalidationAbort:

    @pytest.mark.asyncio
    async def test_loop_aborts_on_credential_invalidation(self):
        """Loop should abort immediately when a credential is invalidated."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=_make_tool_response("mercadopago_list_customers"))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_batch_result(
            success=False,
            invalidated_providers=["mercadopago"],
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        result = await loop.run(
            messages=[LLMMessage(role="user", content="lista meus clientes")],
            tools=[{"name": "mercadopago_list_customers"}],
            user=user,
        )

        assert result.terminated_reason == "credential_invalidated"
        assert "mercadopago" in result.content
        assert result.is_failed is False  # not a technical failure

    @pytest.mark.asyncio
    async def test_loop_content_mentions_provider(self):
        """Abort message should mention the provider name."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=_make_tool_response("google_calendar_list_events"))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_batch_result(
            success=False,
            invalidated_providers=["google_calendar"],
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        result = await loop.run(
            messages=[LLMMessage(role="user", content="meus eventos")],
            tools=[{"name": "google_calendar_list_events"}],
            user=user,
        )

        assert "google_calendar" in result.content
        assert "expirou" in result.content or "revogada" in result.content

    @pytest.mark.asyncio
    async def test_loop_does_not_call_llm_after_invalidation(self):
        """After credential invalidation, LLM should NOT be called again."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=_make_tool_response("asaas_get_balance"))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_batch_result(
            success=False,
            invalidated_providers=["asaas"],
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        await loop.run(
            messages=[LLMMessage(role="user", content="saldo")],
            tools=[{"name": "asaas_get_balance"}],
            user=user,
        )

        # LLM called once (initial), then executor invalidated → loop broke
        assert llm.generate.call_count == 1

    @pytest.mark.asyncio
    async def test_no_invalidation_continues_loop(self):
        """Without invalidation, loop should continue normally."""
        tool_response = _make_tool_response("asaas_get_balance")
        text_response = _make_text_response("Seu saldo é R$ 100,00")

        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(side_effect=[tool_response, text_response])
        llm.format_tool_result.return_value = LLMMessage(
            role="user",
            content='{"success": true, "data": {"balance": 100}}',
            tool_call_id="call_1",
        )

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_batch_result(
            success=True,
            invalidated_providers=None,
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        result = await loop.run(
            messages=[LLMMessage(role="user", content="saldo")],
            tools=[{"name": "asaas_get_balance"}],
            user=user,
        )

        assert result.terminated_reason == "natural"
        assert result.content == "Seu saldo é R$ 100,00"
        assert llm.generate.call_count == 2  # tool call + final response


# ─── Batch abort includes successful mutations ────────────────


class TestBatchAbortIncludesSuccesses:

    @pytest.mark.asyncio
    async def test_abort_message_includes_successful_tools(self):
        """When a batch has mixed results, abort message should list successes."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=LLMResponse(
            content="",
            tool_calls=[
                ToolCall(id="call_1", name="asaas_create_customer", arguments={}),
                ToolCall(id="call_2", name="mercadopago_get_balance", arguments={}),
            ],
            finish_reason="tool_calls",
            usage={"input_tokens": 10, "output_tokens": 20, "total_tokens": 30},
        ))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_mixed_batch_result(
            invalidated_providers=["mercadopago"],
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        result = await loop.run(
            messages=[LLMMessage(role="user", content="cria cliente e mostra saldo")],
            tools=[
                {"name": "asaas_create_customer"},
                {"name": "mercadopago_get_balance"},
            ],
            user=user,
        )

        assert result.terminated_reason == "credential_invalidated"
        assert "mercadopago" in result.content
        assert "asaas_create_customer" in result.content
        assert "concluídas" in result.content

    @pytest.mark.asyncio
    async def test_abort_message_no_successes_omits_nota(self):
        """When all tools in batch failed, abort message should NOT include Nota."""
        llm = MagicMock()
        llm.provider_name = "gemini"
        llm.model = "gemini-2.0-flash"
        llm.generate = AsyncMock(return_value=_make_tool_response("mercadopago_get_balance"))

        executor = MagicMock()
        executor.reset_session_context = MagicMock()
        executor.execute = AsyncMock(return_value=_make_batch_result(
            success=False,
            invalidated_providers=["mercadopago"],
        ))

        loop = _make_loop(llm_mock=llm, executor_mock=executor)
        user = MagicMock()

        result = await loop.run(
            messages=[LLMMessage(role="user", content="saldo")],
            tools=[{"name": "mercadopago_get_balance"}],
            user=user,
        )

        assert result.terminated_reason == "credential_invalidated"
        assert "Nota" not in result.content
