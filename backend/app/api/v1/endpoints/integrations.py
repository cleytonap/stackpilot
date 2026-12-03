"""
Integrations catalog endpoint.

Returns the full list of available providers from the AgentRegistry,
including auth type, category, instructions, and docs URL.
Used by IntegrationModal and the connect page to avoid hardcoded configs.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.agents.registry import get_agent_registry
from app.channels.integration_flow_service import _HIDDEN_PROVIDERS, get_allowed_providers
from app.core.deps import get_current_user_optional
from app.models.user import User

router = APIRouter()


class ProviderCatalogItem(BaseModel):
    id: str
    display_name: str
    description: str
    auth_type: str       # "api_key" | "oauth"
    category: str        # "payment" | "productivity" | "communication" | "crm"
    instructions: str
    docs_url: str


@router.get("/catalog", response_model=List[ProviderCatalogItem])
async def get_integration_catalog(
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Return integration providers visible to the current user.

    Hidden providers (e.g. asaas_sandbox) are always excluded.
    Non-admin users only see providers from USER_ALLOWED_PROVIDERS.
    """
    registry = get_agent_registry()
    allowed = get_allowed_providers(current_user) if current_user else None
    result = []
    for name in registry.list_agents():
        if name in _HIDDEN_PROVIDERS:
            continue
        if allowed is not None and name not in allowed:
            continue
        agent = registry.get_agent(name)
        if agent:
            result.append(ProviderCatalogItem(
                id=agent.name,
                display_name=agent.display_name,
                description=agent.description,
                auth_type=agent.auth_type,
                category=agent.category,
                instructions=agent.instructions,
                docs_url=agent.docs_url,
            ))
    return result
