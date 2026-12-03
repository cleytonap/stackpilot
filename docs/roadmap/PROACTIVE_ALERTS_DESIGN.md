# Alertas Proativos — Design Document

**Data:** 2026-03-20
**Status:** Draft (rev.5 — incorpora achados de review: executor_user_id, ActionGuard para tools internas, idempotência por scheduled_occurrence_at, webhook identification path-based, template_key para system alerts, conversa autoritativa para 24h)
**Autor:** StackPilot Contributors

---

## 1. Problema

O StackPilot hoje é **puramente reativo** — o usuário precisa abrir o WhatsApp e perguntar para obter informação. A promessa do produto ("analisa, sugere, antecipa e executa") exige proatividade: o sistema deve tomar a iniciativa de comunicar informações relevantes sem que o usuário peça.

O gap de infraestrutura é claro: não existe scheduler, task queue, nem mecanismo de envio de mensagens fora do fluxo de webhook (exceto um `asyncio.sleep` frágil em `owner_handler.py`).

---

## 2. Alternativas Consideradas

### A. Briefing Diário Automático

Mensagem fixa enviada todo dia às 8h com saldo, cobranças vencendo e inadimplentes.

| Pros | Contras |
|------|---------|
| Zero config para o usuário | Conteúdo genérico — pode não ser relevante |
| "Liga e funciona" | Risco de irritação (spam percebido) |
| Simples de implementar | Precisa decidir conteúdo por conta própria |
| | Não serve como base para alertas customizados |

### B. Alertas Proativos por Demanda (heartbeat)

O usuário descreve o que quer receber e quando. O sistema cria jobs recorrentes que acordam periodicamente, coletam dados, e entregam via WhatsApp.

| Pros | Contras |
|------|---------|
| Usuário define o que é relevante | Requer NLU para interpretar pedidos |
| Infra genérica — serve para qualquer caso | Mais edge cases (ambiguidade, validação) |
| Briefing vira caso especial (alerta sugerido) | Usuário precisa saber o que pedir |
| Menor risco de spam (usuário pediu) | |
| Product-market fit mais rápido (aprende com os pedidos) | |
| Diferencial competitivo mais claro | |

### C. Híbrido (B primeiro, A como sugestão)

Implementar alertas proativos como infra genérica. Briefing diário é oferecido como sugestão ("Quer que eu te mande um resumo diário às 8h?") e internamente é apenas um alerta pré-configurado.

**Decisão: Opção C.** A infra é a mesma. Alertas são o caso genérico. Briefing é um alerta com prompt pré-definido.

---

## 3. Constraints

### Janela de 24h do WhatsApp

- Mensagens de sessão (gratuitas) só podem ser enviadas dentro de 24h da última mensagem do usuário.
- Template messages (pagas, requerem aprovação da Meta) estão **fora do escopo** inicial.
- **Decisão**: alertas só são entregues se a janela estiver aberta. Fora da janela, o alerta é marcado como `skipped`. Quando o usuário voltar a interagir, o sistema menciona alertas perdidos e sugere reativação.

### Gating por Plano

- Planos existentes: FREE, PRO, BUSINESS, ENTERPRISE (só FREE ativo hoje).
- `PLAN_LIMITS` em `app/models/subscription.py` já define limites por feature.
- **Decisão**: adicionar `max_alerts` ao `PLAN_LIMITS`. Ex: FREE=0, PRO=5, BUSINESS=ilimitado.
- Briefing sugerido conta como 1 alerta no limite do plano.

### Custo operacional

O custo varia por tipo de alerta:

| Tipo | Trigger | Chamada LLM | Custo por execução |
|------|---------|-------------|-------------------|
| **Incondicional** | Cron (ex: todo dia 8h) | Sempre — LLM formata e entrega | 1 chamada LLM por disparo |
| **Condicional por polling** | Cron (ex: a cada 2h) | Só se pre-flight detectar mudança | ~0 na maioria (pre-flight em código puro); 1 chamada LLM quando condição atendida |
| **Condicional por evento** | Webhook externo (ex: Asaas) | Só quando evento chega E match com alerta | ~0 para eventos sem match (DB lookup); 1 chamada LLM quando match encontrado |

- **Pre-flight check** (Fase 2): coleta dados via API, compara hash com `last_preflight_hash`, skip sem LLM se nada mudou. Redução de custo LLM estimada em ~60-80% para alertas condicionais por polling.
- **Webhook handler** (Fase 3): identifica workspace via token na URL path (ou fallback por token no payload), faz lookup de alertas por `event_filter`, acorda LLM só se match. Custo por evento sem match: ~0 (apenas DB query).
- Frequência mínima de polling (Fase 2): **1–2 horas** (reduz custo sem perder utilidade).
- Escala: 100–1000 workspaces, ~5 alertas/workspace = 500–5000 jobs.
- Alertas incondicionais (Fase 1): 1 chamada LLM por disparo — sem otimização possível, mas frequência é tipicamente 1-2x/dia.
- Alertas por evento (Fase 3): custo proporcional ao volume de eventos do provedor, não ao número de alertas. Handler leve filtra antes do LLM.

---

## 4. Decisões de Design

### 4.1 Arquitetura Geral

Três caminhos de trigger convergem para o mesmo pipeline de delivery:

```
                                                    ┌──────────────────┐
  CAMINHO 1: Cron (Fases 1 e 2)                    │                  │
  ┌─────────────┐     ┌──────────────┐              │ QueryOrchestrator │
  │  Scheduler   │────▶│  Job Runner   │──────┐      │   (LLM + Tools)   │
  │ (APScheduler │     │ - pre-checks │      │      │                   │
  │  4 + PG +    │     │ - idempotência│      │      │ - formata msg     │
  │  Redis EB)   │     └──────────────┘      │      │ - tool calls extra │
  └─────────────┘                            │      └────────┬─────────┘
                                             │               │
  CAMINHO 2: Polling condicional (Fase 2)    │        ┌──────▼───────┐
  Job Runner ──▶ Pre-flight Check ───────────┼───────▶│   Delivery    │
                 │ - chama API               │        │  (WhatsApp    │
                 │ - hash mudou?             │        │   adapter)    │
                 │ - skip se igual ──▶ FIM   │        └──────────────┘
                                             │               ▲
  CAMINHO 3: Webhook externo (Fase 3)        │               │
  ┌─────────────────┐     ┌──────────────┐   │               │
  │ Asaas/MP/PagSeg  │────▶│  Webhook      │──┘               │
  │ POST /webhooks/  │     │  Handler      │──────────────────┘
  │ payment/{provider}│     │ - identifica  │
  └─────────────────┘     │   workspace   │
                          │ - lookup alert │
                          │ - match? → LLM │
                          │ - no match? FIM│
                          └──────────────┘
```

