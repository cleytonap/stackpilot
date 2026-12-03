"""
IntegrationFlowService — Reusable integration setup logic.

Extracted from OnboardingService to be shared between:
- OnboardingService (WhatsApp onboarding flow)
- start_integration_setup tool (QueryOrchestrator)
- Future: any channel that needs to guide users through integration setup

Responsibilities:
- Generate secure ConnectToken links
- Return provider-specific setup messages (via BaseAgent.get_setup_message)
- List available (non-configured) providers
- Resolve provider aliases from user text input
"""

import logging
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from app.core.config import settings
from app.models.connect_token import ConnectToken

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from app.agents.registry import AgentRegistry

logger = logging.getLogger(__name__)


def get_allowed_providers(user) -> Optional[set]:
    """Return the set of providers a user is allowed to connect.

    - Admin users (``role == "admin"`` or ``is_superuser``) → ``None`` (no restriction).
    - Regular users → set parsed from ``settings.USER_ALLOWED_PROVIDERS``.
    - If the setting is empty, returns ``None`` (no restriction for anyone).
    """
    allowed_csv = settings.USER_ALLOWED_PROVIDERS.strip()
    if not allowed_csv:
        return None  # no restriction configured

    is_admin = getattr(user, "role", None) == "admin" or getattr(user, "is_superuser", False)
    if is_admin:
        return None  # admins can use everything

    return {p.strip() for p in allowed_csv.split(",") if p.strip()}


# Text aliases for provider resolution (user input → provider name).
# Numbers match the onboarding menu order.
# Text aliases that always resolve regardless of menu position.
# Number aliases are built dynamically by _build_number_aliases().
_TEXT_ALIASES: Dict[str, str] = {
    "asaas": "asaas",
    "mercadopago": "mercadopago",
    "mercado pago": "mercadopago",
    "google": "google_calendar",
    "google calendar": "google_calendar",
    "google_calendar": "google_calendar",
    "calendar": "google_calendar",
    "agenda": "google_calendar",
    "contaazul": "contaazul",
    "conta azul": "contaazul",
    "conta_azul": "contaazul",
    "pagseguro": "pagseguro",
    "pag seguro": "pagseguro",
    "pagbank": "pagseguro",
    "pag bank": "pagseguro",
    "rdstation": "rdstation_crm",
    "rd station": "rdstation_crm",
    "rdstation_crm": "rdstation_crm",
    "rd station crm": "rdstation_crm",
    "crm": "rdstation_crm",
    "rdstation_marketing": "rdstation_marketing",
    "rd station marketing": "rdstation_marketing",
    "rd marketing": "rdstation_marketing",
    "marketing": "rdstation_marketing",
    "slack": "slack",
    "email": "email",
    "skip": "skip",
    "depois": "skip",
    "pular": "skip",
    "configurar depois": "skip",
}


def _build_provider_aliases() -> Dict[str, str]:
    """Build PROVIDER_ALIASES dynamically: text aliases + numbered shortcuts
    based on the USER_ALLOWED_PROVIDERS order."""
    from app.channels.onboarding_service import _allowed_providers

    aliases = dict(_TEXT_ALIASES)
    providers = _allowed_providers()
    for i, p in enumerate(providers, start=1):
        aliases[str(i)] = p["name"]
    # "depois" number = last provider + 1
    aliases[str(len(providers) + 1)] = "skip"
    return aliases


# Keep PROVIDER_ALIASES as a module-level reference for backward compatibility
PROVIDER_ALIASES = _TEXT_ALIASES  # fallback for imports; resolve_provider uses dynamic version

# Providers that are internal variants and should not be listed to users.
# When DEBUG=True (local/staging), sandbox variants are exposed so they can be
# connected and tested. In production (DEBUG=False) they remain hidden.
# See docs/architecture/integration_catalog_design.md §14.
_SANDBOX_PROVIDERS = {"asaas_sandbox", "mercadopago_sandbox"}
_HIDDEN_PROVIDERS = set() if settings.DEBUG else _SANDBOX_PROVIDERS


def resolve_provider(text: str) -> Optional[str]:
    """Resolve user text input to a canonical provider name."""
    return _build_provider_aliases().get(text.strip().lower())


def generate_connect_link(
    db: "Session",
    registry: "AgentRegistry",
    user_id: int,
    provider: str,
) -> Tuple[str, str]:
    """Generate a secure ConnectToken link and setup message.

    Args:
        db: Database session (caller owns commit/flush).
        registry: AgentRegistry to look up the agent.
        user_id: User to create the token for.
        provider: Canonical provider name (e.g., "asaas").

    Returns:
        (setup_message, token_id) — message with embedded link, and the token ID.
    """
    token = ConnectToken.create(user_id=user_id, provider=provider)
    db.add(token)
    db.flush()

    frontend_url = settings.FRONTEND_URL.rstrip("/")
    link = f"{frontend_url}/connect/{token.id}"

    agent = registry.get_agent(provider)
    if agent:
        message = agent.get_setup_message(link)
    else:
        message = (
            f"Para conectar, acesse o link abaixo e siga as instruções:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_"
        )

    logger.info(
        f"[IntegrationFlow] Connect link generated for user {user_id}, "
        f"provider={provider}, token={token.id}"
    )

    return message, str(token.id)


def list_available_providers(
    registry: "AgentRegistry",
    active_providers: List[str],
    allowed_providers: Optional[set] = None,
) -> List[Dict[str, str]]:
    """List providers that are available but not yet configured.

    Args:
        registry: AgentRegistry instance.
        active_providers: Providers already configured by the user.
        allowed_providers: If set, only these providers are eligible.
            Pass the return value of ``get_allowed_providers(user)``.

    Returns:
        List of dicts with 'name', 'display_name', and 'description' keys.
    """
    active_set = set(active_providers)
    available = []
    for name in registry.list_agents():
        if name in active_set or name in _HIDDEN_PROVIDERS:
            continue
        if allowed_providers is not None and name not in allowed_providers:
            continue
        agent = registry.get_agent(name)
        if agent:
            available.append({
                "name": agent.name,
                "display_name": agent.display_name,
                "description": agent.description,
            })
    return available
