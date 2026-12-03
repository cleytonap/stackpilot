# Plano de Refatoração: Feedback → Internal Agent

**Autor:** StackPilot Contributors
**Data:** 2026-03-20
**Status:** Aprovado, pendente implementação
**Pré-requisito:** [INTERNAL_AGENTS_ARCHITECTURE.md](INTERNAL_AGENTS_ARCHITECTURE.md)

---

## 1. Objetivo

Migrar toda a lógica de feedback do `OwnerBotHandler` para um `FeedbackAgent` que segue a arquitetura de Internal Agents. Resultado: o handler de canal fica limpo, o feedback vira uma feature modular, e o LLM decide organicamente quando pedir feedback.

---

## 2. Diagnóstico da Implementação Atual

### Problemas identificados

| # | Problema | Impacto |
|---|----------|---------|
| 1 | **~150 linhas de feedback no OwnerBotHandler** | Handler de canal mistura routing com lógica de domínio. Difícil de manter e testar. |
| 2 | **Slack acoplado no FeedbackService** | `_notify_slack()` está no mesmo service que persiste dados. Impossível reusar o notificador Slack para outras features. |
| 3 | **Background task fire-and-forget** | `asyncio.create_task(_send_delayed_feedback())` se perde se o processo reiniciar. Não há garantia de entrega. |
| 4 | **Constantes hardcoded** | `FEEDBACK_MIN_MESSAGES=5`, `FEEDBACK_DELAY_MINUTES=30`, `FEEDBACK_COOLDOWN_DAYS=14` vivem no handler sem possibilidade de configuração por workspace. |
| 5 | **Estado em JSON genérico** | `contact.collected_data["feedback_pending"]` — sem tipagem, sem validação, misturado com dados de onboarding. |
| 6 | **Feedback não é um tool do LLM** | O LLM não tem controle sobre quando/como pedir feedback. Timer de 30 min é rígido e artificial. |

### Arquivos envolvidos (estado atual)

| Arquivo | Responsabilidade atual |
|---------|----------------------|
| `app/channels/owner/owner_handler.py` | Eligibility check, delayed send, parse rating, handle response, state management (~150 linhas) |
| `app/services/feedback_service.py` | Persistência + Slack notification (~75 linhas) |
| `app/models/user_feedback.py` | Modelo ORM (~20 linhas) |
| `app/api/v1/endpoints/admin.py` | GET /admin/feedbacks (~50 linhas) |
| `app/core/config.py` | `SLACK_FEEDBACK_WEBHOOK_URL` |

---

## 3. Arquitetura Alvo

### Estrutura de arquivos

```
app/agents/internal/
├── __init__.py                    # Exporta InternalBaseAgent
├── base.py                        # InternalBaseAgent + AgentTrigger + TriggerType
├── scheduler.py                   # AgentScheduler (gerencia triggers autônomos)
└── feedback.py                    # FeedbackAgent (tool_call + inactivity trigger)

app/services/
├── feedback_service.py            # SIMPLIFICADO — apenas persistência
└── notifications/
    ├── __init__.py
    ├── slack_notifier.py          # SlackNotifier genérico
    └── feedback_hooks.py          # Feedback → Slack bridge
```

### Fluxo novo: modelo híbrido (tool call + inactivity trigger)

O FeedbackAgent opera em dois modos complementares:

**Modo 1 — Reativo (LLM decide via tool call):**
```
Usuário: "Consegui criar a cobrança, obrigado!"
        ↓
LLM percebe satisfação + tarefa concluída
        ↓
LLM chama tool: feedback_request_feedback
        ↓
ToolExecutor → FeedbackAgent.execute_action("request_feedback")
  → Valida eligibility (min_messages, cooldown, plano)
  → Retorna guidance OU "não elegível agora"
        ↓
LLM formula a pergunta naturalmente no tom da conversa
        ↓
Usuário: "4 muito bom!"
        ↓
LLM chama tool: feedback_record_feedback(rating=4, comment="muito bom!")
        ↓
FeedbackAgent → FeedbackService.record() + Slack hook + Analytics
        ↓
LLM agradece naturalmente
```