**Princípio**: o LLM (QueryOrchestrator) e o Delivery são compartilhados por todos os caminhos. Só o trigger muda.

### 4.2 Modelo de Dados

```sql
scheduled_alerts
├── id              UUID PK
├── workspace_id    FK → workspaces
├── contact_id      FK → contacts       -- Destinatário (contém channel_type, channel_identifier, canal ativo)
├── executor_user_id FK → users         -- Usuário cujas credenciais são usadas na execução (default: owner no momento da criação)
├── name            VARCHAR             -- "Resumo diário", "Alerta cobrança João"
├── prompt          TEXT NULL           -- Prompt injetado no LLM (alertas do usuário). NULL se template_key preenchido.
├── template_key    VARCHAR NULL        -- Chave de template para alertas do sistema (ex: "daily_briefing"). Prompt gerado no runtime.
│
│   -- Tipo e trigger --
├── alert_kind      VARCHAR DEFAULT 'unconditional'
│                                       -- 'unconditional': sempre entrega (Fase 1)
│                                       -- 'conditional_poll': cron + pre-flight (Fase 2)
│                                       -- 'conditional_event': webhook trigger (Fase 3)
├── trigger_type    VARCHAR             -- "cron" (Fases 1+2) | "event" (Fase 3)
├── schedule_cron   VARCHAR             -- Expressão cron: "0 8 * * 1-5" (quando trigger_type=cron)
├── timezone        VARCHAR             -- Herda do workspace (default "America/Sao_Paulo")
│
│   -- Pre-flight para polling condicional (Fase 2) --
├── preflight_datasource  VARCHAR NULL  -- "asaas_balance", "asaas_overdue", "gcal_today", etc.
├── preflight_params      JSONB NULL    -- {"threshold": 1000, "operator": "lt", "days_overdue": 3}
├── last_preflight_hash   VARCHAR NULL  -- Hash do último snapshot → skip se igual
├── last_condition_met    BOOLEAN NULL  -- Edge triggering: true se condição estava atendida no último check
│
│   -- Event trigger para webhook condicional (Fase 3) --
├── event_source    VARCHAR NULL        -- "asaas" | "mercadopago" | "pagseguro"
├── event_filter    JSONB NULL          -- {"event_type": "PAYMENT_RECEIVED", "payment_id": "pay_abc"}
├── one_shot        BOOLEAN DEFAULT false -- true = auto-desativa após primeira entrega
│
│   -- Controle --
├── enabled         BOOLEAN             -- Toggle on/off
├── is_system       BOOLEAN             -- true = sugerido pelo sistema (briefing)
├── created_by      VARCHAR             -- "user" | "system" | "onboarding"
├── next_run_at     TIMESTAMP           -- Próxima execução calculada (NULL para trigger_type=event)
├── last_run_at     TIMESTAMP           -- Última execução
├── last_status     VARCHAR             -- "delivered" | "skipped_window" | "skipped_idle" | "skipped_no_data" | "skipped_misfire" | "skipped_quiet" | "error" | "suspended"
├── consecutive_errors INT              -- Para backoff (max 5 → auto-suspend)
├── first_error_at  TIMESTAMP NULL      -- Início da janela de erros consecutivos (auto-suspend por tempo)
├── created_at      TIMESTAMP
├── updated_at      TIMESTAMP
```

**Nota sobre schema**: todos os campos são criados na migration da Fase 1 (os de Fases 2/3 como nullable). Isso evita migrations disruptivas ao adicionar novas fases.

**Nota sobre `prompt` vs `template_key`**: alertas criados pelo usuário usam `prompt` (texto livre gerado pelo LLM na criação). Alertas do sistema (`is_system=true`, ex: briefing diário) usam `template_key` — o prompt é gerado no runtime a partir de um template versionado em código. Isso permite evoluir templates de briefing, corrigir prompts globalmente e manter DRY sem afetar alertas customizados do usuário. Exatamente um dos dois campos deve ser preenchido (constraint: `CHECK(prompt IS NOT NULL OR template_key IS NOT NULL)`).

**Nota sobre `executor_user_id`**: o runtime atual (`QueryOrchestrator._get_active_providers()` e `ToolExecutor`) resolve credenciais por `user_id`, não por `workspace_id`. Em workspaces com múltiplos membros, o alerta precisa de um executor determinístico. `executor_user_id` é preenchido na criação com o owner do workspace (via `_get_workspace_user(workspace_id)`). Se o owner for removido ou suas credenciais desativadas, o alerta é auto-suspenso com `last_status="suspended"` e motivo "executor_credentials_invalid". Migração futura para credenciais workspace-scoped eliminará esse campo.

**Por que `contact_id` sem `channel_id`?** O modelo `Contact` já possui o canal ativo — duplicar `channel_id` no alerta cria risco de referência stale (ex: cliente troca de WhatsApp provider). Na hora do delivery, o canal é resolvido via `Contact`:

```python
contact = db.get(Contact, alert.contact_id)
adapter = get_adapter_for_channel(contact.active_channel)
```

Isso segue o princípio SSOT (single source of truth) e reaproveita `Conversation.is_within_session_window()` via `contact_id`.

**Resolução da conversa autoritativa**: um `contact_id` pode ter múltiplas conversas ao longo do tempo. Para verificar a janela de 24h, o sistema usa a **conversa mais recente** do contact: `Conversation.query.filter_by(contact_id=X).order_by(Conversation.created_at.desc()).first()`. Se não há conversa ou a session window está expirada → `skipped_window`.

**Idempotência**: tabela auxiliar `alert_executions` com chave de deduplicação por tipo de trigger (ver seção 4.6).

```sql
alert_executions
├── id                  UUID PK
├── alert_id            FK → scheduled_alerts
├── scheduled_occurrence_at TIMESTAMP NULL -- Momento lógico do disparo cron (antes de jitter/misfire). UNIQUE com alert_id para cron.
├── external_event_id   VARCHAR NULL    -- ID do evento do provedor (UNIQUE com alert_id para webhooks)
├── scheduled_for       TIMESTAMP       -- Quando deveria ter rodado (= scheduled_occurrence_at + jitter). Mede delay real.
├── started_at          TIMESTAMP       -- Início da execução
├── finished_at         TIMESTAMP       -- Fim da execução
├── status              VARCHAR         -- "delivered" | "skipped_*" | "error"
├── skip_reason         VARCHAR         -- Detalhe quando status=skipped_* (ex: "window_expired", "no_data")
├── llm_cost_tokens     INT             -- Tokens consumidos (observabilidade de custo)
├── provider_message_id VARCHAR         -- ID da mensagem no WhatsApp (correlaciona read receipts)
├── error_message       TEXT            -- Se status=error
├── created_at          TIMESTAMP
```

