# Internal Agents — Arquitetura de Agentes Internos

**Autor:** StackPilot Contributors
**Data:** 2026-03-20
**Status:** Draft - ver PROACTIVE_ALERTS_DESIGN.md para implementação inicial (contém outras considerações importantes)

---

## 1. Conceito

**Internal Agents** são agentes que seguem a mesma interface dos API Agents (Asaas, MercadoPago, Google Calendar), mas encapsulam funcionalidades **internas** do StackPilot em vez de APIs externas. Exemplos: feedback, NPS, notificações internas, métricas de uso.

A ideia central: toda nova feature que interage com o usuário via LLM deve ser modelada como um agente — seja uma integração externa ou uma capacidade interna. Isso garante:

1. **Consistência** — o LLM interage com todas as features da mesma forma (via tools)
2. **Desacoplamento** — cada feature vive em seu próprio módulo, sem poluir handlers de canal
3. **Extensibilidade** — adicionar uma feature interna é tão simples quanto adicionar um agent externo
4. **Segurança** — `ActionGuard` aplica as mesmas políticas para ações internas e externas

---

## 2. Diferenças entre API Agents e Internal Agents

| Aspecto | API Agent | Internal Agent |
|---------|-----------|----------------|
| Herda de | `BaseAgent` | `InternalBaseAgent(BaseAgent)` |
| `requires_auth` | `True` | `False` |
| `auth_type` | `"api_key"` / `"oauth"` | `"none"` |
| `category` | `"payment"` / `"productivity"` / `"crm"` | `"internal"` |
| `validate_credentials()` | Testa API externa | Retorna `True` (noop) |
| `execute_action()` | Chama API externa via HTTP | Executa lógica interna (DB, serviços) |
| Credenciais no ToolExecutor | Busca `APICredential` e decripta | Bypass — passa contexto (user_id, contact_id) |
| Disponibilidade | Só se user tem credencial ativa | Controlada por plano + config do workspace |
| Triggers | Apenas tool call (LLM decide) | Tool call + schedule + inactivity + event |
| Diretório | `app/agents/` | `app/agents/internal/` |

---

## 3. Estrutura de Diretórios

```
app/agents/
├── __init__.py
├── base.py                    # BaseAgent + AgentResponse (existente)
├── registry.py                # AgentRegistry (existente, será editado)
│
├── asaas.py                   # API Agents (existentes)
├── asaas_sandbox.py
├── google_calendar.py
├── mercadopago.py
├── mercadopago_sandbox.py
├── pagseguro.py
├── rdstation_crm.py
├── rdstation_marketing.py
├── email.py
├── slack.py
│
└── internal/                  # NOVO — Internal Agents
    ├── __init__.py            # Exporta InternalBaseAgent
    ├── base.py                # InternalBaseAgent + AgentTrigger
    ├── scheduler.py           # AgentScheduler — executa triggers autônomos
    └── feedback.py            # FeedbackAgent (primeiro internal agent)
```

---

## 4. Classe Base: `InternalBaseAgent`

**Arquivo:** `app/agents/internal/base.py`