**Modo 2 — Proativo (AgentScheduler dispara após inatividade):**
```
Usuário interage normalmente
        ↓
OwnerBotHandler: scheduler.on_message_received(contact_id)
        ↓
AgentScheduler: registra/reseta timer de 30 min
        ↓
... 30 min sem mensagem ...
        ↓
Timer dispara → FeedbackAgent.execute_action("request_feedback", conditions)
  → Verifica eligibility → elegível
        ↓
AgentScheduler._deliver_message() → WhatsApp
  → "💬 Ei! De 1 a 5, como está sua experiência?"
        ↓
Usuário responde: "4 muito bom"
        ↓
Próxima mensagem → OwnerBotHandler → QueryOrchestrator → LLM
  → LLM vê contexto (pedido de feedback + resposta do usuário)
  → LLM chama: feedback_record_feedback(rating=4, comment="muito bom")
```

**Modo 3 — Timer cancelado (usuário ativo):**
```
Timer de 30 min rodando
        ↓
Usuário manda mensagem aos 15 min
        ↓
scheduler.on_message_received() → cancela timer → registra novo timer
```

### Por que manter o trigger de inatividade?

O LLM **só** atua quando recebe mensagem. Se o usuário usa o StackPilot e depois para, o LLM nunca mais roda para aquele contato. O trigger de inatividade garante que, mesmo sem nova mensagem, o feedback é solicitado — comportamento que já existe e funciona bem.

A diferença: agora é **declarativo** (no agent) em vez de **imperativo** (hardcoded no handler).

### Comparação: antes vs depois

| Aspecto | Antes | Depois |
|---------|-------|--------|
| Quem decide quando pedir | Timer de 30 min (hardcoded) | Híbrido: LLM (contextual) + AgentScheduler (inatividade) |
| Onde vive a lógica | OwnerBotHandler (150 linhas) | FeedbackAgent (~120 linhas, isolado) |
| Elegibilidade | Método no handler | `FeedbackAgent._check_eligibility()` (reusado por ambos modos) |
| Parsing de rating | Regex no handler | LLM parseia naturalmente e passa como parâmetro |
| Estado pendente | `collected_data["feedback_pending"]` | Não precisa — LLM gerencia via contexto de conversa |
| Timer de inatividade | `asyncio.create_task` inline no handler | `AgentScheduler` centralizado, declarado via `get_triggers()` |
| Disponibilidade | Sempre (se onboarding completo) | Controlada por plano + AIConfig + canal |
| Scheduling | Perde no restart do servidor | Fase 1: mesmo (asyncio), Fase 2: persistido no Redis |
| Slack notification | Dentro do FeedbackService | SlackNotifier separado, via hook |
| Configuração | Constantes no handler | `AIConfig.feedback_config` por workspace |
| Canal B2B | Não disponível | Configurável via AIConfig policies |

---

## 4. Implementação Passo a Passo

### Fase 1: Infraestrutura de Internal Agents

**Objetivo:** Criar a base que suporta qualquer internal agent.

#### 1.1 — Criar `app/agents/internal/__init__.py`

```python
from .base import InternalBaseAgent

__all__ = ["InternalBaseAgent"]
```

#### 1.2 — Criar `app/agents/internal/base.py`

Conforme definido em [INTERNAL_AGENTS_ARCHITECTURE.md](INTERNAL_AGENTS_ARCHITECTURE.md), seção 4.

#### 1.3 — Criar `app/agents/internal/scheduler.py`

O `AgentScheduler` gerencia todos os triggers autônomos de internal agents (inactivity, schedule, event). Conforme definido em [INTERNAL_AGENTS_ARCHITECTURE.md](INTERNAL_AGENTS_ARCHITECTURE.md), seção 6.

