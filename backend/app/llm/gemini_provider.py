"""Google Gemini LLM Provider implementation"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

try:
    from google import genai
    from google.genai import types
    _GENAI_IMPORT_ERROR: Optional[Exception] = None
except Exception as exc:
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    _GENAI_IMPORT_ERROR = exc

from app.core.config import settings
from .base import BaseLLMProvider, LLMMessage, LLMResponse, ToolCall
from .pricing import calculate_cost


class GeminiProvider(BaseLLMProvider):
    """
    Google Gemini provider implementation using the Google Gen AI SDK.
    """

    def __init__(self, api_key: str, model: str = "gemini-1.5-flash"):
        super().__init__(api_key, model)
        if _GENAI_IMPORT_ERROR is not None or genai is None or types is None:
            raise ImportError(
                "GeminiProvider requer o SDK `google-genai`. "
                "Ative o venv e instale dependências com "
                "`pip install -r requirements.txt`."
            ) from _GENAI_IMPORT_ERROR
        self.client = genai.Client(api_key=api_key)
        # Safety settings - allow all for business use
        self.safety_settings = [
            types.SafetySetting(
                category="HARM_CATEGORY_HARASSMENT",
                threshold="BLOCK_NONE",
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_HATE_SPEECH",
                threshold="BLOCK_NONE",
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                threshold="BLOCK_NONE",
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_DANGEROUS_CONTENT",
                threshold="BLOCK_NONE",
            ),
        ]

    def format_tools(self, tools: List[Dict[str, Any]]) -> Optional[List[types.Tool]]:
        """Convert neutral format to Gemini format."""
        return self._convert_tools_to_gemini_format(tools)

    def _convert_tools_to_gemini_format(
        self, tools: List[Dict[str, Any]]
    ) -> Optional[List[types.Tool]]:
        """Convert our standard tool format to Gemini's format."""
        if not tools:
            return None

        function_declarations: List[types.FunctionDeclaration] = []
        for tool in tools:
            function_declarations.append(
                types.FunctionDeclaration(
                    name=tool["name"],
                    description=tool.get("description", ""),
                    parameters_json_schema=tool.get("parameters", {"type": "object"}),
                )
            )

        return [types.Tool(function_declarations=function_declarations)]

    async def generate(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        thinking_budget: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate response using Gemini API.

        Converts our standard format to Gemini's format and back.
        """
        temp = (
            temperature
            if temperature is not None
            else settings.DEFAULT_LLM_TEMPERATURE
        )
        system_instruction = None
        contents: List[types.Content] = []
        tool_name_by_call_id = self._map_tool_call_ids(messages)

        for msg in messages:
            if msg.role == "system":
                system_instruction = msg.content
                continue

            if msg.role == "user":
                if msg.tool_call_id is not None:
                    # Tool result formatted as user message (correct Gemini pattern)
                    # Gemini requires name matching ^[a-zA-Z0-9_]+$ — use safe fallback
                    tool_name = tool_name_by_call_id.get(
                        msg.tool_call_id, "unknown_tool"
                    )
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[
                                types.Part.from_function_response(
                                    name=tool_name,
                                    response={"result": msg.content},
                                )
                            ],
                        )
                    )
                else:
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[types.Part.from_text(text=msg.content or "")],
                        )
                    )
                continue

            if msg.role == "assistant":
                assistant_content = self._assistant_message_to_content(msg)
                if assistant_content is not None:
                    contents.append(assistant_content)
                continue

        config_kwargs: Dict[str, Any] = {
            "temperature": temp,
            "max_output_tokens": max_tokens,
            "safety_settings": self.safety_settings,
        }
        if thinking_budget is not None:
            try:
                config_kwargs["thinking_config"] = types.ThinkingConfig(
                    thinking_budget=thinking_budget
                )
            except Exception as e:
                logger.warning(
                    f"[GeminiProvider] ThinkingConfig não suportado pela versão do SDK "
                    f"(thinking_budget={thinking_budget}): {e}. "
                    f"Prosseguindo sem thinking budget."
                )
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction

        gemini_tools = self.format_tools(tools) if tools else None
        if gemini_tools:
            config_kwargs["tools"] = gemini_tools

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model,
                contents=contents or "",
                config=types.GenerateContentConfig(**config_kwargs),
            )
        except Exception as e:
            if self._is_transient_error(e):
                # Re-raise so _call_llm_with_retry can retry
                raise
            return LLMResponse(
                content=f"Error calling Gemini API: {str(e)}",
                finish_reason="error",
                usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            )

        content_text, tool_calls = self._parse_response_content(response)

        finish_reason = "stop"
        if tool_calls:
            finish_reason = "tool_calls"
        elif response.candidates and response.candidates[0].finish_reason:
            reason = response.candidates[0].finish_reason
            reason_name = getattr(reason, "name", str(reason))
            if "MAX_TOKENS" in reason_name:
                finish_reason = "length"

        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        if response.usage_metadata:
            prompt_tokens = getattr(response.usage_metadata, "prompt_token_count", 0)
            output_tokens = getattr(
                response.usage_metadata, "candidates_token_count", 0
            ) or getattr(response.usage_metadata, "response_token_count", 0)
            total_tokens = getattr(response.usage_metadata, "total_token_count", 0)
            usage = {
                "input_tokens": prompt_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens or (prompt_tokens + output_tokens),
            }

        return LLMResponse(
            content=content_text.strip(),
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=finish_reason,
            usage=usage,
        )

    def _assistant_message_to_content(
        self, msg: LLMMessage
    ) -> Optional[types.Content]:
        """Convert assistant message into Gemini model content."""
        parts: List[types.Part] = []
        if msg.content:
            parts.append(types.Part.from_text(text=msg.content))

        if msg.tool_calls:
            for tc in msg.tool_calls:
                part = types.Part.from_function_call(
                    name=tc.name,
                    args=tc.arguments or {},
                )
                if tc.thought_signature:
                    part.thought_signature = tc.thought_signature
                parts.append(part)

        if not parts:
            return None

        return types.Content(role="model", parts=parts)

    def _map_tool_call_ids(self, messages: List[LLMMessage]) -> Dict[str, str]:
        """Build a map from tool_call_id to function name for tool responses."""
        tool_name_by_call_id: Dict[str, str] = {}
        for msg in messages:
            if msg.role != "assistant" or not msg.tool_calls:
                continue
            for tool_call in msg.tool_calls:
                tool_name_by_call_id[tool_call.id] = tool_call.name
        return tool_name_by_call_id

    def _parse_response_content(self, response: Any) -> tuple[str, List[ToolCall]]:
        """Parse text and function calls from Gemini response."""
        parts: List[Any] = []
        if response.candidates and response.candidates[0].content:
            parts = response.candidates[0].content.parts or []
        elif getattr(response, "parts", None):
            parts = response.parts

        content_chunks: List[str] = []
        tool_calls: List[ToolCall] = []

        for part in parts:
            if getattr(part, "text", None):
                content_chunks.append(part.text)

            if getattr(part, "function_call", None):
                function_call = part.function_call
                arguments = self._normalize_arguments(
                    getattr(function_call, "args", None)
                )
                tool_calls.append(
                    ToolCall(
                        id=getattr(function_call, "id", None)
                        or f"gemini_{function_call.name}_{len(tool_calls)}",
                        name=function_call.name,
                        arguments=arguments,
                        thought_signature=getattr(part, "thought_signature", None)
                        or None,
                    )
                )

        return "".join(content_chunks), tool_calls

    def _normalize_arguments(self, args: Any) -> Dict[str, Any]:
        """Normalize SDK-specific arguments object to plain dict."""
        if args is None:
            return {}
        if isinstance(args, dict):
            return args
        if hasattr(args, "model_dump"):
            dumped = args.model_dump()
            return dumped if isinstance(dumped, dict) else {}
        try:
            return dict(args)
        except Exception:
            return {}

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        """Check if an exception is transient and should be retried.

        Transient: timeouts, rate limits (429), server errors (5xx).
        Structural: INVALID_ARGUMENT, permission denied, etc — no retry.
        """
        exc_str = str(exc).upper()
        # Timeout errors
        if isinstance(exc, (TimeoutError, ConnectionError)):
            return True
        # Rate limit / server errors via HTTP status
        for code in ("429", "500", "502", "503", "504"):
            if code in exc_str:
                return True
        # Google SDK specific patterns
        for pattern in ("DEADLINE_EXCEEDED", "UNAVAILABLE", "RESOURCE_EXHAUSTED"):
            if pattern in exc_str:
                return True
        return False

    def format_tool_result(self, tool_call_id: str, result: Any) -> LLMMessage:
        """
        Format tool result for Gemini.

        Gemini API requires tool results as role="user" messages with
        Part.from_function_response — NOT role="tool" (which is only valid for OpenAI).
        """
        if isinstance(result, (dict, list)):
            result_str = json.dumps(result, ensure_ascii=False, indent=2)
        else:
            result_str = str(result)

        return LLMMessage(
            role="user",
            content=result_str,
            tool_call_id=tool_call_id,
        )

    async def aclose(self) -> None:
        """Close underlying async client connections."""
        await self.client.aio.aclose()

    def get_cost_estimate(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for this query based on token usage. Returns cost in USD."""
        return calculate_cost(self.model, input_tokens, output_tokens)

    @property
    def provider_name(self) -> str:
        return "gemini"