```python
"""
Base class for internal agents — features that don't require external credentials.
"""

from __future__ import annotations
from enum import Enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent, AgentResponse


class TriggerType(str, Enum):
    """When an agent's actions can fire."""
    TOOL_CALL = "tool_call"         # LLM calls the tool (default, reactive)
    INACTIVITY = "inactivity"       # User silent for N minutes
    SCHEDULE = "schedule"           # Periodic (cron-like)
    EVENT = "event"                 # System event (e.g., integration_connected)


@dataclass
class AgentTrigger:
    """Declares when an action should fire autonomously (without LLM tool call)."""
    type: TriggerType
    action: str                     # Which action to execute

    # INACTIVITY trigger
    inactivity_minutes: int = 0     # Fire after N minutes of silence

    # SCHEDULE trigger
    cron: str = ""                  # Cron expression (e.g., "0 9 * * MON")

    # EVENT trigger
    event_name: str = ""            # System event name (e.g., "integration_connected")

    # Common
    conditions: Dict[str, Any] = field(default_factory=dict)  # Extra eligibility conditions


class InternalBaseAgent(BaseAgent):
    """
    Base para agentes internos do StackPilot.

    Diferente dos API Agents, agentes internos:
    - Não requerem credenciais externas (requires_auth = False)
    - Podem ter triggers autônomos (schedule, inactivity, event)
    - Têm disponibilidade controlada por plano do workspace
    - Executam lógica interna (banco de dados, serviços, etc.)
    - Vivem em app/agents/internal/

    Subclasses devem implementar:
    - get_capabilities() — descrever ações disponíveis (tool calls do LLM)
    - execute_action() — executar a lógica interna

    Subclasses podem implementar:
    - get_triggers() — declarar triggers autônomos (inactivity, schedule, event)
    - get_plan_requirements() — definir plano mínimo para disponibilidade

    NÃO precisam implementar:
    - validate_credentials() — sempre retorna True
    """

    requires_auth: bool = False
    auth_type: str = "none"
    category: str = "internal"

    # --- Plan & Availability ---

    def get_plan_requirements(self) -> Dict[str, Any]:
        """
        Define requisitos de plano para este agent.

        Returns:
            {
                "min_plan": "free",          # Plano mínimo: free|pro|business|enterprise
                "feature_flag": None,        # Opcional: feature flag específica
                "allowed_channels": ["owner"],  # Canais onde o agent funciona
            }

        Override para restringir. Default: disponível em todos os planos, todos os canais.
        """
        return {
            "min_plan": "free",
            "feature_flag": None,
            "allowed_channels": None,  # None = todos
        }

    # --- Autonomous Triggers ---

    def get_triggers(self) -> List[AgentTrigger]:
        """
        Declara triggers autônomos (executam sem tool call do LLM).

        Override para adicionar execução por inatividade, schedule ou evento.
        Default: nenhum trigger (só executa via tool call).
        """
        return []

    # --- Auth Noops ---

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        return True

    def is_token_expired(self, credentials: Dict[str, str]) -> bool:
        return False

    async def refresh_credentials(
        self, credentials: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return None

    def get_rate_limits(self) -> Dict[str, int]:
        return {"requests_per_minute": 0, "requests_per_hour": 0}

    def get_setup_message(self, link: str) -> str:
        return ""
```

---

## 5. Disponibilidade por Plano

### O problema

Internal agents não dependem de credenciais externas, mas nem todos devem estar disponíveis para todos os planos. Exemplo: `feedback` pode ser FREE, mas `usage_insights` pode ser PRO+.

### Como funciona hoje para API Agents

O sistema já tem dois mecanismos de restrição:

1. **`USER_ALLOWED_PROVIDERS`** (env var) → CSV de providers permitidos para usuários não-admin. Controlado por `get_allowed_providers(user)` em `integration_flow_service.py`.

2. **`Subscription.plan_type`** → FREE/PRO/BUSINESS/ENTERPRISE com limites de queries e integrações por plano. Verificado pelo `QuotaService` e `SubscriptionService`.

### Como estender para Internal Agents

O `get_plan_requirements()` de cada agent declara o plano mínimo. O `AgentRegistry` filtra:

```python
# registry.py

PLAN_HIERARCHY = {"free": 0, "pro": 1, "business": 2, "enterprise": 3}

def get_internal_agents(
    self,
    plan_type: str = "free",
    channel_type: str | None = None,
) -> List[BaseAgent]:
    """
    Returns internal agents available for the given plan and channel.

    Args:
        plan_type: Workspace plan (free, pro, business, enterprise).
        channel_type: "owner" or "b2b". None = all channels.
    """
    result = []
    for agent in self._agents.values():
        if agent.requires_auth:
            continue

        reqs = agent.get_plan_requirements()

        # Check plan
        min_plan = reqs.get("min_plan", "free")
        if PLAN_HIERARCHY.get(plan_type, 0) < PLAN_HIERARCHY.get(min_plan, 0):
            continue

        # Check channel
        allowed_channels = reqs.get("allowed_channels")
        if allowed_channels and channel_type and channel_type not in allowed_channels:
            continue

        result.append(agent)

    return result
```

### Integração no QueryOrchestrator

```python
# query_orchestrator.py — _get_available_tools()

# 1. API agents (dependem de credencial + allowed_providers)
for provider in self._get_active_providers(user):
    agent = registry.get_agent(provider)
    tools.extend(agent.to_tools())

# 2. Internal agents (dependem de plano + canal)
subscription = get_subscription(workspace_id)
for agent in registry.get_internal_agents(
    plan_type=subscription.plan_type,
    channel_type=channel_type,
):
    tools.extend(agent.to_tools())
```