Responsabilidades:
- `start()` / `stop()` no lifespan do FastAPI
- `on_message_received(contact_id, channel_type)` — reseta timers de inatividade
- `notify_event(event_name, contact_id, **kwargs)` — dispara event triggers
- `_deliver_message(contact_id, result)` — envia mensagem via canal do contato

#### 1.4 — Editar `app/agents/registry.py`

Adicionar método `get_internal_agents()` com filtro por plano e canal:

```python
PLAN_HIERARCHY = {"free": 0, "pro": 1, "business": 2, "enterprise": 3}

def get_internal_agents(
    self,
    plan_type: str = "free",
    channel_type: str | None = None,
) -> List[BaseAgent]:
    """Returns internal agents available for the given plan and channel."""
    result = []
    for agent in self._agents.values():
        if agent.requires_auth:
            continue
        reqs = agent.get_plan_requirements()
        min_plan = reqs.get("min_plan", "free")
        if PLAN_HIERARCHY.get(plan_type, 0) < PLAN_HIERARCHY.get(min_plan, 0):
            continue
        allowed_channels = reqs.get("allowed_channels")
        if allowed_channels and channel_type and channel_type not in allowed_channels:
            continue
        result.append(agent)
    return result
```

#### 1.5 — Editar `app/orchestrator/tool_executor.py`

Adicionar bypass de credenciais para `requires_auth=False`:

```python
if agent.requires_auth:
    credential = self._get_credential(user, agent_name)
    if not credential:
        return ToolExecutionResult(success=False, error="...")
    credentials = {"api_key": decrypt(credential.encrypted_token)}
else:
    credentials = {
        "user_id": str(user.id),
        "contact_id": str(getattr(self._contact, "id", "")) if self._contact else "",
        "workspace_id": str(getattr(self._workspace, "id", "")) if self._workspace else "",
    }
```

#### 1.6 — Editar `app/orchestrator/query_orchestrator.py`

Incluir tools internos filtrados por plano e canal:

```python
# Após tools de API agents
subscription = get_subscription(workspace_id)
for agent in registry.get_internal_agents(
    plan_type=subscription.plan_type,
    channel_type=channel_type,
):
    tools.extend(agent.to_tools())
```

#### 1.7 — Editar `app/main.py` (lifespan)

Inicializar o AgentScheduler:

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

**Entregável:** Framework pronto. Nenhuma mudança funcional ainda.

---

### Fase 2: FeedbackAgent

**Objetivo:** Implementar o agent de feedback.

#### 2.1 — Criar `app/agents/internal/feedback.py`

```python
class FeedbackAgent(InternalBaseAgent):
    name = "feedback"
    display_name = "Feedback"
    description = "Coleta e registra feedback dos usuários sobre a experiência com o StackPilot"
    version = "1.0.0"

    def get_plan_requirements(self):
        return {
            "min_plan": "free",
            "allowed_channels": ["owner"],
        }

    def get_triggers(self):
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

    def get_capabilities(self):
        return {
            "actions": {
                "request_feedback": {
                    "category": "read",
                    "description": (
                        "Verifica se o usuário é elegível para feedback e retorna "
                        "a mensagem de solicitação. Use quando o usuário completou "
                        "uma tarefa significativa ou expressa satisfação/frustração."
                    ),
                    "parameters": {},
                    "required": [],
                    "returns": "Mensagem de feedback ou indicação de não elegível",
                },
                "record_feedback": {
                    "category": "create",
                    "description": "Registra o feedback do usuário (nota e comentário opcional)",
                    "parameters": {
                        "rating": {
                            "type": "integer",
                            "description": "Nota de 1 a 5",
                        },
                        "comment": {
                            "type": "string",
                            "description": "Comentário opcional do usuário",
                        },
                    },
                    "required": ["rating"],
                    "returns": "Confirmação do registro",
                },
                "get_feedback_stats": {
                    "category": "read",
                    "description": "Retorna estatísticas de feedback (média, total, distribuição)",
                    "parameters": {},
                    "required": [],
                    "returns": "Estatísticas agregadas",
                },
            }
        }

    async def execute_action(self, action, params, credentials):
        user_id = credentials.get("user_id")
        contact_id = credentials.get("contact_id")

        if action == "request_feedback":
            return await self._request_feedback(user_id, contact_id)
        elif action == "record_feedback":
            return await self._record_feedback(params, user_id, contact_id)
        elif action == "get_feedback_stats":
            return await self._get_stats(user_id)

        return AgentResponse(success=False, error=f"Ação desconhecida: {action}")
```