**Idempotência dual**: dois mecanismos conforme o tipo de trigger:
- **Cron (Fases 1+2)**: `UNIQUE(alert_id, scheduled_occurrence_at)` onde `scheduled_occurrence_at` = o momento lógico em que o cron deveria ter disparado (calculado a partir da expressão cron, antes de aplicar jitter, quiet hours ou misfire). Isso evita que jitter (8h00 → 8h00+45s), quiet hours (22h → 7h+jitter) ou misfire (8h → 8h50) corrompam a chave de deduplicação. Exemplo: alerta com cron `0 8 * * *` sempre gera `scheduled_occurrence_at = 2026-03-20T08:00:00`, independente de quando realmente executa.
- **Evento (Fase 3)**: `UNIQUE(alert_id, external_event_id)` onde `external_event_id` = ID do evento do provedor (ex: Asaas envia `payment.id`). Isso evita duplicação quando o provedor faz retry que cruza virada de minuto.

**Retention policy**: execuções mais antigas que 30 dias são purgadas por task assíncrona diária (`DELETE FROM alert_executions WHERE created_at < NOW() - INTERVAL '30 days'`). Em escala de 1000 workspaces × 5 alertas × 12 execuções/dia = ~60k linhas/dia, isso mantém a tabela em ~1.8M linhas no pico.

### 4.3 Scheduler

**Fonte de verdade única: tabela `scheduled_alerts`** com campo `next_run_at`. O scheduler é um poller DB-backed que consulta essa tabela periodicamente. Não há datastore paralelo — `scheduled_alerts` É o datastore.

- **Motor**: APScheduler 4.x com PostgreSQL datastore + Redis event broker.
  - APScheduler gerencia o tick periódico (a cada 60s) e garante locking distribuído via Postgres (row-level locks).
  - A tabela `scheduled_alerts.next_run_at` é consultada pelo job master do APScheduler — não há um poller separado. APScheduler é o mecanismo que alimenta o poller, não uma segunda fonte de verdade.
  - Redis serve como event bus (pub/sub) entre instâncias — prepara para múltiplos workers no futuro.

- **Topologia (decisão explícita):**
  - **MVP**: scheduler in-process, dentro do FastAPI via lifespan event (já existe em `app/main.py`). Viável porque o app roda como single uvicorn process — sem risco de duplicação.
  - **Guard defensivo**: no startup do scheduler, emitir `WARNING: APScheduler running in-process. Ensure only 1 worker process is active (uvicorn --workers 1). Multiple workers will cause duplicate job execution.` Isso protege contra deploy acidental com múltiplos workers.
  - **Critério de migração**: quando deploy migrar para múltiplos workers (gunicorn, Kubernetes replicas), extrair o scheduler para um **worker dedicado** (processo separado que só executa alertas). APScheduler 4 com PG datastore + Redis event broker já suporta essa transição sem mudança de código — apenas mudança de topologia de deploy.
  - **Alternativa considerada (poller puro sem APScheduler)**: um `asyncio.create_task` com `SELECT ... FOR UPDATE SKIP LOCKED` a cada 60s, sem dependência do APScheduler. Mais simples para MVP, mas sem locking distribuído nativo e sem event bus para multi-worker. Se APScheduler 4 provar-se complexo demais na prática, esta é a fallback.

- O job master acorda a cada 60s, consulta `scheduled_alerts` com `next_run_at <= now AND enabled = true`, e executa.
- Após execução, calcula próximo `next_run_at` baseado no `schedule_cron`.
- Concurrency: pool limitado (ex: 5 simultâneos). Jitter de 0-60s aplicado ao dispatch para evitar spike em horários cheios (ex: todos às 8h).

- **Políticas operacionais:**
  - **Misfire** (job perdido por downtime): executa se atraso < 1h, skip se > 1h (briefing das 8h às 8h45 ainda é útil; às 14h não). Jobs com misfire > 1h marcados como `skipped_misfire`.
  - **Coalescing**: coberto pela idempotência — no máximo 1 execução por `execution_window`.
  - **Max concurrent jobs**: 5 (configurável).
  - **Quiet hours**: não envia entre 22h–7h (configurável por workspace via `timezone`). Jobs em quiet hours são adiados para o início do próximo período ativo, com **jitter expandido de 0-15 minutos** (em vez dos 0-60s normais) para evitar thundering herd às 7h quando milhares de alertas adiados acordam simultaneamente.
  - **Auto-suspend**: usa janela temporal em vez de contagem pura. Marca `first_error_at` no primeiro erro consecutivo. Auto-suspend acontece se `now - first_error_at > 24h` E `consecutive_errors >= 5`. Isso evita que uma falha temporária de 5h (com polling horário) desabilite um alerta essencial. Backoff exponencial entre retries: 5min → 30min → 2h → 6h → 12h.

### 4.4 Fluxo de Execução de um Alerta

O fluxo diverge no step 4 dependendo do `alert_kind`. Os steps 1-3 (trigger + pre-checks) e 5-7 (LLM + delivery + pós) são compartilhados.

#### Steps compartilhados (todos os tipos)

```
1. Trigger:
   a. alert_kind = "unconditional" ou "conditional_poll":
      Scheduler identifica job due (next_run_at <= now)
   b. alert_kind = "conditional_event":
      Webhook handler recebe evento externo, faz lookup de alertas com event_filter match

2. Idempotência:
   a. Para cron alerts: tenta INSERT em alert_executions (alert_id, scheduled_occurrence_at) → se UNIQUE violation, skip
   b. Para event alerts: tenta INSERT em alert_executions (alert_id, external_event_id) → se UNIQUE violation, skip

3. Pre-checks:
   a. Workspace tem plano com alertas? → senão skip
   b. Janela 24h aberta? Usa Conversation.is_within_session_window() via contact_id → senão mark "skipped_window"
   c. Usuário interagiu há menos de 5min? (now - last_interaction < 5min) → adia 5min (evita interromper conversa)
   d. Dentro de quiet hours (22h-7h no timezone do workspace)? → adia para 7h
   e. Após 3 adiamentos consecutivos → envia mesmo assim
```

#### Step 4: branching por alert_kind