### Exemplos de configuração por agent

```python
# FeedbackAgent
def get_plan_requirements(self):
    return {
        "min_plan": "free",              # Disponível em todos os planos
        "allowed_channels": ["owner"],    # Só no canal owner (não no B2B)
    }

# UsageInsightsAgent (futuro)
def get_plan_requirements(self):
    return {
        "min_plan": "pro",               # Só PRO+
        "allowed_channels": None,         # Todos os canais
    }

# AdvancedReportsAgent (futuro)
def get_plan_requirements(self):
    return {
        "min_plan": "business",           # Só BUSINESS+
        "feature_flag": "advanced_reports", # Feature flag extra
        "allowed_channels": ["owner"],
    }
```

### Interação com AIConfig

O `AIConfig` já suporta `action_policies` por workspace. Para internal agents, funciona igual:

```python
# AIConfig.action_policies — desabilitar feedback para um workspace específico
{
    "feedback_record_feedback": "blocked",
    "feedback_request_feedback": "blocked",
}
```

Isso permite granularidade: o plano define **disponibilidade**, o AIConfig define **política por workspace**.

---

## 6. Triggers Autônomos

### O problema fundamental

O modelo de agents baseado em tool calls é **reativo** — o LLM só executa quando recebe uma mensagem. Mas várias features precisam ser **proativas**:

- Feedback após inatividade (30 min sem mensagem)
- Relatório diário de métricas (todo dia às 9h)
- Lembrete de setup incompleto (24h após onboarding)
- Notificação de oportunidade (quando uma integração detecta algo)

O LLM não pode decidir fazer nada disso sozinho — ele precisa de um **trigger externo**.

### Tipos de Trigger

| Tipo | Quando dispara | Exemplo |
|------|---------------|---------|
| `TOOL_CALL` | LLM chama a tool (padrão, reativo) | `feedback_record_feedback` |
| `INACTIVITY` | Usuário ficou N minutos sem mandar mensagem | Pedir feedback após 30 min |
| `SCHEDULE` | Expressão cron | Relatório diário às 9h |
| `EVENT` | Evento do sistema | Mensagem pós `integration_connected` |

### Como declarar triggers

Cada agent declara seus triggers via `get_triggers()`:

```python
class FeedbackAgent(InternalBaseAgent):

    def get_triggers(self) -> List[AgentTrigger]:
        return [
            AgentTrigger(
                type=TriggerType.INACTIVITY,
                action="request_feedback",
                inactivity_minutes=30,
                conditions={
                    "min_messages": 5,
                    "cooldown_days": 14,
                    "channel_type": "owner",
                },
            ),
        ]
```

```python
# Futuro: DailyDigestAgent
class DailyDigestAgent(InternalBaseAgent):

    def get_triggers(self) -> List[AgentTrigger]:
        return [
            AgentTrigger(
                type=TriggerType.SCHEDULE,
                action="send_daily_digest",
                cron="0 9 * * MON-FRI",  # Seg-Sex às 9h
            ),
        ]
```

```python
# Futuro: OnboardingGuideAgent
class OnboardingGuideAgent(InternalBaseAgent):

    def get_triggers(self) -> List[AgentTrigger]:
        return [
            AgentTrigger(
                type=TriggerType.EVENT,
                action="send_welcome_guide",
                event_name="integration_connected",
                conditions={"first_integration": True},
            ),
        ]
```

### AgentScheduler: o orquestrador de triggers

**Arquivo:** `app/agents/internal/scheduler.py`

O `AgentScheduler` é o componente que gerencia a execução de triggers autônomos. Ele substitui o pattern atual de `asyncio.create_task()` com `asyncio.sleep()`.