**Detalhes de cada action:**

**`request_feedback`** — migra a lógica de `_is_feedback_eligible()`:
- Verifica `min_messages` (agora via AIConfig, não constante)
- Verifica cooldown (dias desde último feedback)
- Se elegível: retorna `AgentResponse(success=True, data={"eligible": True, "message": "..."})`
- Se não: retorna `AgentResponse(success=True, data={"eligible": False, "reason": "..."})`
- O LLM decide se incorpora a pergunta na resposta

**`record_feedback`** — migra a lógica de `record_feedback()` do FeedbackService:
- Valida rating 1-5
- Persiste via `FeedbackService.record()`
- Dispara analytics event
- Dispara notification hook (Slack)
- Retorna confirmação

**`get_feedback_stats`** — novo (aproveitar que já temos os dados):
- Média de rating, total de feedbacks, distribuição por nota
- Útil para o owner ver métricas pelo chat

#### 2.2 — Registrar no Registry

```python
from .internal.feedback import FeedbackAgent

# Em _load_agents():
self._agents["feedback"] = FeedbackAgent()
```

**Entregável:** FeedbackAgent funcional como tool do LLM.

---

### Fase 3: Desacoplar notificações

**Objetivo:** Separar Slack do FeedbackService para reuso.

#### 3.1 — Criar `app/services/notifications/slack_notifier.py`

```python
class SlackNotifier:
    """Generic Slack webhook notifier. Reusable across features."""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    async def send_message(self, text: str, blocks: list[dict] | None = None) -> bool:
        """Send a message to Slack. Returns True on success."""
        if not self.webhook_url:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                payload = {"text": text}
                if blocks:
                    payload["blocks"] = blocks
                response = await client.post(self.webhook_url, json=payload)
                return response.status_code == 200
        except Exception:
            logger.error("Failed to send Slack notification", exc_info=True)
            return False
```

#### 3.2 — Criar `app/services/notifications/feedback_hooks.py`

```python
async def on_feedback_received(
    feedback: UserFeedback,
    user_name: str | None = None,
) -> None:
    """Hook: notifica Slack quando feedback é recebido."""
    notifier = SlackNotifier(settings.SLACK_FEEDBACK_WEBHOOK_URL)
    stars = "★" * feedback.rating + "☆" * (5 - feedback.rating)
    text = f"*Novo feedback* de {user_name or 'usuário'}\n{stars} ({feedback.rating}/5)"
    if feedback.comment:
        text += f"\n> {feedback.comment}"
    await notifier.send_message(text)
```

#### 3.3 — Simplificar `app/services/feedback_service.py`

Remover `_notify_slack()`. O service fica responsável apenas por persistência:

```python
class FeedbackService:
    async def record(self, contact_id, rating, comment=None, user_id=None, trigger="proactive"):
        """Persiste feedback no banco."""
        feedback = UserFeedback(...)
        self.db.add(feedback)
        await self.db.commit()
        return feedback

    async def get_stats(self, user_id=None):
        """Retorna estatísticas agregadas."""
        ...
```

O FeedbackAgent orquestra: chama `FeedbackService.record()` + `on_feedback_received()` + `analytics.track()`.

**Entregável:** Slack desacoplado, reusável para futuras features.

