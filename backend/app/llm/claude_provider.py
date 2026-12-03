"""Claude (Anthropic) LLM Provider implementation"""
import json
from typing import List, Dict, Any, Optional
import anthropic

from app.core.config import settings
from .base import BaseLLMProvider, LLMMessage, LLMResponse, ToolCall


class ClaudeProvider(BaseLLMProvider):
    """
    Claude 3.5 Sonnet provider implementation.
    
    Uses Anthropic's official SDK with function calling support.
    """
    
    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-20241022"):
        super().__init__(api_key, model)
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
    
    async def generate(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        thinking_budget: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate response using Claude API.

        Converts our standard format to Claude's format and back.
        """
        temp = temperature if temperature is not None else settings.DEFAULT_LLM_TEMPERATURE
        # Convert messages to Claude format
        claude_messages = []
        system_message = None
        
        for msg in messages:
            if msg.role == "system":
                system_message = msg.content
            else:
                # Try to parse content as JSON (for tool results)
                try:
                    parsed_content = json.loads(msg.content)
                    # If it's a dict or list, use it directly
                    if isinstance(parsed_content, (dict, list)):
                        content = parsed_content
                    else:
                        content = msg.content
                except (json.JSONDecodeError, TypeError):
                    content = msg.content
                
                claude_messages.append({
                    "role": msg.role,
                    "content": content
                })
        
        # Prepare API call
        kwargs = {
            "model": self.model,
            "messages": claude_messages,
            "max_tokens": max_tokens,
            "temperature": temp,
        }
        
        if system_message:
            kwargs["system"] = system_message
        
        if tools:
            kwargs["tools"] = self.format_tools(tools)
        
        # Call Claude API
        response = await self.client.messages.create(**kwargs)
        
        # Parse response
        content = ""
        tool_calls = []
        
        for block in response.content:
            # Handle text blocks
            if hasattr(block, 'text') and block.type == 'text':
                content += block.text
            # Handle tool use blocks
            elif hasattr(block, 'name') and block.type == 'tool_use':
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input
                ))
        
        # Determine finish reason
        finish_reason = "stop"
        if response.stop_reason == "tool_use":
            finish_reason = "tool_calls"
        elif response.stop_reason == "max_tokens":
            finish_reason = "length"
        
        return LLMResponse(
            content=content.strip(),
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=finish_reason,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens
            }
        )
    
    def format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert neutral format (parameters) to Anthropic format (input_schema)."""
        return [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "input_schema": tool["parameters"],
            }
            for tool in tools
        ]

    def format_tool_result(self, tool_call_id: str, result: Any) -> Dict[str, Any]:
        """
        Format tool result for Claude.
        
        Claude expects tool results as a content block in the next user message.
        Returns a dict that will be added to the content array.
        """
        # Convert result to string if needed
        if isinstance(result, dict) or isinstance(result, list):
            result_str = json.dumps(result, ensure_ascii=False, indent=2)
        else:
            result_str = str(result)
        
        return {
            "type": "tool_result",
            "tool_use_id": tool_call_id,
            "content": result_str
        }
    
    async def aclose(self) -> None:
        await self.client.aclose()

    @property
    def provider_name(self) -> str:
        return "claude"