```python
"""
AgentScheduler — manages autonomous trigger execution for internal agents.

Replaces fire-and-forget asyncio.create_task patterns with a persistent,
observable scheduling system.
"""

class AgentScheduler:
    """
    Coordinates autonomous execution of internal agent triggers.

    Lifecycle:
    - start() at app startup (main.py lifespan)
    - stop() at app shutdown

    Trigger types:
    - INACTIVITY: registered per-contact, fires after silence window
    - SCHEDULE: cron-based, runs periodically for eligible contacts
    - EVENT: registered via notify_event(), fires immediately
    """

    def __init__(self, registry: AgentRegistry):
        self.registry = registry
        self._inactivity_timers: Dict[str, asyncio.Task] = {}  # contact_id → task
        self._schedule_tasks: List[asyncio.Task] = []
        self._event_handlers: Dict[str, List[Callable]] = {}

    async def start(self):
        """Initialize all triggers from registered agents."""
        for agent in self.registry.get_internal_agents():
            for trigger in agent.get_triggers():
                if trigger.type == TriggerType.SCHEDULE:
                    self._register_schedule(agent, trigger)
                elif trigger.type == TriggerType.EVENT:
                    self._register_event_handler(agent, trigger)
        # INACTIVITY triggers are registered dynamically (see on_message_received)

    async def stop(self):
        """Cancel all running tasks."""
        for task in self._inactivity_timers.values():
            task.cancel()
        for task in self._schedule_tasks:
            task.cancel()

    # --- INACTIVITY ---

    async def on_message_received(self, contact_id: int, channel_type: str):
        """
        Called after every message. Resets inactivity timers for this contact.

        This is the hook point: OwnerBotHandler calls this after processing
        each message. The scheduler manages timers internally.
        """
        key = str(contact_id)

        # Cancel existing timer for this contact
        if key in self._inactivity_timers:
            self._inactivity_timers[key].cancel()
            del self._inactivity_timers[key]

        # Register new timers for all applicable inactivity triggers
        for agent in self.registry.get_internal_agents():
            for trigger in agent.get_triggers():
                if trigger.type != TriggerType.INACTIVITY:
                    continue
                # Check channel compatibility
                allowed = trigger.conditions.get("channel_type")
                if allowed and channel_type != allowed:
                    continue

                task = asyncio.create_task(
                    self._run_after_inactivity(agent, trigger, contact_id)
                )
                self._inactivity_timers[key] = task

    async def _run_after_inactivity(
        self, agent: InternalBaseAgent, trigger: AgentTrigger, contact_id: int
    ):
        """Wait for inactivity window, check eligibility, execute action."""
        try:
            await asyncio.sleep(trigger.inactivity_minutes * 60)

            # Check agent-specific conditions (eligibility)
            context = {"contact_id": str(contact_id)}
            result = await agent.execute_action(
                trigger.action, trigger.conditions, credentials=context
            )

            if result.success and result.data.get("eligible"):
                await self._deliver_message(contact_id, result)

        except asyncio.CancelledError:
            pass  # User sent a message — timer cancelled, expected behavior
        except Exception:
            logger.error(f"Inactivity trigger failed for contact {contact_id}", exc_info=True)

    # --- SCHEDULE ---

    def _register_schedule(self, agent: InternalBaseAgent, trigger: AgentTrigger):
        """Register a cron-based periodic task."""
        task = asyncio.create_task(
            self._run_cron_loop(agent, trigger)
        )
        self._schedule_tasks.append(task)

    async def _run_cron_loop(self, agent: InternalBaseAgent, trigger: AgentTrigger):
        """Run action on cron schedule for all eligible contacts."""
        while True:
            next_run = self._next_cron_time(trigger.cron)
            await asyncio.sleep(next_run)

            # Get eligible contacts and execute for each
            contacts = await self._get_eligible_contacts(agent, trigger)
            for contact in contacts:
                context = {"contact_id": str(contact.id), "user_id": str(contact.user_id)}
                result = await agent.execute_action(
                    trigger.action, trigger.conditions, credentials=context
                )
                if result.success:
                    await self._deliver_message(contact.id, result)

    # --- EVENT ---

    def _register_event_handler(self, agent: InternalBaseAgent, trigger: AgentTrigger):
        """Register a handler for a system event."""
        handlers = self._event_handlers.setdefault(trigger.event_name, [])
        handlers.append((agent, trigger))

    async def notify_event(self, event_name: str, contact_id: int, **kwargs):
        """
        Called by system components when events happen.

        Example:
            await scheduler.notify_event("integration_connected", contact_id=123, provider="asaas")
        """
        handlers = self._event_handlers.get(event_name, [])
        for agent, trigger in handlers:
            context = {"contact_id": str(contact_id), **{k: str(v) for k, v in kwargs.items()}}
            result = await agent.execute_action(
                trigger.action, trigger.conditions, credentials=context
            )
            if result.success:
                await self._deliver_message(contact_id, result)

    # --- Delivery ---

    async def _deliver_message(self, contact_id: int, result: AgentResponse):
        """Send the agent's response to the user via their channel."""
        # Resolve contact → channel → adapter → send
        # Similar to current _send_delayed_feedback but generic
        ...
```