---

### Fase 4: Limpar o OwnerBotHandler

**Objetivo:** Remover toda lógica de feedback do handler.

#### Código a remover do `owner_handler.py`:

| Método/Bloco | Linhas (aprox.) | Destino |
|---|---|---|
| `FEEDBACK_MIN_MESSAGES` | 1 | `AIConfig.feedback_config` |
| `FEEDBACK_DELAY_MINUTES` | 1 | `AgentTrigger.inactivity_minutes` (declarativo) |
| `FEEDBACK_COOLDOWN_DAYS` | 1 | `AIConfig.feedback_config` |
| `_maybe_handle_feedback()` | ~30 | Removido (LLM interpreta e chama tool) |
| `_is_feedback_eligible()` | ~25 | `FeedbackAgent._check_eligibility()` |
| `_extract_rating()` | ~10 | Removido (LLM parseia naturalmente) |
| `_send_delayed_feedback()` (top-level) | ~65 | `AgentScheduler._run_after_inactivity()` (genérico) |
| Bloco de scheduling no `process_message()` | ~10 | 1 linha: `scheduler.on_message_received()` |
| Check de feedback pending no `process_message()` | ~5 | Removido |

**Total removido:** ~150 linhas

**O que fica no handler (1 linha nova):**
```python
# Ao final de process_message(), após enviar resposta da IA:
await self.scheduler.on_message_received(contact.id, channel_type="owner")
```

O handler não sabe que feedback existe. O scheduler avalia internamente quais agents têm triggers de inatividade e gerencia os timers.

#### Migração de estado

| Estado atual (`collected_data`) | Estado novo |
|---|---|
| `feedback_pending: bool` | Removido — não precisa mais (LLM gerencia) |
| `feedback_asked_at: datetime` | Removido — usar `last created_at from user_feedbacks WHERE trigger='proactive'` |
| `last_feedback_at: datetime` | Removido — usar `MAX(created_at) from user_feedbacks` |

**Não precisa de migration** — os dados em `collected_data` simplesmente param de ser usados. A tabela `user_feedbacks` já tem tudo que precisa.

**Entregável:** OwnerBotHandler limpo, feedback completamente desacoplado.

---

### Fase 5: Configuração por workspace

**Objetivo:** Permitir customização de feedback via AIConfig.

#### Editar `app/models/ai_config.py`

Adicionar campo:

```python
feedback_config = Column(JSON, default=lambda: {
    "enabled": True,
    "min_messages": 5,
    "cooldown_days": 14,
    "channels": ["owner"],  # Em quais canais o feedback é coletado
})
```

O `FeedbackAgent._check_eligibility()` consulta essa config:

```python
async def _check_eligibility(self, user_id, contact_id):
    ai_config = ...  # Query AIConfig do workspace
    config = ai_config.feedback_config or DEFAULT_CONFIG

    if not config.get("enabled", True):
        return False, "Feedback desabilitado para este workspace"

    min_messages = config.get("min_messages", 5)
    cooldown_days = config.get("cooldown_days", 14)
    # ... validações ...
```

**Entregável:** Feedback configurável por workspace.

---

### Fase 6: Instruções no prompt

**Objetivo:** Guiar o LLM sobre quando usar o FeedbackAgent.

#### Editar `app/prompts/builder.py`

Na seção de tools internos, adicionar guidance:

```markdown
## Ferramentas internas

### Feedback
Você tem acesso a ferramentas de feedback para coletar a opinião do usuário.

**Quando usar `feedback_request_feedback`:**
- Após o usuário completar uma tarefa significativa com sucesso
- Quando o usuário expressa satisfação ou frustração
- Após o primeiro uso bem-sucedido de uma integração
- NÃO use em toda interação — seja seletivo e natural

**Quando usar `feedback_record_feedback`:**
- Quando o usuário responde com uma nota (1-5) e/ou comentário
- Extraia rating e comment da mensagem do usuário

**Quando usar `feedback_get_feedback_stats`:**
- Quando o owner perguntar sobre métricas de satisfação
```

