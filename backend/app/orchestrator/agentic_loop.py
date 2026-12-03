"""
AgenticLoop - Multi-turn tool execution loop for LLM agents.

This class implements the agentic loop pattern where an LLM can make
multiple sequential tool calls, with each call's result informing the next.

Features:
- Configurable max rounds to prevent infinite loops
- Global retry budget (max_retries_total) for the entire interaction
- Loop detection to catch repetitive tool calls
- Full provenance tracking
- Structured trace for debugging
- Token/cost aggregation across all LLM calls

Based on patterns from AutoGen and LangChain AgentExecutor.
"""

import asyncio
import json
import logging
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.config import settings
from app.llm.base import BaseLLMProvider, LLMMessage
from app.llm.pricing import calculate_cost
from app.orchestrator.tool_executor import ToolExecutor, ToolExecutionBatchResult
from app.verification.data_provenance import DataProvenance

logger = logging.getLogger(__name__)


class AgenticLoopError(Exception):
    """Base exception for agentic loop errors."""
    pass


class MaxRoundsExceededError(AgenticLoopError):
    """Raised when max rounds is exceeded."""
    pass


class LLMCallFailedError(AgenticLoopError):
    """Raised when LLM call fails after all retries."""
    pass


class RepetitiveLoopDetectedError(AgenticLoopError):
    """Raised when repetitive tool calls are detected."""
    pass


@dataclass
class LoopConfig:
    """Configuration for the agentic loop."""

    max_rounds: int = 5
    """Maximum number of tool call rounds before forcing a response."""

    max_retries_total: int = 3
    """Global retry budget for the entire interaction (across all rounds).
    Replaces the former per-call retry limit to cap worst-case LLM calls at
    max_rounds + max_retries_total (8 with defaults) instead of the old
    max_rounds × max_retries_per_call (20)."""

    retry_delay_seconds: float = 1.0
    """Delay between retries."""

    detect_repetitive_loops: bool = True
    """Whether to detect and break repetitive tool call patterns."""

    repetitive_window_size: int = 3
    """Number of recent rounds to check for repetitive patterns."""

    temperature: float = field(default_factory=lambda: settings.DEFAULT_LLM_TEMPERATURE)
    """LLM temperature for responses."""

    max_tokens: int = 4000
    """Maximum tokens for LLM responses (thinking + visible text for thinking models)."""

    thinking_budget: Optional[int] = 2000
    """Thinking token budget for models that support extended reasoning (e.g. Gemini Flash).
    Allocates a portion of max_tokens to internal reasoning; remaining tokens are available
    for visible text. Set to 0 to disable thinking. Set to None to let the model decide.
    Non-thinking providers accept and ignore this parameter."""


@dataclass
class LoopResult:
    """Result of the agentic loop execution."""

    content: str
    """Final text response from the LLM."""

    tool_calls_made: List[str]
    """List of all tool names called during the loop."""

    rounds_executed: int
    """Number of rounds executed."""

    trace: List[Dict[str, Any]]
    """Full trace of the execution for debugging."""

    provenance: DataProvenance
    """Data provenance tracking."""

    execution_time_ms: int
    """Total execution time in milliseconds."""

    terminated_reason: str = "natural"
    """Reason for termination: 'natural', 'max_rounds', 'repetitive_loop', 'error'."""

    is_failed: bool = False
    """True when loop ended due to unrecoverable LLM failure."""

    # --- Token / cost tracking ---
    total_input_tokens: int = 0
    """Accumulated input tokens across all LLM calls in this loop."""

    total_output_tokens: int = 0
    """Accumulated output tokens across all LLM calls in this loop."""

    total_cost_usd: float = 0.0
    """Estimated total cost in USD for all LLM calls in this loop."""

    llm_calls_count: int = 0
    """Number of effective LLM calls made (excluding failed retry attempts)."""

    provider_metadata: Dict[str, Any] = field(default_factory=dict)
    """Provider-specific metadata (e.g. Anthropic cache hits, OpenAI reasoning tokens)."""


