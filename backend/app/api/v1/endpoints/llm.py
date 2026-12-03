"""LLM Provider Management Endpoints"""
from fastapi import APIRouter, Depends, HTTPException
from typing import List, Optional
from pydantic import BaseModel

from app.core.config import settings
from app.core.deps import get_current_active_user
from app.llm import LLMFactory, LLM_COSTS, AVAILABLE_MODELS, DEFAULT_MODELS
from app.models.user import User

router = APIRouter()


class ProviderModel(BaseModel):
    """Model information"""
    id: str
    name: str
    description: str
    cost_per_1k_input: float
    cost_per_1k_output: float


class ProviderInfo(BaseModel):
    """Provider information with available models"""
    id: str
    name: str
    models: List[ProviderModel]
    default_model: str


class LLMConfigResponse(BaseModel):
    """Current LLM configuration"""
    current_provider: str
    current_model: str
    available_providers: List[ProviderInfo]
    fallback_enabled: bool


class CostComparisonItem(BaseModel):
    """Cost comparison for a model"""
    provider: str
    model: str
    cost_per_1k_input: float
    cost_per_1k_output: float
    estimated_cost_per_query: float  # Assuming average 500 input, 500 output tokens


@router.get("/providers", response_model=LLMConfigResponse)
async def get_llm_providers(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get available LLM providers and current configuration.
    
    Returns list of providers with their models and costs.
    """
    available = LLMFactory.get_available_providers(settings)
    
    # Enrich with cost information
    providers_with_costs = []
    for provider in available:
        models_with_costs = []
        for model in provider["models"]:
            costs = LLM_COSTS.get(model["id"], {"input": 0, "output": 0})
            models_with_costs.append(ProviderModel(
                id=model["id"],
                name=model["name"],
                description=model["description"],
                cost_per_1k_input=costs["input"],
                cost_per_1k_output=costs["output"],
            ))
        
        providers_with_costs.append(ProviderInfo(
            id=provider["id"],
            name=provider["name"],
            models=models_with_costs,
            default_model=provider["default_model"],
        ))
    
    # Check if fallback is enabled (more than one provider available)
    fallback_enabled = len(available) > 1
    
    return LLMConfigResponse(
        current_provider=settings.LLM_PROVIDER,
        current_model=settings.LLM_MODEL or DEFAULT_MODELS.get(settings.LLM_PROVIDER, ""),
        available_providers=providers_with_costs,
        fallback_enabled=fallback_enabled,
    )


@router.get("/cost-comparison", response_model=List[CostComparisonItem])
async def get_cost_comparison(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get cost comparison across all models.
    
    Shows estimated cost per query for each model.
    """
    comparison = []
    
    # Average tokens per query (estimate)
    avg_input_tokens = 500
    avg_output_tokens = 500
    
    for model_id, costs in LLM_COSTS.items():
        # Determine provider from model name
        if "claude" in model_id:
            provider = "claude"
        elif "gpt" in model_id:
            provider = "openai"
        elif "gemini" in model_id:
            provider = "gemini"
        else:
            provider = "unknown"
        
        # Calculate estimated cost per query
        input_cost = (avg_input_tokens / 1000) * costs["input"]
        output_cost = (avg_output_tokens / 1000) * costs["output"]
        total_cost = input_cost + output_cost
        
        comparison.append(CostComparisonItem(
            provider=provider,
            model=model_id,
            cost_per_1k_input=costs["input"],
            cost_per_1k_output=costs["output"],
            estimated_cost_per_query=round(total_cost, 6),
        ))
    
    # Sort by cost (cheapest first)
    comparison.sort(key=lambda x: x.estimated_cost_per_query)
    
    return comparison


@router.get("/models")
async def get_all_models(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get all available models with details.
    
    Simplified endpoint for model selection UI.
    """
    all_models = []
    
    for provider, models in AVAILABLE_MODELS.items():
        for model in models:
            costs = LLM_COSTS.get(model["id"], {"input": 0, "output": 0})
            all_models.append({
                "id": model["id"],
                "name": model["name"],
                "provider": provider.value,
                "description": model["description"],
                "costs": {
                    "input_per_1k": costs["input"],
                    "output_per_1k": costs["output"],
                },
                "is_default": model["id"] == DEFAULT_MODELS.get(provider),
            })
    
    return {"models": all_models}