```
4A. Incondicional (alert_kind = "unconditional") — Fase 1:
    a. Resolve executor via alert.executor_user_id (credenciais determinísticas)
    b. SEM pre-flight — vai direto para o LLM
    c. LLM sempre executa e sempre entrega

4B. Condicional por polling (alert_kind = "conditional_poll") — Fase 2:
    a. Resolve executor via alert.executor_user_id (credenciais determinísticas)
    b. Pre-flight em código puro (sem LLM):
       - Usa preflight_datasource para determinar qual API chamar
         (ex: "asaas_balance" → chama get_balance(), "asaas_overdue" → chama list_overdue())
       - Computa hash do resultado
       - Se hash == last_preflight_hash → mark "skipped_no_data", fim
       - Se hash diferente → atualiza last_preflight_hash
    c. Avalia condição via preflight_params:
       (ex: {"threshold": 1000, "operator": "lt"} → saldo < 1000?)
       - Se condição NÃO atendida → atualiza last_condition_met=false, mark "skipped_no_data", fim
       - Se condição atendida MAS last_condition_met já era true → mark "skipped_no_data", fim
         (Edge triggering: dispara só na transição false→true, não enquanto a condição persiste)
       - Se condição atendida E last_condition_met era false/null → atualiza last_condition_met=true,
         prossegue para LLM
    d. Sumarização antes do LLM:
       - Dados crus da API são truncados/sumarizados em código puro antes de injetar no LLM
       - Ex: 200 cobranças → "Total atrasadas: 200. Valor total: R$45.000. Top 5 mais recentes: [...]"
       - Evita context bloat e custo desnecessário de tokens

4C. Condicional por evento (alert_kind = "conditional_event") — Fase 3:
    a. Evento já chegou via webhook — payload do evento disponível
    b. Resolve workspace user via _get_workspace_user(workspace_id)
    c. Prossegue direto para LLM com payload do evento como contexto
    d. Se one_shot=true → após delivery, marca enabled=false (condição satisfeita)
```

#### Steps compartilhados (continuação)

```
5. Execução (LLM):
   a. Passa prompt do alerta + dados de contexto ao QueryOrchestrator:
      - Incondicional: sem dados extras (LLM coleta via tools)
      - Condicional poll: dados pré-coletados do pre-flight
      - Condicional event: payload do evento externo
   b. LLM formata mensagem; pode fazer tool calls adicionais se relevante

6. Delivery:
   a. Instancia adapter via get_adapter_for_channel(channel) usando channel_id do alerta
   b. Formata para WhatsApp (markdown_to_whatsapp)
   c. Envia via adapter.send_message(contact.channel_identifier, response)
   d. Para alertas recorrentes com adapter Meta/360dialog: adiciona botão interativo "Continuar recebendo"
   e. Para Twilio (sem suporte a buttons): adiciona texto "Responda CONTINUAR para manter ativo"
   f. Salva provider_message_id do SendResult em alert_executions

7. Pós-execução:
   a. Atualiza last_run_at, last_status em scheduled_alerts
   b. Atualiza alert_executions: status, finished_at, llm_cost_tokens, provider_message_id
   c. Se trigger_type=cron: calcula next_run_at (cron + jitter)
   d. Se one_shot=true e status=delivered: marca enabled=false
   e. Se erro: incrementa consecutive_errors; se first_error_at é null, marca first_error_at=now; aplica backoff exponencial
   f. Se consecutive_errors >= 5 E now - first_error_at > 24h: marca enabled=false, last_status="suspended"
   g. Se sucesso após erros: reseta consecutive_errors=0, first_error_at=null
   h. Alerta suspenso → notifica usuário na próxima interação
```

### 4.5 Criação de Alertas pelo Usuário

O usuário interage via conversa natural. O LLM classifica o tipo de alerta e extrai metadata estruturada.

#### Exemplo: Alerta incondicional (Fase 1)

```
Usuário: "Me manda um resumo das cobranças todo dia às 9h"
LLM: detecta intent → alerta incondicional (cron, sempre entrega)
LLM: chama tool create_alert(
    name="Resumo de cobranças diário",
    prompt="Gere um resumo das cobranças do dia para este workspace...",
    alert_kind="unconditional",
    schedule_cron="0 9 * * *"
)
LLM: "Pronto! Vou te mandar um resumo das cobranças todo dia às 9h.
      Você pode cancelar a qualquer momento dizendo 'cancela meus alertas'."
```

#### Exemplo: Alerta condicional por polling (Fase 2)

```
Usuário: "Me avisa se o saldo cair abaixo de R$1.000"
LLM: detecta intent → alerta condicional (precisa monitorar periodicamente)
LLM: classifica datasource = "asaas_balance", condição = {threshold: 1000, operator: "lt"}
LLM: chama tool create_alert(
    name="Alerta saldo baixo",
    prompt="O saldo do workspace caiu abaixo de R$1.000. Informe o valor atual e sugira ações.",
    alert_kind="conditional_poll",
    schedule_cron="0 */2 * * *",
    preflight_datasource="asaas_balance",
    preflight_params={"threshold": 1000, "operator": "lt"}
)
LLM: "Vou monitorar seu saldo a cada 2h e te avisar se cair abaixo de R$1.000."
```

#### Exemplo: Alerta condicional por evento (Fase 3)

```
Usuário: "Me avisa quando a cobrança do João Silva for paga"
LLM: detecta intent → alerta por evento (webhook do Asaas pode notificar)
LLM: resolve payment_id consultando cobranças em aberto do João Silva
LLM: chama tool create_alert(
    name="Pagamento João Silva",
    prompt="A cobrança do João Silva foi paga. Informe detalhes do pagamento.",
    alert_kind="conditional_event",
    event_source="asaas",
    event_filter={"event_type": "PAYMENT_RECEIVED", "payment_id": "pay_abc123"},
    one_shot=true
)
LLM: "Vou te avisar assim que a cobrança do João Silva for paga."
```

#### Tools no QueryOrchestrator

- `create_alert(name, prompt, alert_kind, schedule_cron?, preflight_datasource?, preflight_params?, event_source?, event_filter?, one_shot?)`
- `list_alerts()` → lista alertas ativos
- `update_alert(id, ...)` → edita frequência, prompt, toggle
- `delete_alert(id)` → remove alerta

**Nota**: o LLM é responsável por classificar corretamente o `alert_kind` e extrair metadata. Prompt engineering na tool description deve guiar essa classificação com exemplos claros. Se o LLM não conseguir classificar com confiança, deve perguntar ao usuário.

### 4.6 Idempotência

Dois mecanismos conforme o tipo de trigger:

**Cron (Fases 1+2):**
- `UNIQUE(alert_id, scheduled_occurrence_at)` onde `scheduled_occurrence_at` = momento lógico do cron (antes de jitter/misfire/quiet hours).
- INSERT atômico: se constraint viola, job é silenciosamente ignorado (at-most-once garantido).
- Elimina race conditions por restart do scheduler ou dispatch duplicado.
- Jitter, quiet hours e misfire NÃO afetam a chave — o `scheduled_occurrence_at` é calculado deterministicamente a partir da expressão cron.

**Evento (Fase 3):**
- `UNIQUE(alert_id, external_event_id)` onde `external_event_id` = ID do evento do provedor.
- Provedores como Asaas fazem retries quando o webhook não recebe 200 em tempo hábil. Se o retry cruza virada de minuto (ex: 10:04:59 → 10:05:02), idempotência baseada em tempo falha. O ID do evento é a chave natural e imutável.
- INSERT atômico: mesmo princípio do cron — se constraint viola, evento descartado silenciosamente.