class AgenticLoop:
    """
    Executes multi-turn tool calling loops with an LLM.

    The loop continues until:
    1. LLM returns a response without tool calls (natural termination)
    2. Max rounds is reached (forced termination)
    3. Repetitive loop is detected (safety termination)
    4. An unrecoverable error occurs

    Usage:
        loop = AgenticLoop(llm_provider, tool_executor)
        result = await loop.run(messages, tools, user)
    """

    def __init__(
        self,
        llm: BaseLLMProvider,
        tool_executor: ToolExecutor,
        config: Optional[LoopConfig] = None
    ):
        """
        Initialize the AgenticLoop.

        Args:
            llm: LLM provider for generating responses
            tool_executor: Executor for running tool calls
            config: Loop configuration (uses defaults if not provided)
        """
        self.llm = llm
        self.tool_executor = tool_executor
        self.config = config or LoopConfig()

        # For loop detection
        self._recent_tool_calls: deque = deque(maxlen=self.config.repetitive_window_size)

    async def run(
        self,
        messages: List[LLMMessage],
        tools: List[Dict[str, Any]],
        user: Any
    ) -> LoopResult:
        """
        Execute the agentic loop.

        Args:
            messages: Initial conversation messages
            tools: Available tools for the LLM
            user: User making the request (for credential lookup)

        Returns:
            LoopResult with final content, trace, token totals, and metadata
        """
        start_time = time.time()
        provenance = DataProvenance()
        tool_calls_made: List[str] = []
        trace: List[Dict[str, Any]] = []
        terminated_reason = "natural"
        is_failed = False

        # Token / cost accumulators
        total_input_tokens = 0
        total_output_tokens = 0
        total_cost_usd = 0.0
        llm_calls_count = 0
        provider_metadata: Dict[str, Any] = {}

        # Global retry budget for this interaction
        retries_remaining = self.config.max_retries_total

        # Reset loop detection state
        self._recent_tool_calls.clear()

        # Reset tool executor session context
        self.tool_executor.reset_session_context()

        round_count = 0
        content = None

        while round_count < self.config.max_rounds:
            round_count += 1
            logger.info(f"[AgenticLoop] Round {round_count}/{self.config.max_rounds}")

            # Call LLM with retry logic, consuming from the global retry budget
            try:
                response, retries_used = await self._call_llm_with_retry(
                    messages, tools, retries_remaining
                )
                retries_remaining -= retries_used
                llm_calls_count += 1
            except LLMCallFailedError as e:
                logger.error(f"[AgenticLoop] LLM call failed after retries: {e}")
                terminated_reason = "error"
                is_failed = True
                content = "Desculpe, ocorreu um erro ao processar sua solicitação. Por favor, tente novamente."
                break

            # Accumulate token usage
            if response.usage:
                in_tok = response.usage.get("input_tokens", 0)
                out_tok = response.usage.get("output_tokens", 0)
                total_input_tokens += in_tok
                total_output_tokens += out_tok
                total_cost_usd += calculate_cost(
                    response.model or self.llm.model, in_tok, out_tok
                )
                # Collect provider-specific metadata (Anthropic cache hits, etc.)
                for key in ("cache_read_input_tokens", "cache_creation_input_tokens"):
                    if key in response.usage:
                        provider_metadata[key] = (
                            provider_metadata.get(key, 0) + response.usage[key]
                        )

            # No tool calls = natural termination
            if not response.tool_calls:
                content = response.content
                logger.info(f"[AgenticLoop] Natural termination at round {round_count}")

                # If no tools were ever called, mark as LLM inference
                if not tool_calls_made:
                    provenance.add_llm_inference(
                        inference="Resposta baseada em conhecimento geral do assistente",
                        confidence=0.7
                    )
                break

            # Check for repetitive loops
            current_signature = self._make_call_signature(response.tool_calls)
            if self._is_repetitive_loop(current_signature):
                logger.warning(f"[AgenticLoop] Repetitive loop detected: {current_signature}")
                terminated_reason = "repetitive_loop"
                if response.content:
                    content = response.content
                else:
                    # Force synthesis using accumulated context — same pattern as max_rounds
                    try:
                        final_response, retries_used = await self._call_llm_with_retry(
                            messages, tools=None, retries_remaining=retries_remaining
                        )
                        content = final_response.content
                        retries_remaining -= retries_used
                        llm_calls_count += 1
                        if final_response.usage:
                            in_tok = final_response.usage.get("input_tokens", 0)
                            out_tok = final_response.usage.get("output_tokens", 0)
                            total_input_tokens += in_tok
                            total_output_tokens += out_tok
                            total_cost_usd += calculate_cost(
                                final_response.model or self.llm.model, in_tok, out_tok
                            )
                    except LLMCallFailedError:
                        is_failed = True
                        content = "Não foi possível completar a operação após várias tentativas."
                break

            self._recent_tool_calls.append(current_signature)

            # Execute tool calls
            logger.info(f"[AgenticLoop] Executing {len(response.tool_calls)} tool(s): {[tc.name for tc in response.tool_calls]}")
            execution_result = await self.tool_executor.execute(user, response.tool_calls)

            # Update tracking
            tool_calls_made.extend([tc.name for tc in response.tool_calls])
            for source in execution_result.provenance.sources:
                provenance.sources.append(source)

            # Add trace steps
            for step in execution_result.trace_steps:
                step["round"] = round_count
                step["step"] = len(trace) + 1
                trace.append(step)

            # Abort: credential invalidated mid-loop — inform user and stop
            if execution_result.invalidated_providers:
                provider = execution_result.invalidated_providers[0]
                terminated_reason = "credential_invalidated"
                content = (
                    f"A conexão com {provider} expirou ou foi revogada. "
                    f"Não consegui renovar automaticamente. "
                    f"Para reconectar, peça para configurar a integração novamente."
                )
                # Include successful mutations so the user knows what DID happen
                success_tools = [r.tool_name for r in execution_result.results if r.success]
                if success_tools:
                    content += (
                        f"\n\nNota: as seguintes ações foram concluídas antes do erro: "
                        f"{', '.join(success_tools)}."
                    )
                logger.warning(
                    f"[AgenticLoop] Abortando loop: credencial invalidada para "
                    f"{execution_result.invalidated_providers}"
                )
                break

            # Bypass síntese: tool entregou texto pronto ao usuário (ex.: link OAuth)
            # — re-sintetizar perderia formatação crítica.
            bypass_result = next(
                (r for r in execution_result.results if getattr(r, "bypass_llm_synthesis", False)),
                None,
            )
            if bypass_result is not None:
                content = bypass_result.user_message or (bypass_result.data or {}).get("message", "")
                terminated_reason = "bypass_llm_synthesis"
                logger.info(
                    f"[AgenticLoop] Bypass: returning {bypass_result.tool_name} "
                    "message directly (bypass_llm_synthesis=True)"
                )
                break

            # Append tool results to messages for next LLM call
            messages = self._append_tool_results(
                messages=messages,
                response=response,
                results=execution_result.to_dict_list()
            )

        # Max rounds reached without natural termination
        if content is None:
            logger.warning(f"[AgenticLoop] Max rounds ({self.config.max_rounds}) reached, forcing final response")
            terminated_reason = "max_rounds"

            # Force a response without tools
            try:
                final_response, retries_used = await self._call_llm_with_retry(
                    messages, tools=None, retries_remaining=retries_remaining
                )
                content = final_response.content
                llm_calls_count += 1
                if final_response.usage:
                    in_tok = final_response.usage.get("input_tokens", 0)
                    out_tok = final_response.usage.get("output_tokens", 0)
                    total_input_tokens += in_tok
                    total_output_tokens += out_tok
                    total_cost_usd += calculate_cost(
                        final_response.model or self.llm.model, in_tok, out_tok
                    )
            except LLMCallFailedError:
                is_failed = True
                content = "A operação excedeu o número máximo de etapas. Por favor, tente uma solicitação mais específica."

        execution_time_ms = int((time.time() - start_time) * 1000)

        return LoopResult(
            content=content or "",
            tool_calls_made=tool_calls_made,
            rounds_executed=round_count,
            trace=trace,
            provenance=provenance,
            execution_time_ms=execution_time_ms,
            terminated_reason=terminated_reason,
            is_failed=is_failed,
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
            total_cost_usd=round(total_cost_usd, 6),
            llm_calls_count=llm_calls_count,
            provider_metadata=provider_metadata,
        )

    async def _call_llm_with_retry(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[Dict[str, Any]]],
        retries_remaining: int,
    ) -> Tuple[Any, int]:
        """
        Call LLM with retry logic, consuming from the global retry budget.

        Args:
            messages: Conversation messages
            tools: Available tools (None to force text response)
            retries_remaining: How many retries are left in the global budget.

        Returns:
            Tuple of (LLM response, retries_consumed).

        Raises:
            LLMCallFailedError: If the call fails and no retries remain.
        """
        last_error = None
        retries_consumed = 0

        # First attempt + up to retries_remaining retries
        max_attempts = 1 + retries_remaining

        for attempt in range(max_attempts):
            try:
                response = await self.llm.generate(
                    messages=messages,
                    tools=tools,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    thinking_budget=self.config.thinking_budget,
                )

                if response is not None:
                    if response.finish_reason == "error":
                        raise LLMCallFailedError(
                            f"LLM API retornou erro: {response.content}"
                        )
                    if response.finish_reason == "length":
                        logger.warning(
                            f"[AgenticLoop] LLM response truncated (finish_reason=length). "
                            f"max_tokens={self.config.max_tokens}, thinking_budget={self.config.thinking_budget}. "
                            f"Consider increasing max_tokens or reducing thinking_budget."
                        )
                    return response, retries_consumed

                logger.warning(f"[AgenticLoop] LLM returned None on attempt {attempt + 1}")

            except LLMCallFailedError:
                raise  # Do not retry on structured API errors (finish_reason="error")
            except Exception as e:
                last_error = e
                logger.warning(f"[AgenticLoop] LLM call failed on attempt {attempt + 1}: {e}")

            # Wait before retry (except on last attempt)
            if attempt < max_attempts - 1:
                retries_consumed += 1
                await asyncio.sleep(self.config.retry_delay_seconds)

        raise LLMCallFailedError(
            f"LLM call failed after {max_attempts} attempt(s). Last error: {last_error}"
        )

    def _make_call_signature(self, tool_calls: List[Any]) -> tuple:
        """
        Build a hashable signature from tool calls including their arguments.

        Two calls to the same tool with different arguments (e.g. different
        date filters or offsets) produce distinct signatures and are NOT
        treated as repetitive.

        Args:
            tool_calls: List of ToolCall objects from the LLM response.

        Returns:
            Sorted tuple of (tool_name, serialized_args) pairs.
        """
        items = []
        for tc in tool_calls:
            args_str = json.dumps(tc.arguments, sort_keys=True) if tc.arguments else ""
            items.append((tc.name, args_str))
        return tuple(sorted(items))

    def _is_repetitive_loop(self, current_signature: tuple) -> bool:
        """
        Check if the current tool calls indicate a repetitive loop.

        A repetitive loop is detected when the same call signature
        (tool names + arguments) appears multiple times in the recent window.
        Uses _make_call_signature() to build the signature, so calls with
        different arguments are treated as distinct.

        Args:
            current_signature: Sorted tuple of (tool_name, args_str) pairs,
                as returned by _make_call_signature().

        Returns:
            True if repetitive loop detected
        """
        if not self.config.detect_repetitive_loops:
            return False

        if len(self._recent_tool_calls) < 2:
            return False

        # Check if current signature matches the last N calls
        matches = sum(1 for prev in self._recent_tool_calls if prev == current_signature)
        return matches >= 2

    def _append_tool_results(
        self,
        messages: List[LLMMessage],
        response: Any,
        results: List[Dict[str, Any]]
    ) -> List[LLMMessage]:
        """
        Append tool results to messages for the next LLM call.

        Handles different formats for different LLM providers.

        Args:
            messages: Current messages
            response: LLM response with tool calls
            results: Tool execution results

        Returns:
            Updated messages list
        """
        if self.llm.provider_name == "openai":
            # OpenAI: assistant message with tool_calls, then role="tool" messages
            messages.append(LLMMessage(
                role="assistant",
                content=response.content or "",
                tool_calls=response.tool_calls
            ))

            for tool_call, result in zip(response.tool_calls, results):
                result_str = json.dumps(result, ensure_ascii=False)
                messages.append(LLMMessage(
                    role="tool",
                    content=result_str,
                    tool_call_id=tool_call.id
                ))
        elif self.llm.provider_name == "gemini":
            # Gemini: assistant message with tool_calls, then role="user" messages
            # with tool_call_id (Gemini API requires role="user" for function responses)
            messages.append(LLMMessage(
                role="assistant",
                content=response.content or "",
                tool_calls=response.tool_calls
            ))

            for tool_call, result in zip(response.tool_calls, results):
                formatted = self.llm.format_tool_result(
                    tool_call_id=tool_call.id,
                    result=result
                )
                messages.append(formatted)
        else:
            # Claude: assistant message with tool_use blocks, then user with tool_result
            assistant_content = []
            if response.content:
                assistant_content.append({"type": "text", "text": response.content})

            for tool_call in response.tool_calls:
                assistant_content.append({
                    "type": "tool_use",
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "input": tool_call.arguments
                })

            messages.append(LLMMessage(
                role="assistant",
                content=json.dumps(assistant_content)
            ))

            # Format tool results for Claude
            tool_result_blocks = []
            for tool_call, result in zip(response.tool_calls, results):
                # Claude's format_tool_result returns a dict, but the interface says LLMMessage.
                # Currently ClaudeProvider returns a dict, which AgenticLoop expects here.
                # If it ever returns an LLMMessage, we'll need to adapt.
                formatted = self.llm.format_tool_result(
                    tool_call_id=tool_call.id,
                    result=result
                )
                if hasattr(formatted, "to_dict"):
                    tool_result_blocks.append(formatted.to_dict())
                else:
                    tool_result_blocks.append(formatted)

            messages.append(LLMMessage(
                role="user",
                content=json.dumps(tool_result_blocks)
            ))

        return messages
