"""
Prompt Builder - Assembles the complete system prompt for all channels.

Follows the OpenClaw pattern: orchestrators compose parameters,
this module assembles the prompt. Single entry point for REST API,
WhatsApp, and future channels (e.g., Telegram).

Usage:
    from app.prompts.builder import build_system_prompt

    prompt = build_system_prompt(
        registry=registry,
        active_providers=["asaas", "google_calendar"],
        timezone="America/Sao_Paulo",       # optional, defaults to America/Sao_Paulo
        ai_config=ai_config,                # optional, for WhatsApp/tenant overrides
        contact_name="João",                # optional
        channel_type="whatsapp",            # optional
        knowledge_context="...",            # optional
    )
"""

import functools
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional

from app.channels.integration_flow_service import _HIDDEN_PROVIDERS, get_allowed_providers
from app.prompts import get_prompt_registry

if TYPE_CHECKING:
    from app.agents.registry import AgentRegistry
    from app.models.ai_config import AIConfig

_SOUL_PATH = Path(__file__).parent / "SOUL.md"
_DEFAULT_TIMEZONE = "America/Sao_Paulo"


@functools.lru_cache(maxsize=1)
def _load_soul() -> str:
    """Load SOUL.md once and cache. Internal to builder."""
    try:
        return _SOUL_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _build_catalog(
    registry: "AgentRegistry", active_providers: List[str]
) -> str:
    """Build compact markdown catalog from active providers.

    Used by template v2 (single ``{agent_catalog}`` section).
    """
    if not active_providers:
        return "Nenhuma integração configurada."

    lines = []
    seen: set = set()
    for provider in active_providers:
        if provider in seen:
            continue
        seen.add(provider)
        agent = registry.get_agent(provider)
        if agent:
            lines.append(f"- **{agent.display_name}**: {agent.description}")

    return "\n".join(lines) if lines else "Nenhuma integração configurada."


def _build_catalogs(
    registry: "AgentRegistry",
    active_providers: List[str],
    allowed_providers: Optional[set] = None,
) -> tuple:
    """Build two-section catalog for template v3.

    Args:
        allowed_providers: If set, only these providers appear in the
            "available" section. Pass ``get_allowed_providers(user)``.

    Returns:
        (active_catalog, available_catalog) markdown strings.
    """
    active_set = set(active_providers)

    # Active
    active_lines = []
    for provider in active_providers:
        agent = registry.get_agent(provider)
        if agent:
            active_lines.append(f"- **{agent.display_name}**: {agent.description}")
    active_catalog = (
        "\n".join(active_lines) if active_lines
        else "Nenhuma integração configurada."
    )

    # Available (all agents minus active, minus hidden, minus restricted)
    available_lines = []
    for name in registry.list_agents():
        if name in active_set or name in _HIDDEN_PROVIDERS:
            continue
        if allowed_providers is not None and name not in allowed_providers:
            continue
        agent = registry.get_agent(name)
        if agent:
            available_lines.append(f"- **{agent.display_name}**: {agent.description}")
    available_catalog = (
        "\n".join(available_lines) if available_lines
        else "Todos os serviços já estão configurados."
    )

    return active_catalog, available_catalog


def _format_current_datetime(timezone: str) -> str:
    """
    Format current date/time for the system prompt.

    Returns a pt-BR friendly string with day of week, full date, time,
    and timezone — giving the LLM enough context to resolve relative
    references like "amanhã", "próxima segunda", "esta semana".
    """
    import zoneinfo

    _WEEKDAYS_PT = {
        0: "segunda-feira",
        1: "terça-feira",
        2: "quarta-feira",
        3: "quinta-feira",
        4: "sexta-feira",
        5: "sábado",
        6: "domingo",
    }

    resolved_tz = timezone
    try:
        tz = zoneinfo.ZoneInfo(timezone)
        # Validate by actually creating a datetime
        now = datetime.now(tz)
    except Exception:
        resolved_tz = _DEFAULT_TIMEZONE
        tz = zoneinfo.ZoneInfo(_DEFAULT_TIMEZONE)
        now = datetime.now(tz)

    weekday = _WEEKDAYS_PT[now.weekday()]
    date_str = now.strftime("%d/%m/%Y")
    time_str = now.strftime("%H:%M")

    return f"{weekday}, {date_str} {time_str} ({resolved_tz})"


def build_system_prompt(
    registry: "AgentRegistry",
    active_providers: List[str],
    *,
    timezone: Optional[str] = None,
    ai_config: Optional["AIConfig"] = None,
    contact_name: Optional[str] = None,
    channel_type: Optional[str] = None,
    knowledge_context: Optional[str] = None,
    allowed_providers: Optional[set] = None,
) -> str:
    """
    Build the complete system prompt. Single entry point for all channels.

    Orchestrators compose parameters; this function assembles the prompt.

    Args:
        registry: AgentRegistry instance with loaded agents.
        active_providers: List of provider names with active credentials.
        timezone: IANA timezone (e.g., "America/Sao_Paulo"). Resolved from
                  channel operating_hours or defaults to America/Sao_Paulo.
        ai_config: Tenant AIConfig for channel overrides (name, tone, etc.).
        contact_name: Name of the contact being served.
        channel_type: Channel type (e.g., "whatsapp", "api").
        knowledge_context: Knowledge base context to append.

    Returns:
        Complete system prompt string.
    """
    soul = _load_soul()
    current_datetime = _format_current_datetime(timezone or _DEFAULT_TIMEZONE)

    prompt_registry = get_prompt_registry()
    prompt_def = prompt_registry.get("agent_system")
    version = prompt_def.current_version

    if version >= "v3":
        active_catalog, available_catalog = _build_catalogs(
            registry, active_providers, allowed_providers=allowed_providers
        )
        base = prompt_registry.render(
            "agent_system",
            soul=soul,
            active_catalog=active_catalog,
            available_catalog=available_catalog,
            current_datetime=current_datetime,
        )
    else:
        # v1/v2 backward compatibility
        catalog = _build_catalog(registry, active_providers)
        base = prompt_registry.render(
            "agent_system",
            soul=soul,
            agent_catalog=catalog,
            current_datetime=current_datetime,
        )

    parts = [base]

    # Tenant overrides (assistant name, tone, business_info)
    if ai_config:
        overrides = ai_config.build_channel_overrides(
            contact_name=contact_name,
            channel_type=channel_type,
        )
        if overrides:
            parts.append(overrides)

    # Knowledge base context
    if knowledge_context:
        parts.append(knowledge_context)
        parts.append(
            "Use as informações acima para responder quando relevante."
        )

    return "\n\n".join(parts)
