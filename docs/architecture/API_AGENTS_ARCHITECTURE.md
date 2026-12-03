# API Agents — Arquitetura de Agentes Especializados

**Última atualização:** Fev 2026

---

## Conceito

**API Agents** são componentes modulares e especializados que encapsulam toda a lógica de integração com uma API específica. Cada agente:

1. **Conhece a API**: Schemas, endpoints, autenticação, rate limits
2. **Se apresenta ao LLM**: Via `get_capabilities()` → `to_tools()` → JSON Schema neutro
3. **Executa ações**: Faz as chamadas reais à API com as credenciais do workspace
4. **Declara segurança**: Cada ação tem uma `ActionCategory` (READ/CREATE/MODIFY/DELETE)
5. **É auto-contido**: Pode ser mantido e testado independentemente

---

## Agentes Disponíveis

### Registro Atual (`app/agents/registry.py`)

| Nome | Classe | API | Auth | Descrição |
|------|--------|-----|------|-----------|
| `asaas` | `AsaasAgent` | Asaas (produção) | api_key | Cobranças, clientes, pagamentos |
| `asaas_sandbox` | `AsaasSandboxAgent` | Asaas (sandbox) | api_key | Mesmo que acima, ambiente de teste |
| `google_calendar` | `GoogleCalendarAgent` | Google Calendar | oauth | Calendários, eventos |
| `mercadopago` | `MercadoPagoAgent` | MercadoPago | oauth | Pagamentos, Pix |
| `pagseguro` | `PagSeguroAgent` | PagSeguro | api_key | Pagamentos |
| `rdstation_crm` | `RDStationCRMAgent` | RD Station CRM | api_key | Leads, oportunidades |
| `rdstation_marketing` | `RDStationMarketingAgent` | RD Station Marketing | api_key | Contatos, email marketing |
| `email` | `EmailAgent` | SMTP/SendGrid | api_key | Envio de emails |
| `slack` | `SlackAgent` | Slack | oauth | Mensagens, canais |

### Hierarquia de Classes

```
BaseAgent (Abstract)
├── AsaasAgent
├── AsaasSandboxAgent
├── GoogleCalendarAgent   (OAuth — sobrescreve is_token_expired/refresh_credentials)
├── MercadoPagoAgent      (OAuth)
├── PagSeguroAgent
├── RDStationCRMAgent
├── RDStationMarketingAgent
├── EmailAgent
└── SlackAgent            (OAuth)
```

---

## Interface Padronizada

### `BaseAgent` (`app/agents/base.py`)

```python
class BaseAgent(ABC):
    # Metadata (definido pela subclasse)
    name: str           # ID interno: "asaas", "google_calendar"
    display_name: str   # Nome legível: "Asaas", "Google Calendar"
    description: str    # Descrição para o LLM
    version: str        # "1.0.0"

    requires_auth: bool = True
    auth_type: str      # "api_key" | "oauth" | "basic"

    # Métodos abstratos (devem ser implementados)
    @abstractmethod
    def get_capabilities(self) -> Dict[str, Any]: ...

    @abstractmethod
    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse: ...

    @abstractmethod
    def validate_credentials(self, credentials: Dict[str, str]) -> bool: ...

    # Métodos concretos (opcionalmente sobrescritos)
    def get_rate_limits(self) -> Dict[str, int]: ...
    def is_token_expired(self, credentials: Dict[str, str]) -> bool: ...  # OAuth agents override
    async def refresh_credentials(self, credentials) -> Optional[Dict]: ... # OAuth agents override

    # Métodos finais (NÃO sobrescrever)
    def to_tools(self) -> List[Dict[str, Any]]: ...         # JSON Schema neutro para LLM
    def get_action_category(self, action_name: str) -> ActionCategory: ...
    def get_llm_prompt_context(self) -> str: ...
```

### `AgentResponse` (`app/agents/base.py`)

```python
@dataclass
class AgentResponse:
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    agent_name: str = ""
    execution_time_ms: int = 0
    tokens_used: int = 0
```

---

## Como `get_capabilities()` Funciona

Este método é o coração de cada agente. Define ações, parâmetros e categoria de segurança:

```python
def get_capabilities(self) -> Dict[str, Any]:
    return {
        "actions": {
            "list_payments": {
                "description": "Lista pagamentos/cobranças",
                "category": "read",       # READ | CREATE | MODIFY | DELETE
                "parameters": {
                    "status": "PENDING | CONFIRMED | RECEIVED",
                    "dateCreated[ge]": "Data início (YYYY-MM-DD)",
                    "dateCreated[le]": "Data fim (YYYY-MM-DD)",
                    "limit": {"type": "integer", "description": "Limite de resultados"}
                },
                "required": [],
                "example": "Mostre pagamentos confirmados hoje"
            },
            "create_payment": {
                "description": "Cria uma nova cobrança",
                "category": "create",
                "parameters": {
                    "customer": "ID do cliente",
                    "value": {"type": "number", "description": "Valor em reais"},
                    "dueDate": "Data de vencimento (YYYY-MM-DD)"
                },
                "required": ["customer", "value", "dueDate"],
                "example": "Crie uma cobrança de R$100 para o cliente X"
            }
        }
    }
```