### Hook no OwnerBotHandler

O handler fica limpo — só chama o scheduler:

```python
# owner_handler.py — ao final de process_message()

# Antes (150 linhas de feedback):
# if self._is_feedback_eligible(contact): asyncio.create_task(_send_delayed_feedback(...))

# Depois (1 linha):
await self.scheduler.on_message_received(contact.id, channel_type="owner")
```

### Lifecycle no main.py

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_analytics()
    scheduler = AgentScheduler(get_agent_registry())
    await scheduler.start()
    app.state.agent_scheduler = scheduler
    yield
    await scheduler.stop()
    close_analytics()
```

### Limitações da Fase 1 (e evolução futura)

Na fase 1, o AgentScheduler usa `asyncio.create_task` + `asyncio.sleep` — mesmo pattern de hoje, mas **centralizado e observável**. Limitações:

| Limitação | Impacto | Evolução futura |
|-----------|---------|----------------|
| Tasks se perdem no restart | Feedback agendado não é entregue | Persistir timers no Redis (fase 2) |
| Sem retry se falhar | Mensagem perdida | Dead-letter queue com retry (fase 2) |
| Não escala para multi-instance | Duplicação de triggers | Leader election via Redis lock (fase 3) |
| Cron impreciso com asyncio.sleep | Drift de segundos | APScheduler ou Celery Beat (fase 3) |

**Decisão pragmática:** Na fase 1, o tradeoff é aceitável — o comportamento é idêntico ao que existe hoje (asyncio.create_task), só que organizado. A evolução para Redis/Celery vem quando o sistema precisar de multi-instance.

### Persistência de timers no Redis (Fase 2)

Para sobreviver a restarts:

```python
# Ao registrar um inactivity timer:
await redis.set(
    f"agent_timer:{contact_id}:{agent.name}",
    json.dumps({"action": trigger.action, "fire_at": fire_at_iso}),
    ex=trigger.inactivity_minutes * 60 + 60,  # TTL = inactivity + margem
)

# No startup, recuperar timers pendentes:
async def _recover_pending_timers(self):
    keys = await redis.keys("agent_timer:*")
    for key in keys:
        data = json.loads(await redis.get(key))
        remaining = (parse_iso(data["fire_at"]) - now()).total_seconds()
        if remaining > 0:
            asyncio.create_task(self._run_after_delay(remaining, ...))
        else:
            # Já deveria ter disparado — executar agora
            asyncio.create_task(self._run_immediately(...))
```

---

## 7. Modelo Híbrido: FeedbackAgent com Triggers

O FeedbackAgent é o primeiro agent a usar o modelo híbrido — **tool calls + inactivity trigger**:

### Tool calls (reativos, LLM decide)

| Tool | Quando o LLM usa |
|------|------------------|
| `feedback_request_feedback` | LLM percebe momento propício (tarefa concluída, satisfação/frustração) |
| `feedback_record_feedback` | Usuário responde com nota/comentário |
| `feedback_get_feedback_stats` | Owner pergunta sobre métricas de satisfação |

### Inactivity trigger (proativo, scheduler decide)

| Trigger | Quando dispara |
|---------|---------------|
| `INACTIVITY → request_feedback` | 30 min sem mensagem, se elegível |

### Fluxo completo

```
Cenário 1: LLM decide (reativo, orgânico)
──────────────────────────────────────────
Usuário: "Consegui criar a cobrança, obrigado!"
    ↓
LLM percebe satisfação + tarefa concluída
    ↓
LLM chama: feedback_request_feedback
    ↓
FeedbackAgent verifica elegibilidade → elegível
    ↓
LLM: "Fico feliz! A propósito, de 1 a 5, como está sua experiência?"
    ↓
Usuário: "5, muito prático!"
    ↓
LLM chama: feedback_record_feedback(rating=5, comment="muito prático!")
    ↓
FeedbackAgent salva + Slack + analytics
    ↓
