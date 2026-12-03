# Design: Sistema de Auditoria por Traces (QueryTrace)

**Status:** Implementado
**Contexto:** Usuário real testou integração MercadoPago e a IA alucionou — inventou nomes de clientes e valores. O sistema anterior de auditoria (tool calls individuais em `usage_logs`) não permitia ver o fluxo completo de uma interação para identificar a origem do problema.

---

## Problema

O sistema anterior logava apenas **tool calls individuais** (`usage_type=AGENT_ACTION` em `usage_logs`). O admin conseguia ver que a tool `mercadopago_search_payments` foi chamada, mas:

1. Não via **o que o usuário perguntou** (contexto completo)
2. Não via **o que a API retornou de verdade** (dados raw)
3. Não via **o que o LLM fabricou** na resposta final
4. Não conseguia comparar API response vs LLM response para detectar alucinações
5. Não tinha visão de **sessão** (todas as queries de uma conversa)

---

## Decisões de Arquitetura

### 1. Uma tabela nova (`query_traces`), não reutilizar `usage_logs`

**Alternativa descartada:** Enriquecer `usage_logs` com campos de trace.

**Decisão:** Tabela separada `query_traces` porque o modelo mental é diferente:
- `usage_logs` = eventos individuais (uma tool call, um login, uma chamada LLM) → billing/analytics
- `query_traces` = fluxo completo de uma query do usuário → debugging/auditoria

Misturar criaria uma tabela com muitos NULLs e queries confusas. Cada `query_trace` pode gerar 0-N `usage_logs` (tool calls + 1 LLM prompt).

### 2. Trace como JSONB, não tabelas normalizadas

**Alternativa descartada:** Criar `query_trace_steps` (tabela filha com FK).

**Decisão:** O trace inteiro é um JSONB porque:
- É write-once, read-rarely (escrito no background, lido apenas pelo admin investigando)
- A estrutura de steps é variável (user_query, tool_call, assistant_response têm campos diferentes)
- Queries de leitura são sempre por trace inteiro (não precisa filtrar por step individual)
- Simplifica drasticamente o write path (um INSERT, não N inserts)

**Formato do JSONB:**
```json
[
  {"step": 1, "type": "user_query", "content": "Quem me deve mais?"},
  {"step": 2, "type": "tool_call", "round": 1, "tool_name": "mercadopago_search_payments",
   "arguments": {"status": "pending"},
   "result": {"success": true, "data": {"payments": [...]}}},
  {"step": 3, "type": "assistant_response", "content": "O cliente João te deve R$500..."}
]
```

O ponto central: o admin compara `step[1].result.data` (dados reais da API) com `step[2].content` (o que o LLM disse). Se divergirem, é alucinação.

### 3. Logging em background com sessão DB própria

**Alternativa descartada:** Inserir trace inline dentro do `_process_with_ai()` (bloquearia o webhook).

**Decisão:** O trace é salvo via `asyncio.create_task(log_trace_background(...))` após o `db.commit()` principal. A função `log_trace_background` cria sua própria `SessionLocal()`:
- Não bloqueia a resposta ao WhatsApp (a mensagem sai primeiro, trace é salvo depois)
- Se falhar, não afeta a mensagem do usuário (fire-and-forget com log de erro)
- Usa sessão DB isolada para não interferir com a transação principal

**Fluxo:**
```
_process_with_ai() → result + ChannelResponse (com _result_obj no metadata)
    ↓
process_message() → salva outbound ConversationMessage → db.commit()
    ↓
asyncio.create_task(log_trace_background(result, message_ids))
    ↓ (background, sessão DB própria)
TraceLogger.save_trace() → INSERT query_traces + INSERT usage_logs (llm_prompt)
```

### 4. `VerifiedResponse` enriquecido com metadados do LoopResult

**Decisão:** Adicionar campos de tokens/custo/rounds diretamente no dataclass `VerifiedResponse` (que já carrega trace e provenance). Isso evita que o `LoopResult` precise ser passado separadamente pelos channels.

**Campos adicionados:**
- `input_tokens`, `output_tokens`, `total_cost_usd`
- `llm_calls_count`, `rounds_executed`, `terminated_reason`
- `model`, `llm_provider`, `provider_metadata`

O `create_verified_response()` recebe esses dados do `query_orchestrator.py` que os extrai do `loop_result`.

### 5. `_result_obj` no metadata do ChannelResponse

O `_process_with_ai()` retorna o `VerifiedResponse` inteiro no `response.metadata["_result_obj"]` para que o caller (`process_message`) possa passar ao `log_trace_background`. Isso mantém `_process_with_ai` limpo — não conhece `TraceLogger`.

O `_result_obj` é removido do metadata com `.pop()` antes do background task, evitando que vaze para outros consumers.

### 6. `ai_metadata` no `ConversationMessage` (finalmente populado)

O campo `ConversationMessage.ai_metadata` (JSON) existia desde o início mas nunca foi populado. Agora recebe um dict resumido via `TraceLogger.build_ai_metadata()`:

