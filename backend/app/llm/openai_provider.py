"""OpenAI (ChatGPT) LLM Provider implementation"""
import json
from typing import List, Dict, Any, Optional
from openai import AsyncOpenAI

from app.core.config import settings
from .base import BaseLLMProvider, LLMMessage, LLMResponse, ToolCall


class OpenAIProvider(BaseLLMProvider):
    """
    OpenAI GPT-4 provider implementation.
    
    Uses OpenAI's official SDK with function calling support.
    """
    
    def __init__(self, api_key: str, model: str = "gpt-4-turbo-preview"):
        super().__init__(api_key, model)
        self.client = AsyncOpenAI(api_key=api_key)
    
    async def generate(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        thinking_budget: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate response using OpenAI API.

        Converts our standard format to OpenAI's format and back.
        """
        temp = temperature if temperature is not None else settings.DEFAULT_LLM_TEMPERATURE
        # Convert messages to OpenAI format
        openai_messages = []
        for msg in messages:
            if msg.role == "tool":
                # Tool responses need tool_call_id
                openai_messages.append({
                    "role": "tool",
                    "content": msg.content,
                    "tool_call_id": msg.tool_call_id
                })
            elif msg.role == "assistant" and msg.tool_calls:
                # Assistant message with tool calls
                openai_tool_calls = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments)
                        }
                    }
                    for tc in msg.tool_calls
                ]
                openai_messages.append({
                    "role": "assistant",
                    "content": msg.content or None,
                    "tool_calls": openai_tool_calls
                })
            else:
                openai_messages.append({
                    "role": msg.role,
                    "content": msg.content
                })
        
        # Prepare API call
        kwargs = {
            "model": self.model,
            "messages": openai_messages,
            "max_tokens": max_tokens,
            "temperature": temp,
        }
        
        if tools:
            kwargs["tools"] = self.format_tools(tools)
            kwargs["tool_choice"] = "auto"
        
        # Call OpenAI API
        response = await self.client.chat.completions.create(**kwargs)
        
        # Parse response
        message = response.choices[0].message
        content = message.content or ""
        tool_calls = []
        
        if message.tool_calls:
            for tc in message.tool_calls:
                tool_calls.append(ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=json.loads(tc.function.arguments)
                ))
        
        # Determine finish reason
        finish_reason = response.choices[0].finish_reason
        if finish_reason == "tool_calls":
            finish_reason = "tool_calls"
        elif finish_reason == "length":
            finish_reason = "length"
        else:
            finish_reason = "stop"
        
        return LLMResponse(
            content=content.strip(),
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=finish_reason,
            usage={
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            }
        )
    
    def format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert neutral format to OpenAI function calling format."""
        return [{"type": "function", "function": tool} for tool in tools]

    def format_tool_result(self, tool_call_id: str, result: Any) -> LLMMessage:
        """
        Format tool result for OpenAI.

        OpenAI expects tool results as a 'tool' role message.
        """
        # Convert result to string if needed
        if isinstance(result, dict) or isinstance(result, list):
            result_str = json.dumps(result, ensure_ascii=False, indent=2)
        else:
            result_str = str(result)
        
        return LLMMessage(
            role="tool",
            content=result_str
        )
    
    async def aclose(self) -> None:
        await self.client.close()

    @property
    def provider_name(self) -> str:
        return "openai"