LLM: "Obrigado pelo feedback! 🙏"


Cenário 2: Scheduler dispara (proativo, inatividade)
─────────────────────────────────────────────────────
Usuário interage normalmente
    ↓
OwnerBotHandler: scheduler.on_message_received(contact_id)
    ↓
AgentScheduler: inicia timer de 30 min
    ↓
... 30 min sem mensagem ...
    ↓
AgentScheduler: timer dispara
    ↓
FeedbackAgent.execute_action("request_feedback", conditions)
    ↓
Verifica eligibility (min_messages, cooldown) → elegível
    ↓
AgentScheduler._deliver_message()
    ↓
WhatsApp: "💬 Ei! De 1 a 5, como está sua experiência?"
    ↓
Usuário responde: "4 muito bom"
    ↓
Próxima mensagem entra no OwnerBotHandler → QueryOrchestrator → LLM
    ↓
LLM vê contexto (última msg foi pedido de feedback) + resposta do usuário
    ↓
LLM chama: feedback_record_feedback(rating=4, comment="muito bom")
    ↓
FeedbackAgent salva + Slack + analytics


Cenário 3: Timer cancelado (usuário ativo)
──────────────────────────────────────────
Timer de 30 min rodando
    ↓
Usuário manda mensagem aos 15 min
    ↓
scheduler.on_message_received() → cancela timer antigo
    ↓
Novo timer de 30 min inicia
```

### Por que manter o inactivity trigger?

O LLM **só** atua quando recebe mensagem. Se o usuário usa o StackPilot e depois para, o LLM nunca mais roda para aquele contato. O trigger de inatividade garante que, mesmo sem nova mensagem, o feedback é solicitado — exatamente o comportamento atual que funciona bem.

A diferença é que agora isso vive no agent (declarativo) em vez de hardcoded no handler (imperativo).

---

## 8. Contexto de Execução

### Para tool calls (via ToolExecutor)

```python
# tool_executor.py
if not agent.requires_auth:
    context = {
        "user_id": str(user.id),
        "contact_id": str(contact.id) if contact else "",
        "workspace_id": str(workspace_id) if workspace_id else "",
    }
    result = await agent.execute_action(action, params, credentials=context)
```

### Para triggers autônomos (via AgentScheduler)

```python
# scheduler.py — _run_after_inactivity()
context = {
    "contact_id": str(contact_id),
    # user_id e workspace_id resolvidos dentro do agent via DB lookup
}
result = await agent.execute_action(trigger.action, trigger.conditions, credentials=context)
```

O agent recebe IDs e cria suas próprias sessions internamente. A assinatura de `execute_action()` é idêntica entre reactive e proactive.

---

## 9. Como o ToolExecutor Diferencia

```python
# tool_executor.py — execute_single()

agent = registry.get_agent(agent_name)

if agent.requires_auth:
    # Fluxo existente: buscar APICredential, decriptar, validar
    credential = db.query(APICredential).filter(
        APICredential.user_id == user.id,
        APICredential.provider == agent_name,
        APICredential.is_active == True
    ).first()
    if not credential:
        return ToolExecutionResult(success=False, error="Credencial não encontrada")
    credentials = {"api_key": decrypt(credential.encrypted_token)}
else:
    # Internal agent: passar contexto
    credentials = {
        "user_id": str(user.id),
        "contact_id": str(getattr(contact, "id", "")),
        "workspace_id": str(getattr(workspace, "id", "")),
    }

result = await agent.execute_action(action, params, credentials)
```

---

## 10. Como o QueryOrchestrator Inclui Tools Internos

```python
# query_orchestrator.py — _get_available_tools()

tools = []

# 1. API agents (dependem de credencial + allowed_providers)
for provider in self._get_active_providers(user):
    agent = registry.get_agent(provider)
    tools.extend(agent.to_tools())

# 2. Internal agents (dependem de plano + canal)
subscription = get_subscription(workspace_id)
for agent in registry.get_internal_agents(
    plan_type=subscription.plan_type,
    channel_type=channel_type,
):
    tools.extend(agent.to_tools())

# 3. Utility tools (start_integration_setup, etc.)
tools.append(self._build_integration_tool())