**Entregável:** LLM sabe quando e como usar feedback.

---

### Fase 7: Prompt de system com guidance para o LLM

O `request_feedback` retorna guidance para o LLM ao invés de uma mensagem fixa. Exemplo:

```python
async def _request_feedback(self, user_id, contact_id):
    eligible, reason = await self._check_eligibility(user_id, contact_id)

    if not eligible:
        return AgentResponse(
            success=True,
            data={"eligible": False, "reason": reason},
            agent_name=self.name,
        )

    return AgentResponse(
        success=True,
        data={
            "eligible": True,
            "guidance": (
                "O usuário é elegível para feedback. Pergunte de forma natural "
                "e contextual — algo como 'A propósito, de 1 a 5, como está "
                "sendo sua experiência com o StackPilot?'. Não force a pergunta "
                "se o momento não for adequado."
            ),
        },
        agent_name=self.name,
    )
```

O LLM recebe a guidance e formula a pergunta no tom da conversa — muito mais natural que uma mensagem hardcoded.

---

## 5. Admin Endpoint

O `GET /api/v1/admin/feedbacks` permanece praticamente inalterado. Única mudança: a importação do `FeedbackService` pode mudar se o service for relocado, mas a interface é a mesma.

---

## 6. Ordem de Execução e Dependências

```
Fase 1: Infraestrutura ──────────────────┐
  (internal/base.py, scheduler.py,       │
   registry, tool_executor,              │
   query_orchestrator, main.py)          │
                                         ▼
Fase 2: FeedbackAgent ───────────────── Fase 3: Notificações
  (feedback.py, registro,                (slack_notifier.py,
   get_triggers, get_plan_requirements)   feedback_hooks.py)
         │                                      │
         ▼                                      ▼
Fase 4: Limpar OwnerBotHandler ─────────────────┘
  (remover ~150 linhas,
   adicionar scheduler.on_message_received)
         │
         ▼
Fase 5: Config por workspace
  (AIConfig.feedback_config)
         │
         ▼
Fase 6: Prompt instructions
  (builder.py)
```

**Fases 2 e 3 podem ser paralelas.** Fase 4 depende de ambas. Fases 5 e 6 podem ser feitas em qualquer ordem após Fase 4.

---

## 7. Riscos e Mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|-------|--------------|---------|-----------|
| LLM pede feedback em momentos inadequados | Média | Baixo | Instruções claras no prompt + `_check_eligibility()` como guardrail no agent |
| LLM nunca pede feedback via tool call | Baixa | Baixo | O trigger de inatividade garante coleta mesmo sem LLM; monitorar via analytics |
| Timers de inatividade perdem no restart | Média | Baixo | Fase 1: mesmo comportamento de hoje. Fase 2: persistir no Redis |
| Duplicação de triggers em multi-instance | Baixa (single instance hoje) | Médio | Fase 3: leader election via Redis lock |
| ToolExecutor quebra para agents sem credencial | Baixa | Alto | O check `requires_auth` é simples e testável. Cobrir com teste unitário. |
| Testes existentes quebram | Média | Médio | Os testes de feedback no handler precisam ser migrados para testar o FeedbackAgent + AgentScheduler |
| Agent disponível em plano errado | Baixa | Médio | `get_plan_requirements()` + testes unitários verificando filtragem |
| Performance — agent consulta DB a cada tool call | Baixa | Baixo | Queries simples (1 COUNT, 1 MAX) — negligível |

---

## 8. Testes

### Testes a criar