```json
{
  "trace_id": 42,
  "model": "claude-sonnet-4-20250514",
  "tokens_used": 1500,
  "input_tokens": 1200,
  "output_tokens": 300,
  "cost_usd": 0.0045,
  "tools_called": ["mercadopago_get_balance"],
  "providers_used": ["mercadopago"],
  "confidence": 0.95,
  "processing_time_ms": 3200,
  "rounds_executed": 2,
  "terminated_reason": "natural"
}
```

Isso permite que o frontend no futuro mostre metadata por mensagem (tempo de processamento, custo, ferramentas usadas) sem precisar consultar a tabela de traces.

### 7. Endpoints antigos removidos, novos substituem

**Removidos:**
- `GET /admin/audit/tool-calls` — listava tool calls individuais da `usage_logs`
- `GET /admin/audit/status` — toggle on/off da auditoria (não faz sentido no novo modelo)
- `POST /admin/audit/toggle` — mesmo

**Novos (substituição completa):**
| Endpoint | Descrição |
|---|---|
| `GET /admin/traces` | Lista com filtros: user, conversation, channel, provider, date, search, is_failed |
| `GET /admin/traces/{id}` | Detalhe completo com trace expandido (steps com dados da API) |
| `GET /admin/traces/session/{conversation_id}` | Todos os traces de uma conversa (visão sessão) |
| `GET /admin/traces/user/{user_id}` | Todos os traces de um usuário |

**Justificativa da remoção:** O `/audit/tool-calls` mostrava dados fragmentados (uma tool call sem contexto). O `/traces` mostra o fluxo completo. A auditoria de tool calls individuais continua acontecendo via `tool_executor.py` → `usage_logs`, mas a interface admin agora usa traces. O `usage_logs` fica como backend para billing/analytics (custo por provider, tokens por dia, etc.).

---

## Complementaridade com Sistema Anterior

| Camada | Tabela | O que captura | Para quem |
|--------|--------|--------------|-----------|
| **Tool Calls** | `usage_logs` (AGENT_ACTION) | Cada chamada de API individual (args, response_preview, duração) | Billing, analytics por provider |
| **LLM Usage** | `usage_logs` (LLM_PROMPT) | Tokens e custo agregado por query (via TraceLogger) | Billing, custo mensal |
| **Query Traces** | `query_traces` | Fluxo completo: pergunta → tools → resposta LLM | Admin debugging alucinações |

Sem sobreposição. O `TraceLogger` é quem cria a entry `LLM_PROMPT` no `usage_logs` (antes isso não existia).

---

## Arquivos-chave

| Arquivo | Responsabilidade |
|---------|-----------------|
| `app/models/query_trace.py` | Modelo SQLAlchemy com JSONB trace |
| `app/services/trace_logger.py` | `TraceLogger.save_trace()` + `log_trace_background()` |
| `app/orchestrator/verified_response.py` | Dataclass com campos de tokens/custo |
| `app/orchestrator/query_orchestrator.py` | Passa dados do `LoopResult` para `VerifiedResponse` |
| `app/channels/owner/owner_handler.py` | Hook: `_result_obj` → background trace (owner bot) |
| `app/channels/conversation_manager.py` | Hook: `_result_obj` → background trace (B2B) |
| `app/api/v1/endpoints/admin.py` | Endpoints `/traces` (4 endpoints) |
| `app/schemas/admin.py` | Pydantic schemas `QueryTraceResponse`, `QueryTraceListResponse` |
| `alembic/versions/20260323_query_traces.py` | Migration |

---

## Schema da tabela `query_traces`

```
query_traces
├── id (PK, auto)
├── user_id → users.id (CASCADE)
├── contact_id → contacts.id (SET NULL)
├── channel_id → channels.id (SET NULL)
├── conversation_id → conversations.id (SET NULL)
├── user_query (Text, NOT NULL)
├── trace (JSONB, NOT NULL) ← fluxo completo
├── response_content (Text, NOT NULL)
├── model (String 100)
├── llm_provider (String 50)
├── input_tokens, output_tokens (Integer)
├── total_cost_usd (Float)
├── execution_time_ms (Integer)
├── rounds_executed, llm_calls_count (Integer)
├── terminated_reason (String 50)
├── tool_calls_made (JSONB list)
├── providers_used (JSONB list)
├── confidence_score (Float)
├── has_unverified_data (Boolean)
├── provenance_summary (JSONB)
├── is_failed, is_owner_channel (Boolean)
├── inbound_message_id → conversation_messages.id
├── outbound_message_id → conversation_messages.id
├── provider_metadata (JSONB)
└── created_at (DateTime, indexed)

Indexes:
  ix_query_traces_user_date (user_id, created_at)
  ix_query_traces_conversation (conversation_id, created_at)
  ix_query_traces_channel (channel_id, created_at)
  ix_query_traces_failed (is_failed, created_at)
```