### 4.7 Interação com Conversa Ativa

- Se `last_user_interaction_at` < 5min → adia execução em 5min.
- Se após 3 adiamentos consecutivos → envia mesmo assim (usuário pode estar em conversa longa).
- Mensagem de alerta tem prefixo visual claro para distinguir de resposta conversacional.

---

## 5. Arquitetura Modular: Alertas como Feature Interna

### A pergunta

Faz sentido implementar Alertas Proativos seguindo o padrão de agentes (`BaseAgent`, `AgentRegistry`) — o mesmo usado por Asaas, MercadoPago, Google Calendar?

A intenção seria criar um modelo "plug-and-play" que torne simples acoplar ou remover funcionalidades sem alterar o `QueryOrchestrator`.

### Análise de acoplamento do sistema de agentes atual

O padrão de agentes não é apenas uma classe base — é um ecossistema com acoplamentos em 5 pontos críticos:

1. **Gating por credenciais** (`query_orchestrator.py:286-295`): tools só aparecem para o LLM se existir `APICredential.is_active == True` para o provider. Features internas não têm credencial externa.

2. **Execução assume credenciais** (`tool_executor.py:336-424`): o executor busca, decripta, verifica expiração e faz refresh de credenciais em toda execução. Um "agente" sem credenciais precisaria de branches especiais nesse pipeline de 90 linhas.

3. **Catálogo de integrações** (`integrations.py`, `registry.py`): o `AgentRegistry` alimenta o catálogo público de integrações no frontend — com `auth_type`, `category`, `instructions`, `docs_url`. Se features internas entrarem no mesmo registry, o frontend pode listá-las como integrações conectáveis.

4. **Fluxo de connect/OAuth** (`connect.py`): o flow de `/connect/{token}` assume que todo item do registry é um provider externo que precisa de configuração (OAuth ou API key). Features internas passando por esse flow criam confusão.

5. **Prompt building** (`builder.py:62-88`): o builder monta seções "Integrações Ativas" e "Serviços Disponíveis (requerem configuração)" percorrendo o registry. Features internas aparecendo aí confundem o modelo mental do LLM — e hoje o prompt afirma explicitamente que o sistema "não pode agendar lembretes ou enviar notificações proativas" (`agent_system.yaml:141`).

### Alternativas avaliadas

#### A. Feature como BaseAgent (refatorar a hierarquia)

Dividir `BaseAgent` em `ToolProvider` → `IntegrationAgent` + `SystemAgent`.

| Pros | Contras |
|------|---------|
| Modelo unificado | Toca **todos** os 10 agentes existentes |
| Gating plugável | Muda herança de classes em produção |
| Padrão único para tools | Precisa bifurcar ToolExecutor (com/sem credenciais) |
| | Precisa separar registry (integrações vs features) para não poluir catálogo |
| | Precisa ajustar builder para não misturar integrações com features no prompt |
| | **Bloqueante**: refatoração é pré-requisito para começar alertas |

**Risco real**: blast radius alto (registry → prompt → connect → tool_executor → 10 agentes → 28 arquivos de teste). Benefício concreto: apenas consistência de interface.

#### B. Feature como módulo independente (sem tocar BaseAgent)

Tools de alertas registradas diretamente no `QueryOrchestrator`, sem passar pelo `AgentRegistry`. Execução via path separado no `ToolExecutor`.

| Pros | Contras |
|------|---------|
| Zero risco para agentes existentes | Dois mecanismos de registro de tools |
| Implementação começa imediatamente | Sem interface unificada entre features e integrações |
| Gating por plano (não por credencial) | Cada nova feature precisa do mesmo wiring manual |
| Pipeline de credenciais intocado | |
| Catálogo, connect e prompt não são afetados | |

**Risco real**: baixo. O único custo é que a segunda feature interna precisará do mesmo padrão de registro — mas quando ela existir, os dois casos concretos guiarão a abstração.

#### C. Feature como camada paralela (preparar terreno sem refatorar)

Criar `SystemFeature` como abstração leve ao lado de `BaseAgent`, com seu próprio registry e path de execução. Não toca `BaseAgent`.

| Pros | Contras |
|------|---------|
| Abstração própria para features internas | Abstração sobre 1 caso concreto (prematura) |
| Não polui o ecossistema de agentes | Mais código de infra antes de entregar valor |
| Interface pode evoluir sem afetar integrações | Risco de adivinhar a interface errada |

### Decisão: Opção B agora, Opção C quando houver 2+ features internas

**Não refatoramos `BaseAgent`.** O risco de regressão nos 10 agentes existentes e nos 5 pontos de acoplamento não se justifica para entregar alertas.

**Implementação imediata (Fase 1 de alertas):**

```python
# query_orchestrator.py → _get_available_tools()
# Adição no final, sem tocar no fluxo existente:

if workspace_has_alerts_enabled(workspace):
    from app.alerts.tools import get_alert_tools
    tools.extend(get_alert_tools())
```

```python
# tool_executor.py → _execute_single()
# Check antes do fluxo de credenciais, MAS após ActionGuard:

# 3. ActionGuard — enforcement de side-effects (BLOCK, LIMIT, side-effect confirm)
#    Tools de alertas (create, update, delete) DEVEM passar pelo guard.
#    Não podem ser registradas como _INTERNAL_TOOLS (que bypassa o guard).

if provider_name in INTERNAL_FEATURES:
    # Guard já foi aplicado acima — executa sem precisar de credenciais externas
    return await self._execute_internal(provider_name, action_name, params)
# ... fluxo existente de credenciais continua intocado
```

**Nota de segurança**: tools de alertas NÃO devem usar o path de `_INTERNAL_TOOLS` existente (que executa antes do ActionGuard, linha 284 do `tool_executor.py`). Em vez disso, usam o path `INTERNAL_FEATURES` que entra após o guard (step 3) mas antes da busca de credenciais (step 4). Isso garante que `create_alert`, `update_alert` e `delete_alert` passem por side-effect confirmation antes de criar jobs recorrentes.

**Estrutura de arquivos:**

```
app/alerts/
  ├── tools.py           → get_alert_tools() — retorna tools no mesmo JSON Schema format
  ├── executor.py        → execute_alert_action(action, params, db) — CRUD no Postgres
  ├── scheduler.py       → AlertSchedulerService — background loop (lifespan)
  ├── preflight.py       → Pre-flight registry e funções (Fase 2)
  ├── webhook_handler.py → Endpoints de webhook de pagamento (Fase 3)
  └── models.py          → ScheduledAlert, AlertExecution
```

**Critério de migração para Opção C:** quando existir a segunda feature interna (feedback, relatórios agendados, etc.), extrair `SystemFeature` como abstração com base nos dois casos concretos. Até lá, a Opção B entrega o mesmo resultado com menos risco.

