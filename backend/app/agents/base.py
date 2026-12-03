"""
Base Agent - Classe abstrata para todos os agentes
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import json


@dataclass
class AgentResponse:
    """Resposta padronizada de um agente"""
    
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Para tracking e debugging
    agent_name: str = ""
    execution_time_ms: int = 0
    tokens_used: int = 0


class BaseAgent(ABC):
    """
    Classe base abstrata para todos os agentes de API.
    
    Cada agente representa uma integração específica com uma API externa
    e fornece uma interface padronizada para o Orchestrator e LLM.
    """
    
    # Metadata do agente (deve ser definido por subclasses)
    name: str = ""           # ID interno ("asaas", "slack")
    display_name: str = ""   # Nome para display ("Asaas", "Slack")
    description: str = ""    # Descrição para o LLM
    version: str = "1.0.0"
    
    # Configuração de autenticação
    requires_auth: bool = True
    auth_type: str = "api_key"  # "api_key", "oauth", "basic"

    # Metadados para catálogo de integrações (usados pelo frontend)
    category: str = ""      # "payment", "productivity", "communication", "crm"
    instructions: str = ""  # Como obter a credencial (connect page e modal)
    docs_url: str = ""      # URL da documentação oficial do provider
    
    @abstractmethod
    def get_capabilities(self) -> Dict[str, Any]:
        """
        Retorna estrutura descrevendo o que o agente pode fazer.
        
        Esta estrutura é usada pelo LLM para entender as capacidades
        do agente e decidir quando e como usá-lo.
        
        Formato:
        {
            "actions": {
                "action_name": {
                    "description": "O que faz",
                    "parameters": {"param": "descrição"},
                    "example": "Exemplo de query"
                }
            }
        }
        """
        pass
    
    @abstractmethod
    async def execute_action(
        self, 
        action: str, 
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        """
        Executa uma ação específica da API.
        
        Args:
            action: Nome da ação (ex: "list_customers", "send_message")
            params: Parâmetros da ação
            credentials: Credenciais do usuário para esta API
            
        Returns:
            AgentResponse com dados ou erro
        """
        pass
    
    @abstractmethod
    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """
        Valida se as credenciais fornecidas estão corretas.
        
        Geralmente faz uma chamada leve à API para testar.
        """
        pass
    
    def get_rate_limits(self) -> Dict[str, int]:
        """
        Retorna rate limits da API.

        Usado para implementar throttling e evitar erros 429.
        """
        return {
            "requests_per_minute": 60,
            "requests_per_hour": 1000
        }

    def is_token_expired(self, credentials: Dict[str, str]) -> bool:
        """
        Verifica se o token de autenticação expirou.

        Default: False (API keys simples não expiram).
        Agentes com OAuth devem sobrescrever este método.
        """
        return False

    async def refresh_credentials(
        self,
        credentials: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Atualiza credenciais expiradas (ex: refresh token OAuth).

        Default: None (não suporta refresh).
        Agentes com OAuth devem sobrescrever este método.

        Returns:
            Dict com novas credenciais ou None se refresh não for possível.
        """
        return None

    def get_action_category(self, action_name: str) -> "ActionCategory":
        """
        Return the security category for an action.

        Uses the explicit "category" field declared in get_capabilities().
        Raises ValueError if the action exists but has no category declared
        (fail fast at dev time, not silently in production).
        """
        from app.models.ai_config import ActionCategory

        _CATEGORY_MAP = {
            "read": ActionCategory.READ,
            "create": ActionCategory.CREATE,
            "modify": ActionCategory.MODIFY,
            "delete": ActionCategory.DELETE,
        }
        actions = self.get_capabilities().get("actions", {})
        if action_name in actions:
            declared = actions[action_name].get("category")
            if declared and declared in _CATEGORY_MAP:
                return _CATEGORY_MAP[declared]
            raise ValueError(
                f"[{self.name}] Action '{action_name}' is missing required 'category' field "
                f"in get_capabilities(). Must be one of: {list(_CATEGORY_MAP.keys())}"
            )

        # Unknown action — default to CREATE to require confirmation
        return ActionCategory.CREATE

    def to_tools(self) -> List[Dict[str, Any]]:
        """
        Returns capabilities as neutral JSON Schema tool format.

        Provider-agnostic: each LLMProvider converts to its own wire format
        via BaseLLMProvider.format_tools(). Never override this in subclasses —
        implement get_capabilities() instead.

        Side-effect signal: tools with category CREATE/MODIFY/DELETE get a
        [⚠️ SIDE-EFFECT: X] prefix in their description so the LLM knows to
        ask for confirmation before calling them (per SOUL.md rule).

        Returns:
            List of tool dicts with keys: name, description, parameters (JSON Schema).
        """
        _SIDE_EFFECT_CATEGORIES = {"create", "modify", "delete"}

        capabilities = self.get_capabilities()
        tools = []
        for action_name, action_info in capabilities.get("actions", {}).items():
            properties: Dict[str, Any] = {}
            for param_name, param_value in action_info.get("parameters", {}).items():
                if isinstance(param_value, str):
                    properties[param_name] = {"type": "string", "description": param_value}
                elif isinstance(param_value, dict):
                    properties[param_name] = param_value
                else:
                    properties[param_name] = {"type": "string", "description": str(param_value)}

            description = action_info.get("description", "")
            category_str = action_info.get("category", "read").lower()
            if category_str in _SIDE_EFFECT_CATEGORIES:
                description = f"[⚠️ SIDE-EFFECT: {category_str.upper()}] {description}"

            tools.append({
                "name": f"{self.name}_{action_name}",
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": action_info.get("required", []),
                },
            })
        return tools

    def get_llm_prompt_context(self) -> str:
        """
        Retorna contexto formatado para o system prompt do LLM.
        
        Descreve o que o agente faz e como o LLM deve usá-lo.
        """
        capabilities = self.get_capabilities()
        return f"""
## {self.display_name}

**Descrição**: {self.description}
**Agente**: `{self.name}`
**Autenticação**: {self.auth_type}

**Capacidades**:
{json.dumps(capabilities, indent=2, ensure_ascii=False)}
"""
    
    def get_setup_message(self, link: str) -> str:
        """Return setup instructions with a secure connect link.

        Subclasses override to provide provider-specific instructions
        (e.g., where to find the API key, OAuth flow description).

        Args:
            link: Secure ConnectToken URL (valid for 30 min, single-use).
        """
        return (
            f"Para conectar o *{self.display_name}*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_"
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(name='{self.name}', version='{self.version}')>"