```python
# test_feedback_agent.py
class TestFeedbackAgent:
    async def test_request_feedback_eligible()
    async def test_request_feedback_not_eligible_cooldown()
    async def test_request_feedback_not_eligible_min_messages()
    async def test_record_feedback_valid()
    async def test_record_feedback_invalid_rating()
    async def test_get_feedback_stats()
    async def test_get_feedback_stats_empty()

# test_slack_notifier.py
class TestSlackNotifier:
    async def test_send_message_success()
    async def test_send_message_no_webhook()
    async def test_send_message_timeout()

# test_tool_executor_internal.py
class TestToolExecutorInternal:
    async def test_internal_agent_no_credential_lookup()
    async def test_internal_agent_receives_context()
    async def test_internal_agent_filtered_by_plan()
    async def test_internal_agent_filtered_by_channel()

# test_agent_scheduler.py
class TestAgentScheduler:
    async def test_inactivity_timer_fires_after_delay()
    async def test_inactivity_timer_cancelled_on_new_message()
    async def test_inactivity_timer_reset_on_new_message()
    async def test_deliver_message_sends_to_correct_channel()
    async def test_event_trigger_fires_on_notify()
    async def test_schedule_trigger_runs_periodically()

# test_registry_internal_agents.py
class TestRegistryInternalAgents:
    def test_get_internal_agents_returns_only_internal()
    def test_get_internal_agents_filters_by_plan_free()
    def test_get_internal_agents_filters_by_plan_pro()
    def test_get_internal_agents_filters_by_channel()
    def test_get_internal_agents_enterprise_sees_all()
```

### Testes a remover/migrar

Os testes existentes em `test_owner_handler` que cobrem feedback devem ser migrados para `test_feedback_agent` e `test_agent_scheduler`. O handler test deve verificar apenas que:
- Feedback **não** é mais tratado no handler
- `scheduler.on_message_received()` é chamado após cada mensagem processada

---

## 9. Métricas de Sucesso

| Métrica | Como medir | Meta |
|---------|-----------|------|
| Feedback collection rate | `feedback_received` events / active users | >= taxa atual |
| Naturalidade | Análise qualitativa das conversas | Feedback pedido em contexto relevante |
| OwnerBotHandler LOC | Diff de linhas | -150 linhas |
| Cobertura de testes | pytest --cov para feedback agent | >= 90% |

---

## 10. Resumo de Arquivos Afetados

| Arquivo | Ação |
|---|---|
| `app/agents/internal/__init__.py` | **CRIAR** — exports |
| `app/agents/internal/base.py` | **CRIAR** — `InternalBaseAgent` + `AgentTrigger` + `TriggerType` |
| `app/agents/internal/scheduler.py` | **CRIAR** — `AgentScheduler` |
| `app/agents/internal/feedback.py` | **CRIAR** — `FeedbackAgent` |
| `app/agents/registry.py` | **EDITAR** — registrar FeedbackAgent, `get_internal_agents(plan, channel)` |
| `app/channels/owner/owner_handler.py` | **EDITAR** — remover ~150 linhas, adicionar `scheduler.on_message_received()` |
| `app/orchestrator/tool_executor.py` | **EDITAR** — bypass de credenciais para agents internos |
| `app/orchestrator/query_orchestrator.py` | **EDITAR** — incluir tools internos filtrados por plano/canal |
| `app/main.py` | **EDITAR** — inicializar AgentScheduler no lifespan |
| `app/services/feedback_service.py` | **EDITAR** — remover `_notify_slack`, manter só persistência |
| `app/services/notifications/slack_notifier.py` | **CRIAR** — notificador Slack genérico |
| `app/services/notifications/feedback_hooks.py` | **CRIAR** — event handler feedback → Slack |
| `app/models/ai_config.py` | **EDITAR** — adicionar `feedback_config` |
| `app/prompts/builder.py` | **EDITAR** — instruções para tools internos + filtro por plano |

---

## 11. Futuro: Outros Internal Agents

Este refactoring abre caminho para:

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

Todos seguem o mesmo padrão: `InternalBaseAgent` → `get_plan_requirements()` → `get_triggers()` → `get_capabilities()` → `execute_action()` → registrar no registry.