**Prompt**: atualizar `agent_system.yaml` para remover a restrição "não pode agendar lembretes" e adicionar seção de alertas no builder — separada de "Integrações Ativas".

---

## 6. Referência: OpenClaw

### Como funciona

O OpenClaw implementa scheduled jobs via `CronJob` (`src/cron/`):
- **Schedule types**: `at` (one-shot), `every` (interval), `cron` (expressão cron + timezone). Usa lib `croner` para parsing.
- **Payload**: `agentTurn` (injeta prompt no agente em sessão isolada `cron:<jobId>`) ou `systemEvent` (enqueue na sessão principal).
- **Delivery**: `announce` (posta no canal), `webhook` (POST para URL), `none` (interno).
- **Persistência**: JSON (não DB relacional). Timer loop de 60s rearmado para o próximo `nextRunAtMs`.
- **Backoff**: exponencial em erros (30s → 1m → 5m → 15m → 60m). Auto-disables não implementado (jobs com erro continuam retentando).

### Abordagem para alertas condicionais

**O LLM é sempre chamado para `agentTurn` cron jobs.** Não existe pre-flight de coleta de dados em código puro.

A filtragem funciona via convenção de output:
1. LLM recebe o prompt do job (ex: "verifique cobranças vencidas")
2. LLM executa tools, coleta dados, avalia
3. Se nada relevante: responde com token `HEARTBEAT_OK`
4. Delivery layer em `heartbeat-runner.ts` detecta o token e **não entrega**
5. Se há conteúdo real: delivery layer envia via `announce`

Os pre-flight checks existentes em `heartbeat-runner.ts` são operacionais (heartbeat desabilitado, quiet hours, requests em voo, `HEARTBEAT.md` vazio, plugin não pronto) — **nenhum coleta dados de APIs externas**.

Para eventos externos, OpenClaw usa `reason: "exec-event"` ou `reason: "hook:*"` que disparam o heartbeat diretamente (ex: webhook do Gmail) — mas não há um mecanismo genérico de "webhook de pagamento → lookup de alertas → trigger seletivo".

### Comparação com StackPilot

| Aspecto | OpenClaw | StackPilot (este design) |
|---------|----------|--------------------------|
| Pre-flight sem LLM | Não existe. LLM sempre chamado | Fase 2: pre-flight em código via `preflight_datasource` |
| Filtragem condicional | LLM retorna HEARTBEAT_OK → skip delivery | Fase 2: pre-flight avalia antes do LLM (zero custo LLM) |
| Webhook event-driven | `exec-event`/`hook:*` → acorda heartbeat | Fase 3: webhook handler → DB lookup → trigger seletivo |
| Persistência | JSON | Postgres (locking distribuído, queries complexas) |
| Backoff/suspend | Backoff exponencial, sem auto-suspend | Backoff + auto-suspend após 5 erros |
| Delivery | `announce`/`webhook`/`none` | WhatsApp adapter com botão interativo |

**Decisão**: StackPilot diverge do OpenClaw nos pontos 1-3 (pre-flight em código, evento → lookup, webhook handler). A abordagem do OpenClaw (LLM sempre) é mais simples mas não escala em custo para polling a cada 2h × 1000 workspaces.

---

## 7. Riscos e Mitigações

| Risco | Impacto | Fase | Mitigação |
|-------|---------|------|-----------|
| Custo de LLM escala com jobs × frequência | Alto | 1-2 | Fase 1: custo fixo e previsível (1 LLM/disparo, freq típica 1-2x/dia). Fase 2: pre-flight em código puro skip sem LLM; modelo mais barato (Haiku) para formatação |
| Janela 24h expira silenciosamente | Médio | 1-3 | Log de `skipped_window`; ao reativar, informar quantos alertas foram perdidos |
| LLM gera conteúdo irrelevante ou errado | Médio | 1-3 | Prompts bem estruturados; dados pré-coletados como contexto; monitoramento de qualidade |
| Scheduler morre com o processo | Alto | 1-2 | APScheduler 4 + Postgres persiste jobs; next_run_at recalculado no startup; missed jobs executados se atraso < 1h, skip se > 1h |
| Jobs falham repetidamente (integração desinstalada, API fora) | Médio | 1-3 | Auto-suspend após 5 erros consecutivos; notifica usuário na próxima interação |
| Dispatch duplicado (restart, race condition) | Médio | 1-3 | Idempotência atômica via UNIQUE constraint em alert_executions |
| Rate limit de APIs externas (Asaas etc.) | Médio | 2-3 | Staggering de execuções; cache de dados recentes; batching de queries por workspace |
| Usuário cria alerta ambíguo ou impossível | Baixo | 1-3 | LLM valida e confirma antes de criar; limites claros no prompt da tool |
| Spam — muitos alertas irritam o usuário | Médio | 1-3 | Limite por plano (`max_alerts`); frequência mínima enforced; botão de desativar em cada mensagem |
| LLM classifica alert_kind errado na criação | Médio | 2-3 | Prompt engineering com exemplos claros; LLM pergunta ao usuário se não tiver certeza; validação server-side dos campos obrigatórios por tipo |
| Volume de webhooks de provedores de pagamento | Médio | 3 | Filtrar eventos na inscrição do webhook (ex: só PAYMENT_RECEIVED, PAYMENT_OVERDUE); handler leve faz DB lookup antes de qualquer lógica custosa; rate limiter no endpoint |
| Segurança do webhook receiver | Alto | 3 | Validação de signature/authToken por provedor (cada um tem seu mecanismo); reject se assinatura inválida; log de tentativas |
| Provedor muda formato do webhook | Baixo | 3 | Adapter por provedor (Asaas, MercadoPago, PagSeguro) com parsing isolado; testes de integração com payloads reais |
| Registro de webhook no provedor falha | Médio | 3 | Retry na instalação da integração; fallback para polling se registro não possível; status visível ao usuário |
| Regressão nos agentes existentes ao integrar tools de alertas | Alto | 1 | **Decisão (seção 5)**: tools de alertas registradas como módulo independente, sem tocar BaseAgent, AgentRegistry, pipeline de credenciais ou catálogo de integrações. Path separado (`INTERNAL_FEATURES`) no ToolExecutor |

---

## 8. Estratégia de Testes

Organizada por fase. Cada fase herda os testes das anteriores.

### Fase 1 — Alertas Incondicionais

**Unitários** (pytest + freezegun + SQLite in-memory):
- **Cálculo de next_run_at**: dado cron expr + timezone + last_run_at → próxima execução correta (incluindo jitter)
- **Pre-checks**: janela 24h via `is_within_session_window()`, plano (com/sem alertas), idle (recente/antigo), quiet hours
- **Idempotência**: INSERT duplicado em alert_executions → silenciosamente ignorado
- **Misfire**: atraso < 1h → executa; atraso > 1h → skip com `skipped_misfire`
- **Backoff**: consecutive_errors → delay correto
- **Auto-suspend**: 5 erros → enabled=false, status="suspended"
- **Delivery por adapter**: Meta/360dialog → botão interativo; Twilio → keyword text