return tools
```

---

## 11. Prompt Assembly

O `build_system_prompt()` separa agents internos em seção própria:

```
## Ferramentas de integração (conectadas)
- Asaas: Gestão de cobranças e clientes
- Google Calendar: Gestão de agenda e eventos

## Ferramentas internas
- Feedback: Coleta feedback do usuário sobre a experiência com o StackPilot.
  Use quando: o usuário completou uma tarefa, expressa satisfação/frustração,
  ou após interações significativas.
  NÃO use: em toda interação, quando o usuário está com pressa, ou quando
  já deu feedback recentemente (o sistema valida automaticamente).
```

O LLM vê ferramentas internas com as mesmas regras de `to_tools()` — incluindo o prefixo `[⚠️ SIDE-EFFECT]` para ações CREATE/MODIFY/DELETE.

---

## 12. ActionGuard para Internal Agents

O `ActionGuard` funciona identicamente. Cada ação tem `category`, e `AIConfig.action_policies` se aplica:

```python
{
    "feedback_record_feedback": "auto",     # Registrar sem confirmar
    "feedback_request_feedback": "auto",    # Pedir sem confirmar
    "default_create": "confirm",            # Regra geral
}
```

---

## 13. Template: Criando um Novo Internal Agent

### Passo 1 — Criar a classe

**Arquivo:** `app/agents/internal/meu_agent.py`

```python
"""
MeuAgent — [descrição breve do que faz]
"""

from typing import Any, Dict, List
from app.agents.internal.base import InternalBaseAgent, AgentTrigger, TriggerType
from app.agents.base import AgentResponse


class MeuAgent(InternalBaseAgent):
    name = "meu_agent"
    display_name = "Meu Agent"
    description = "Descrição clara para o LLM entender quando usar este agent"
    version = "1.0.0"

    # --- Plan Requirements ---

    def get_plan_requirements(self) -> Dict[str, Any]:
        return {
            "min_plan": "free",              # Plano mínimo
            "allowed_channels": ["owner"],    # Canais suportados
        }

    # --- Triggers (opcional) ---

    def get_triggers(self) -> List[AgentTrigger]:
        return [
            # Exemplo: disparar após 1h de inatividade
            AgentTrigger(
                type=TriggerType.INACTIVITY,
                action="minha_acao_proativa",
                inactivity_minutes=60,
                conditions={"min_messages": 3},
            ),
        ]

    # --- Capabilities (tool calls) ---

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                "minha_acao_leitura": {
                    "category": "read",
                    "description": "O que esta ação faz (leitura)",
                    "parameters": {
                        "param1": "Descrição do parâmetro",
                    },
                    "required": [],
                    "returns": "O que retorna",
                    "examples": ["Exemplo de query do usuário"],
                },
                "minha_acao_escrita": {
                    "category": "create",
                    "description": "O que esta ação faz (escrita)",
                    "parameters": {
                        "param_obrigatorio": "Descrição",
                    },
                    "required": ["param_obrigatorio"],
                    "returns": "O que retorna",
                },
                "minha_acao_proativa": {
                    "category": "read",
                    "description": "Ação executada proativamente após inatividade",
                    "parameters": {},
                    "required": [],
                    "returns": "Mensagem ou indicação de não elegível",
                },
            }
        }

    # --- Execution ---

    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str],
    ) -> AgentResponse:
        user_id = credentials.get("user_id")
        contact_id = credentials.get("contact_id")

        if action == "minha_acao_leitura":
            return await self._handle_leitura(params, user_id)
        elif action == "minha_acao_escrita":
            return await self._handle_escrita(params, user_id)
        elif action == "minha_acao_proativa":
            return await self._handle_proativa(contact_id)

        return AgentResponse(
            success=False,
            error=f"Ação desconhecida: {action}",
            agent_name=self.name,
        )

    async def _handle_proativa(self, contact_id: str) -> AgentResponse:
        # Checar elegibilidade
        eligible = await self._check_eligibility(contact_id)
        if not eligible:
            return AgentResponse(
                success=True,
                data={"eligible": False},
                agent_name=self.name,
            )
        return AgentResponse(
            success=True,
            data={"eligible": True, "message": "Mensagem proativa..."},
            agent_name=self.name,
        )
```

### Passo 2 — Registrar no Registry

```python
from .internal.meu_agent import MeuAgent

