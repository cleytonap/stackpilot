"""
Unified LLM Pricing Module

Single source of truth for all LLM model costs.

IMPORTANT: Do NOT add pricing in any other file.
Files that previously held their own pricing dicts:
  - llm/base.py      → removed (LLM_COSTS, calculate_cost)
  - usage_logger.py  → removed (LLM_COSTS, estimate_cost)
  - gemini_provider.py → removed (MODEL_COSTS inline)

All callers must import from here.
"""

from typing import Dict

# Cost per 1M tokens in USD.
# Format: {"input": float, "output": float}
LLM_COSTS: Dict[str, Dict[str, float]] = {
    # --- Claude (Anthropic) ---
    "claude-sonnet-4-5-20250929": {"input": 3.0, "output": 15.0},
    "claude-haiku-4-5-20251001": {"input": 1.0, "output": 5.0},
    "claude-opus-4-6": {"input": 5.0, "output": 25.0},
    "claude-3-opus-20240229": {"input": 15.0, "output": 75.0},
    "claude-3-sonnet-20240229": {"input": 3.0, "output": 15.0},
    "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},

    # --- OpenAI ---
    "gpt-4o": {"input": 2.50, "output": 10.0},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "o1": {"input": 15.0, "output": 60.0},
    "o1-mini": {"input": 0.55, "output": 2.20},
    "o3": {"input": 2.0, "output": 8.0},
    "o3-mini": {"input": 0.55, "output": 2.20},
    "gpt-4-turbo-preview": {"input": 10.0, "output": 30.0},
    "gpt-4-turbo": {"input": 10.0, "output": 30.0},
    "gpt-4": {"input": 30.0, "output": 60.0},
 
    # --- Google Gemini ---
    "gemini-3.1-pro": {"input": 2.0, "output": 12.0},
    "gemini-3.1-pro-preview": {"input": 2.0, "output": 12.0},
    "gemini-3-flash-preview": {"input": 0.50, "output": 3.0},
    "gemini-3.1-flash-lite-preview": {"input": 0.25, "output": 1.50},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.0},
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
}

# Fallback for models not listed above.
# Matches current Claude Sonnet pricing — conservative but reasonable.
_FALLBACK_COST: Dict[str, float] = {"input": 3.0, "output": 15.0}


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """
    Calculate the estimated cost of an LLM call.

    Args:
        model: Model identifier (e.g. "claude-sonnet-4-5-20250929").
        input_tokens: Number of input/prompt tokens used.
        output_tokens: Number of output/completion tokens generated.

    Returns:
        Estimated cost in USD, rounded to 6 decimal places.
    """
    costs = LLM_COSTS.get(model, _FALLBACK_COST)
    input_cost = (input_tokens / 1_000_000) * costs["input"]
    output_cost = (output_tokens / 1_000_000) * costs["output"]
    return round(input_cost + output_cost, 6)