**Integração**:
- **Fluxo completo**: criar alerta incondicional → scheduler dispara → LLM executa → mensagem entregue (mock do adapter)
- **Janela expirada**: alerta due + janela fechada → status `skipped_window`
- **Conversa ativa**: alerta due + interação recente → adiamento
- **CRUD via conversa**: usuário cria/lista/edita/deleta alertas via linguagem natural

**Evals (LLM)**:
- **Qualidade do briefing**: dado snapshot de dados financeiros, o LLM gera resumo útil e correto?
- **Detecção de intent**: "me manda resumo todo dia" → create_alert com alert_kind=unconditional
- **Intent de delete**: "para de me mandar resumo" → delete_alert

### Fase 2 — Alertas Condicionais por Polling

**Unitários**:
- **Pre-flight datasource dispatch**: dado `preflight_datasource="asaas_balance"` → chama função correta
- **Hash comparison**: hash igual ao `last_preflight_hash` → skip sem LLM
- **Hash diferente**: hash novo → atualiza last_preflight_hash, prossegue para avaliação de condição
- **Avaliação de condição**: `preflight_params={"threshold": 1000, "operator": "lt"}` + saldo 1500 → skip; saldo 800 → prossegue
- **Edge triggering**: condição atendida + last_condition_met=false → dispara; condição atendida + last_condition_met=true → skip (sem spam)
- **Edge reset**: condição não atendida → last_condition_met=false (pronto para disparar novamente se condição voltar)
- **Sumarização de pre-flight**: 200 cobranças → truncado para "Total: 200, Valor: R$45k, Top 5: [...]" antes do LLM
- **LLM classificação na criação**: alert_kind + preflight_datasource + preflight_params extraídos corretamente

**Integração**:
- **Fluxo polling com skip**: alerta conditional_poll due → pre-flight chama API mock → sem mudança → `skipped_no_data`
- **Fluxo polling com delivery**: alerta conditional_poll due → pre-flight chama API mock → condição atendida → LLM formata → delivery

**Evals (LLM)**:
- **Classificação de alert_kind**: "me avisa se saldo < 1000" → `conditional_poll` com datasource correto
- **Classificação ambígua**: "me avisa sobre cobranças" → LLM pergunta se é briefing diário (unconditional) ou alerta de vencimento (conditional)

### Fase 3 — Alertas Condicionais por Evento

**Unitários**:
- **Webhook handler**: identifica workspace via token no payload → retorna workspace_id correto
- **Alert lookup**: dado evento `PAYMENT_RECEIVED` + `payment_id=pay_abc` → encontra alerta com `event_filter` match
- **Sem match**: evento chega mas nenhum alerta casa → 200 OK, zero LLM
- **One-shot**: após delivery bem-sucedido → `enabled=false` automaticamente
- **Validação de signature**: payload com authToken válido → aceita; inválido → rejeita com 401

**Integração**:
- **Fluxo evento → delivery**: POST simulado em `/webhooks/payment/asaas` com `PAYMENT_RECEIVED` → lookup → LLM → delivery (mock adapter)
- **Fluxo evento sem match**: POST simulado → lookup → nenhum alerta → 200 OK, nenhuma chamada LLM
- **Registro de webhook**: ao instalar integração Asaas → chama API Asaas para registrar webhook URL

**Evals (LLM)**:
- **Classificação event vs poll**: "me avisa quando João pagar" → `conditional_event` (one-shot); "me avisa toda vez que alguém pagar" → `conditional_poll`

### Load (todas as fases)
- Simular 1000 jobs due simultâneos → scheduler processa em tempo aceitável (<5min)?
- Simular 500 webhooks simultâneos → handler processa sem timeout?
- Monitorar uso de memória e conexões DB durante spike

---

## 9. Fases de Implementação

As fases são orientadas por **tipo de alerta**, não por camada de infra. Cada fase entrega valor end-to-end (da criação à delivery). O schema é criado completo na Fase 1 (campos de Fases 2/3 como nullable) para evitar migrations disruptivas.

### Fase 1 — Alertas Incondicionais (cron → sempre entrega)

**Entrega**: o usuário pode criar alertas via conversa que disparam no horário agendado e sempre entregam uma mensagem.

**Escopo**:

1. **Modelo de dados**: tabelas `scheduled_alerts` + `alert_executions` + migration Alembic. Schema completo incluindo campos nullable de Fases 2/3 (`preflight_*`, `event_*`, `one_shot`).
2. **Scheduler**: APScheduler 4 com PostgreSQL datastore + Redis event broker, integrado ao FastAPI lifespan. Job master a cada 60s, concurrency pool=5, jitter 0-60s.
3. **Job runner**: pre-checks (janela 24h, plano, idle, quiet hours) + idempotência atômica. Para `alert_kind=unconditional`, pula pre-flight e vai direto ao LLM.
4. **Execução**: resolução de workspace context via `_get_workspace_user()`. LLM (QueryOrchestrator) recebe prompt do alerta, coleta dados via tools, formata mensagem.
5. **Delivery**: `get_adapter_for_channel(channel)` → `adapter.send_message()`. Botão "Continuar recebendo" (Meta/360dialog) ou keyword text (Twilio). Logging em `alert_executions`.
6. **CRUD via conversa**: tools de alertas registradas como módulo independente em `app/alerts/tools.py` (conforme decisão da seção 5 — sem tocar BaseAgent ou AgentRegistry). Injetadas no QueryOrchestrator via `_get_available_tools()`, gated por plano. Execução via path `INTERNAL_FEATURES` no ToolExecutor. Tools: `create_alert`, `list_alerts`, `update_alert`, `delete_alert`. Confirmação antes de criar. Multi-turn via history.
7. **Briefing sugerido**: prompt pré-definido com `is_system=true`, `created_by="system"`. Sugestão no onboarding ou após N interações.
8. **Gating**: `max_alerts` no `PLAN_LIMITS` (FREE=0, PRO=5, BUSINESS=ilimitado).
9. **Operacional**: misfire (<1h executa, >1h skip), backoff exponencial (5min → 30min → 2h → 6h → 12h), auto-suspend se `consecutive_errors >= 5` E `first_error_at > 24h atrás`. Retention policy: purga de `alert_executions` com mais de 30 dias.

**Exemplos de uso**:
- "Me manda um resumo das cobranças todo dia às 9h"
- "Envie o saldo da conta às 11h de segunda a sexta"
- "Me manda a agenda do dia às 7h30"

---

### Fase 2 — Alertas Condicionais por Polling (cron + pre-flight em código)