# Em _load_agents():
self._agents["meu_agent"] = MeuAgent()
```

### Passo 3 — Pronto

- Tools auto-gerados via `to_tools()`
- Filtrado por plano automaticamente
- Triggers autônomos registrados pelo AgentScheduler no startup
- ActionGuard aplica políticas normalmente

---

## 14. Checklist de Implementação para Novo Internal Agent

- [ ] Criar arquivo em `app/agents/internal/`
- [ ] Herdar de `InternalBaseAgent`
- [ ] Implementar `get_plan_requirements()` (se diferente de FREE + todos os canais)
- [ ] Implementar `get_triggers()` (se tiver execução autônoma)
- [ ] Implementar `get_capabilities()` com `category` em cada ação
- [ ] Implementar `execute_action()` com routing por action name
- [ ] Registrar no `AgentRegistry._load_agents()`
- [ ] Adicionar instruções de uso no prompt (se o agent precisar de guidance para o LLM)
- [ ] Configurar policies padrão no `AIConfig` (se ações CREATE/MODIFY/DELETE)
- [ ] Escrever testes unitários
- [ ] Atualizar documentação

---

## 15. Considerações de Design

### Por que não usar `BaseAgent` direto?

Podemos definir `requires_auth = False` em qualquer `BaseAgent`. Mas `InternalBaseAgent`:
- Elimina boilerplate (5 métodos auth já implementados como noop)
- Adiciona `get_triggers()` e `get_plan_requirements()`
- Torna explícito no código que é um agent interno
- Permite buscar agents internos via `isinstance(agent, InternalBaseAgent)`
- Separa fisicamente no diretório (`internal/`) para organização

### DB Session dentro do agent

Internal agents que precisam de acesso ao banco criam suas próprias sessions:

```python
from app.core.database import SessionLocal

async def _handle_action(self, params, user_id):
    async with SessionLocal() as db:
        result = await db.execute(...)
        return AgentResponse(success=True, data=result)
```

**Alternativa futura:** passar `db` via contexto se o padrão se tornar recorrente.

### Eventos de Analytics

Internal agents devem disparar eventos de analytics como qualquer outro componente:

```python
from app.services.analytics import get_analytics

async def _handle_action(self, params, user_id):
    get_analytics().track("meu_evento", user_id=user_id, properties={...})
    return AgentResponse(...)
```

### Tool calls vs Triggers: quando usar cada um

| Situação | Mecanismo |
|----------|-----------|
| Ação depende de input do usuário | Tool call (LLM parseia e chama) |
| Ação depende de contexto da conversa | Tool call (LLM decide) |
| Ação após inatividade | Trigger INACTIVITY |
| Ação periódica (diária, semanal) | Trigger SCHEDULE |
| Ação em resposta a evento do sistema | Trigger EVENT |
| Ação que pode ser tanto reativa quanto proativa | Tool call + Trigger (híbrido, como feedback) |

---

## 16. Hierarquia Atualizada

```
BaseAgent (Abstract)
├── AsaasAgent
├── AsaasSandboxAgent
├── GoogleCalendarAgent              (OAuth)
├── MercadoPagoAgent                 (OAuth)
├── MercadoPagoSandboxAgent
├── PagSeguroAgent
├── RDStationCRMAgent
├── RDStationMarketingAgent
├── EmailAgent
├── SlackAgent                       (OAuth)
│
└── InternalBaseAgent                (sem auth + triggers + plan filtering)
    └── FeedbackAgent                (tool_call + inactivity trigger)
```

---

## 17. Futuro: Outros Internal Agents

| Agent | Plano | Triggers | Descrição |
|-------|-------|----------|-----------|
| `feedback` | FREE | tool_call + inactivity(30min) | Coleta feedback dos usuários |
| `nps` | PRO | schedule(mensal) | Net Promoter Score periódico |
| `onboarding_guide` | FREE | event(onboarding_completed) | Guia pós-onboarding |
| `usage_insights` | PRO | tool_call + schedule(diário) | Métricas de uso pelo chat |
| `billing` | FREE | tool_call | Consulta de plano, faturas, upgrade |
| `help` | FREE | tool_call | FAQ e suporte técnico via LLM |
| `daily_digest` | BUSINESS | schedule(diário 9h) | Resumo diário de atividades |
| `churn_alert` | BUSINESS | inactivity(7 dias) | Alerta de inatividade prolongada |