**Resolução de categoria de segurança (prioridade):**
1. Campo `"category"` explícito na action — autoritativo
2. Inferência por verbo via `get_action_category()` (fallback automático)

---

## Pipeline LLM: de `get_capabilities()` até a chamada real

```
get_capabilities()
       │
       ▼
   to_tools()                 ← converte para JSON Schema neutro
       │
       ▼
BaseLLMProvider.format_tools() ← converte para wire format do provider
       │                          (Claude: tool_use / OpenAI: function_calling)
       ▼
  LLM decide qual tool usar
       │
       ▼
  ToolExecutor.execute()
       │
       ├─► ActionGuard.check_action()  ← verifica política do workspace
       │
       └─► agent.execute_action()      ← chamada real à API externa
```

---

## `AgentRegistry` (`app/agents/registry.py`)

Singleton que gerencia todos os agentes.

```python
registry = get_agent_registry()  # singleton

registry.get_agent("asaas")                          # → AsaasAgent
registry.list_agents()                               # → ["asaas", "google_calendar", ...]
registry.get_llm_context(available_agents=["asaas"]) # → string para system prompt
registry.get_all_capabilities()                      # → {name: capabilities, ...}
registry.get_agents_summary()                        # → lista resumida para UI
registry.validate_agent_credentials("asaas", creds) # → bool
```

**`get_llm_context(available_agents=None)`** — parâmetro importante:
- `None`: inclui todos os agentes (chat web, admin)
- `["asaas", "google_calendar"]`: filtra apenas os agentes do workspace (WhatsApp, etc.)

O `app/prompts/builder.py` usa isso para montar o system prompt com apenas os agentes que o usuário tem configurados no workspace.

---

## Integração com Orchestrator

O `QueryOrchestrator` não chama agentes diretamente. O fluxo real é:

```
QueryOrchestrator
    └─► AgenticLoop.run(messages, tools, user)
            └─► ToolExecutor.execute(user, tool_calls)
                    ├─► ActionGuard.check_action()
                    └─► agent.execute_action(action, params, credentials)
```

O `ToolExecutor` é responsável por:
- Resolver credenciais do workspace para cada agente
- Verificar o ActionGuard antes de executar
- Enriquecer parâmetros via `SessionContext` (ex: reaproveitamento de `customer_id` entre rounds do loop)

Para o fluxo completo: [backend_flow.md](backend_flow.md)

---

## Criando um Novo Agente

### 1. Criar a classe (`app/agents/meuagente.py`)

```python
from .base import BaseAgent, AgentResponse
from typing import Dict, Any
import httpx

class MeuAgenteAgent(BaseAgent):
    name = "meuagente"
    display_name = "Meu Agente"
    description = "Descrição clara do que esta API faz"
    version = "1.0.0"
    auth_type = "api_key"

    BASE_URL = "https://api.meuagente.com/v1"

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                "list_items": {
                    "description": "Lista itens",
                    "category": "read",
                    "parameters": {
                        "limit": {"type": "integer", "description": "Limite de resultados"}
                    },
                    "required": [],
                    "example": "Mostre meus itens"
                }
            }
        }

    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        api_key = credentials.get("api_key")
        if not api_key:
            return AgentResponse(success=False, error="API key não encontrada", agent_name=self.name)

        async with httpx.AsyncClient() as client:
            if action == "list_items":
                response = await client.get(
                    f"{self.BASE_URL}/items",
                    headers={"Authorization": f"Bearer {api_key}"},
                    params=params
                )
                response.raise_for_status()
                return AgentResponse(success=True, data=response.json(), agent_name=self.name)

        return AgentResponse(success=False, error=f"Ação desconhecida: {action}", agent_name=self.name)

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        api_key = credentials.get("api_key")
        if not api_key:
            return False
        try:
            response = httpx.get(
                f"{self.BASE_URL}/me",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False
```

### 2. Registrar no Registry (`app/agents/registry.py`)

```python
from .meuagente import MeuAgenteAgent

# Em _load_agents():
self._agents["meuagente"] = MeuAgenteAgent()
```

**Pronto.** O agente estará disponível automaticamente para todos os workspaces que tiverem credenciais configuradas para `"meuagente"`.

---

## Testando Agentes

```python
# Teste unitário de um agente
async def test_meuagente_list_items():
    agent = MeuAgenteAgent()
    credentials = {"api_key": "test_key_sandbox"}

    result = await agent.execute_action(
        action="list_items",
        params={"limit": 5},
        credentials=credentials
    )

    assert result.success
    assert result.data is not None
    assert result.agent_name == "meuagente"
```

Para testes E2E via eval suite: [eval_flow.md](eval_flow.md)
