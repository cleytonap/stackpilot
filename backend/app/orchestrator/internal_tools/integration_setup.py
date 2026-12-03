"""IntegrationSetupHandler — gera link OAuth ou lista providers disponíveis."""

import logging

from app.agents.registry import get_agent_registry
from app.channels.integration_flow_service import (
    generate_connect_link,
    get_allowed_providers,
    list_available_providers,
    resolve_provider,
)
from app.models.api_credential import APICredential
from app.orchestrator.internal_tools import InternalToolContext, InternalToolHandler
from app.orchestrator.tool_executor import ToolExecutionResult

logger = logging.getLogger(__name__)


class IntegrationSetupHandler:
    tool_name = "start_integration_setup"

    def execute(self, ctx: InternalToolContext) -> ToolExecutionResult:
        user = ctx.user
        db = ctx.db
        params = ctx.tool_args
        provider = params.get("provider", "").strip().lower() or None
        allowed = get_allowed_providers(user)

        active_providers = [
            (p.value if hasattr(p, "value") else p).lower()
            for (p,) in db.query(APICredential.provider).filter(
                APICredential.user_id == user.id,
                APICredential.is_active == True,
            ).all()
        ]

        registry = get_agent_registry()

        if provider:
            resolved = resolve_provider(provider)
            if resolved and resolved != "skip":
                provider = resolved

            if allowed is not None and provider not in allowed:
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=False,
                    error=(
                        f"A integração com '{provider}' não está disponível "
                        f"no seu plano atual. Integrações disponíveis: "
                        f"{', '.join(sorted(allowed))}."
                    ),
                )

            agent = registry.get_agent(provider)
            if not agent:
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=False,
                    error=f"Provider '{provider}' não encontrado no catálogo.",
                )

            if provider in active_providers:
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=True,
                    data={
                        "status": "already_active",
                        "provider": provider,
                        "message": (
                            f"A integração com {agent.display_name} já está "
                            f"ativa. Você pode usá-la normalmente."
                        ),
                    },
                    bypass_llm_synthesis=False,
                )

            try:
                message, token_id = generate_connect_link(
                    db=db,
                    registry=registry,
                    user_id=user.id,
                    provider=provider,
                )
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=True,
                    data={
                        "status": "link_generated",
                        "provider": provider,
                        "message": message,
                        "token_id": token_id,
                    },
                    bypass_llm_synthesis=True,
                    user_message=message,
                )
            except Exception as e:
                logger.error(
                    f"[IntegrationSetupHandler] Failed to generate connect link: {e}",
                    exc_info=True,
                )
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=False,
                    error=f"Erro ao gerar link de configuração: {str(e)}",
                )

        else:
            available = list_available_providers(registry, active_providers, allowed_providers=allowed)

            if not available:
                return ToolExecutionResult(
                    tool_name=self.tool_name,
                    success=True,
                    data={
                        "status": "all_configured",
                        "message": "Todas as integrações disponíveis já estão configuradas.",
                    },
                    bypass_llm_synthesis=False,
                )

            return ToolExecutionResult(
                tool_name=self.tool_name,
                success=True,
                data={
                    "status": "providers_listed",
                    "available_providers": available,
                    "message": (
                        "Integrações disponíveis para configurar:\n"
                        + "\n".join(
                            f"{i + 1}. **{p['display_name']}**: {p['description']}"
                            for i, p in enumerate(available)
                        )
                    ),
                },
                bypass_llm_synthesis=False,
            )