**Entrega**: o usuário pode criar alertas com condição. O sistema monitora periodicamente e só entrega quando a condição é atendida — sem custo de LLM nas verificações negativas.

**Escopo**:

1. **Classificação na criação**: LLM detecta que o pedido é condicional, extrai `preflight_datasource` + `preflight_params` e salva no alerta. Prompt engineering na tool description com exemplos de classificação.
2. **Pre-flight registry**: mapeamento `preflight_datasource → função` (ex: `"asaas_balance"` → `get_balance()`, `"asaas_overdue"` → `list_overdue()`). Registro extensível para novos datasources.
3. **Pre-flight execution** (código puro, sem LLM):
   a. Chama a função mapeada pelo `preflight_datasource`
   b. Computa hash do resultado
   c. Se hash == `last_preflight_hash` → `skipped_no_data`, fim
   d. Avalia condição via `preflight_params` (operadores: `lt`, `gt`, `eq`, `gte`, `lte`, `count_gt`, etc.)
   e. Se condição não atendida → `skipped_no_data`, fim
   f. Se condição atendida → passa dados ao LLM para formatação
4. **Datasources iniciais**: `asaas_balance`, `asaas_overdue`, `asaas_received_today`, `mercadopago_balance`, `pagseguro_balance` (expandir conforme demanda).
5. **Testes**: unitários para hash comparison, avaliação de condição, dispatch de datasource. Evals para classificação de alert_kind pelo LLM.

**Exemplos de uso**:
- "Me avise se o saldo cair abaixo de R$1.000"
- "Alerta se tiver mais de 5 cobranças vencidas"
- "Me avise quando receber mais de R$10.000 no dia"

---

### Fase 3 — Alertas Condicionais por Evento (webhook → trigger instantâneo)

**Entrega**: o usuário pode criar alertas que disparam instantaneamente quando um evento externo acontece (ex: pagamento recebido), sem polling.

**Escopo**:

1. **Webhook receiver endpoints**:
   - `POST /api/v1/webhooks/payment/asaas`
   - `POST /api/v1/webhooks/payment/mercadopago`
   - `POST /api/v1/webhooks/payment/pagseguro`
   - Separados dos webhooks de comunicação (WhatsApp) que já existem em `/api/v1/webhooks/channel/`.

2. **Webhook handler** (leve, sem LLM no caminho crítico):
   a. Valida signature/authToken do provedor (cada um tem seu mecanismo)
   b. **Identifica workspace** (mecanismo explícito para multi-tenant):
      - **Opção preferida**: URL path-based com token único por workspace: `POST /api/v1/webhooks/payment/asaas/{workspace_webhook_token}`. O `workspace_webhook_token` é gerado na instalação da integração e armazenado em `APICredential.webhook_token` (novo campo). Lookup: `APICredential.webhook_token == path_param`. Vantagem: não depende de parsing do payload do provedor; funciona com qualquer provedor independente do formato.
      - **Fallback**: se o provedor não permite configurar URL customizada por cliente, usa header/payload matching: extrai `authToken` ou `accessToken` do payload e faz lookup em `APICredential` por `(provider, decrypted_token)`. Mais frágil — depende do formato do payload.
   c. Busca alertas: `SELECT * FROM scheduled_alerts WHERE workspace_id=X AND alert_kind='conditional_event' AND event_source='asaas' AND enabled=true`
   d. Para cada alerta encontrado: avalia `event_filter` contra o payload do evento (match de `event_type` + campos opcionais como `payment_id`)
   e. Se match → acorda execução (LLM + delivery, via mesma pipeline da Fase 1)
   f. Se nenhum match → 200 OK, descarta. Zero custo LLM.

3. **Registro de webhook no provedor**:
   - Automático na instalação da integração (ex: ao salvar APICredential do Asaas, chama `POST /api/v1/webhook` do Asaas para registrar a URL)
   - Filtra eventos na inscrição: só eventos relevantes (ex: `PAYMENT_RECEIVED`, `PAYMENT_OVERDUE`, `PAYMENT_CONFIRMED`)
   - Se registro falhar: retry + fallback (alertas desse provedor operam em modo polling como Fase 2)

4. **One-shot alerts**: `one_shot=true` → auto-desativa após primeira entrega (ex: "me avise quando cobrança X for paga" — dispara uma vez e acabou).

5. **Classificação na criação**: LLM detecta que o pedido é event-driven (evento específico e pontual vs monitoramento contínuo), extrai `event_source` + `event_filter` + `one_shot`.

6. **Segurança**: validação de signature obrigatória por provedor; rate limiter no endpoint; log de tentativas inválidas.

**Exemplos de uso**:
- "Me avise quando a cobrança do João Silva for paga"
- "Quero saber quando o pagamento #12345 for confirmado"
- "Me notifica se alguma cobrança for estornada"

---

### Otimizações futuras (quando volume justificar)

Não são uma fase — são melhorias incrementais aplicáveis a qualquer fase:

- **Modelo mais barato (Haiku)** para formatação de briefings (Fase 1)
- **Frequência adaptativa** para polling: backoff se condição não muda por N ciclos (Fase 2)
- **Fallback por email** quando janela 24h expira (todas as fases)
- **Template messages** da Meta para alertas de severidade crítica (todas as fases)
- **Webhooks adicionais**: Google Calendar push notifications, outros provedores (Fase 3)
- **Gating avançado por custo**: `max_alerts` por plano é suficiente para MVP (combinado com frequência mínima de 1-2h), mas em escala precisa limitar: execuções por workspace/período, budget de tokens LLM por workspace/mês, e frequência mínima diferenciada por plano. 5 alertas a cada 5min vs 5 alertas diários são cargas completamente diferentes.

---

## 10. Bugs Encontrados Durante o Design

- **`_send_delayed_feedback` em `owner_handler.py:597`**: chama `get_adapter_for_channel(owner_channel, db)` mas a função aceita 1 argumento. Crasharia em runtime. Corrigir: remover `db`.
- **Timezone hardcoded**: `google_calendar.py` (linhas 690, 691, 763, 767) e `connect.py:423` usam `"America/Sao_Paulo"` hardcoded em vez de ler `workspace.timezone`. Não bloqueia alertas mas deve ser corrigido em paralelo.

---

## 11. Métricas de Sucesso

- **Adoção**: % de workspaces com >=1 alerta ativo
- **Retention do loop**: taxa de click em "Continuar recebendo"
- **Engajamento pós-alerta**: % de alertas que geram interação subsequente
- **Custo por alerta**: LLM cost / alertas entregues
- **Confiabilidade**: % de alertas entregues vs scheduled (excluindo skips legítimos)
- **Eficiência do pre-flight**: % de execuções resolvidas sem LLM (skipped_no_data)
- **Saúde dos jobs**: % de alertas em estado suspended (indica integrações quebradas)
