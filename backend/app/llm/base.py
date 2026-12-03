"""Base LLM Provider abstraction for pluggable LLM backends"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

from app.core.config import settings


class LLMProvider(str, Enum):
    """Supported LLM providers"""
    CLAUDE = "claude"
    OPENAI = "openai"
    GEMINI = "gemini"


@dataclass
class ToolCall:
    """Represents a tool/function call from LLM"""
    id: str
    name: str  # Agent action name (e.g., "asaas_list_customers")
    arguments: Dict[str, Any]
    thought_signature: Optional[bytes] = None  # Gemini thinking models require this to be preserved


@dataclass
class LLMMessage:
    """Standard message format across providers"""
    role: str  # "user", "assistant", "system", "tool"
    content: str
    tool_call_id: Optional[str] = None  # Required for OpenAI tool responses
    tool_calls: Optional[List["ToolCall"]] = None  # For assistant messages with tool calls


@dataclass
class LLMResponse:
    """Standard response format across providers"""
    content: str
    tool_calls: Optional[List[ToolCall]] = None
    finish_reason: str = "stop"  # "stop", "tool_calls", "length"
    usage: Optional[Dict[str, int]] = None  # tokens used
    cost_usd: Optional[float] = None  # estimated cost in USD
    model: Optional[str] = None  # model used
    provider: Optional[str] = None  # provider used



class BaseLLMProvider(ABC):
    """
    Abstract base class for LLM providers.
    
    Allows easy swapping between Claude, OpenAI, or any future LLM.
    """
    
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
    
    @abstractmethod
    async def generate(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        thinking_budget: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate a response from the LLM.

        Args:
            messages: Conversation history
            tools: Available tools/functions for the LLM to call
            temperature: Sampling temperature (0-1). Defaults to settings.DEFAULT_LLM_TEMPERATURE.
            max_tokens: Maximum tokens to generate

        Returns:
            LLMResponse with content and optional tool calls
        """
        pass
    
    def format_tools(self, tools: List[Dict[str, Any]]) -> Any:
        """
        Convert neutral JSON Schema tool format to this provider's wire format.

        The neutral format uses the key "parameters" (JSON Schema standard).
        Each provider must override this to adapt to its own API contract:
          - Claude  → "input_schema"
          - OpenAI  → {"type": "function", "function": {...}}
          - Gemini  → genai.protos.Tool list

        Default implementation returns tools unchanged (useful for testing).
        """
        return tools

    @abstractmethod
    def format_tool_result(self, tool_call_id: str, result: Any) -> LLMMessage:
        """
        Format a tool execution result for the LLM.
        
        Args:
            tool_call_id: ID of the tool call
            result: Result from tool execution
            
        Returns:
            LLMMessage with the formatted result
        """
        pass
    
    async def aclose(self) -> None:
        """Close any underlying HTTP connections. Override in providers that hold clients."""
        pass

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name"""
        pass
