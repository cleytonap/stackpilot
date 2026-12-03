# StackPilot — Arquitetura Técnica

**Última atualização:** Fev 2026
**Versão:** 2.0 — Sistema em produção

---

## Visão Geral

StackPilot é uma plataforma de atendimento multicanal potencializada por IA. Permite que PMEs configurem um assistente inteligente que atende clientes via WhatsApp (e futuros canais), com acesso a dados reais do negócio via integrações (Asaas, Google Calendar, MercadoPago, etc.).

**Proposta de valor:**
> "Seus clientes conversam no WhatsApp. Sua IA responde com dados reais do seu negócio."

**Modelo de negócio:** BYOP (Bring Your Own Provider) — o cliente usa sua própria conta no provedor de WhatsApp. O StackPilot fornece a camada de IA, integrações e orquestração.

---

## Stack Tecnológico

| Camada | Tecnologia |
|--------|-----------|
| **Backend** | FastAPI (Python) + SQLAlchemy |
| **Banco de dados** | PostgreSQL (dados persistentes) + Redis (cache/filas) |
| **LLM** | Claude (Anthropic) — padrão; suporte a OpenAI e Gemini |
| **Criptografia** | AES-256-GCM via Fernet (credenciais em repouso) |
| **Frontend** | Next.js 14+ (App Router), shadcn/ui, TailwindCSS |
| **Infra** | Docker + Nginx |
| **Filas** | Redis + Celery (processamento assíncrono de mensagens) |

---

## Diagrama de Componentes

```
┌─────────────────────────────────────────────────────────────────┐
│                        Canais de Entrada                         │
│         WhatsApp (360dialog / Twilio / Meta Cloud API)           │
│                    Chat Web (Frontend Next.js)                   │
└─────────────────────────────┬───────────────────────────────────┘
                              │ Webhook / REST + SSE
┌─────────────────────────────┴───────────────────────────────────┐
│                     API Gateway (FastAPI)                        │
│  endpoints: chat_stream, webhooks, credentials, workspace, ...   │
└──────┬──────────────────────┬──────────────────────┬────────────┘
       │                      │                      │
       ▼                      ▼                      ▼
┌─────────────┐   ┌───────────────────┐   ┌──────────────────────┐
│  Channels   │   │  QueryOrchestrator │   │   Eval Engine        │
│  Layer      │   │  (único AI brain)  │   │   (testes E2E)       │
│             │   │                   │   │                      │
│ - Conversa- │   │  ┌─────────────┐  │   │ - EvalRunner         │
│   tionMgr   │──►│  │ AgenticLoop │  │   │ - FixtureManager     │
│ - ActionG.  │   │  │ (multi-turn)│  │   │ - AssertionEngine    │
│ - WhatsApp  │   │  └──────┬──────┘  │   │ - LLMJudge           │
│   adapters  │   │         │         │   └──────────────────────┘
└─────────────┘   │  ┌──────▼──────┐  │
                  │  │ToolExecutor │  │
                  │  │ + ActionGrd │  │
                  │  └──────┬──────┘  │
                  └─────────│─────────┘
                            │
              ┌─────────────┴─────────────┐
              │       LLM Providers        │
              │  Claude / OpenAI / Gemini  │
              └─────────────┬─────────────┘
                            │
              ┌─────────────┴─────────────┐
              │       Agent Registry       │
              │  asaas │ google_calendar   │
              │  email │ mercadopago │ ... │
              └─────────────┬─────────────┘
                            │
              ┌─────────────┴─────────────┐
              │       APIs Externas        │
              │  Asaas API / Google / ...  │
              └───────────────────────────┘
```

---

## Módulos Principais

### 1. `app/orchestrator/` — Núcleo de IA

O único "cérebro" do sistema. Toda query de qualquer canal passa por aqui.

| Arquivo | Responsabilidade |
|---------|-----------------|
| `query_orchestrator.py` | Ponto de entrada. Monta contexto (messages, tools) e delega para AgenticLoop |
| `agentic_loop.py` | Loop multi-turn de tool calling (até `max_rounds=5`). Permite chamadas sequenciais de tools |
| `tool_executor.py` | Executa batch de tool calls com tracking de proveniência e `SessionContext` |
| `execution_tracker.py` | Feedback em tempo real via SSE (status das etapas) |
| `verified_response.py` | Estrutura de resposta final com metadados de proveniência e confiança |

**Fluxo típico:**
```
Query → QueryOrchestrator → AgenticLoop → [LLM ↔ ToolExecutor]* → VerifiedResponse
```

Para detalhes: [backend_flow.md](backend_flow.md) | [agentic_loop_design.md](agentic_loop_design.md)

---

### 2. `app/agents/` — Integrações com APIs Externas

Cada agente encapsula toda a lógica de uma API. São auto-contidos e plugáveis.

| Agente | API | Categoria |
|--------|-----|-----------|
| `asaas.py` | Asaas (produção) | Cobranças, clientes, pagamentos |
| `asaas_sandbox.py` | Asaas (sandbox) | Mesmo que acima, ambiente de teste |
| `google_calendar.py` | Google Calendar | Agenda, eventos (OAuth) |
| `mercadopago.py` | MercadoPago | Pagamentos, Pix |
| `pagseguro.py` | PagSeguro | Pagamentos |
| `rdstation_crm.py` | RD Station CRM | Leads, oportunidades |
| `rdstation_marketing.py` | RD Station Marketing | Contatos, email marketing |
| `email.py` | Email (SMTP/SendGrid) | Envio de emails |
| `slack.py` | Slack | Mensagens, canais |

**Interface padrão (`BaseAgent`):**
- `get_capabilities()` — descreve ações disponíveis com parâmetros e categoria de segurança
- `execute_action(action, params, credentials)` → `AgentResponse`
- `to_tools()` — converte capabilities em JSON Schema neutro para qualquer LLM
- `get_action_category(action_name)` → `ActionCategory` (READ/CREATE/MODIFY/DELETE)
- `validate_credentials(credentials)` → `bool`

Para detalhes: [API_AGENTS_ARCHITECTURE.md](API_AGENTS_ARCHITECTURE.md)

---

### 3. `app/channels/` — Canais de Atendimento

Camada que gerencia a comunicação multicanal.

| Arquivo | Responsabilidade |
|---------|-----------------|
| `base.py` | Interface base para adapters de canal |
| `conversation_manager.py` | Sessões de conversa, histórico de contexto, identificação de contato |
| `action_guard.py` | Segurança: decide se ação pode ser executada (AUTO/CONFIRM/BLOCK/LIMIT_EXCEEDED) |
| `onboarding_service.py` | Fluxo de onboarding de workspace |
| `whatsapp/dialog360.py` | Adapter para 360dialog |
| `whatsapp/twilio_adapter.py` | Adapter para Twilio |
| `whatsapp/meta_cloud.py` | Adapter para Meta Cloud API |

**ActionGuard — Classificação de ações:**

| Categoria | Exemplos | Comportamento padrão |
|-----------|----------|---------------------|
| READ | `list_payments`, `get_balance` | Sempre permitido (AUTO) |
| CREATE | `create_payment`, `create_event` | Requer confirmação ou limite |
| MODIFY | `update_payment` | Requer confirmação |
| DELETE | `cancel_subscription` | Bloqueado por padrão |

---

### 4. `app/prompts/` — Sistema de Prompts

Ponto único de construção do system prompt para todos os canais.

| Arquivo | Responsabilidade |
|---------|-----------------|
| `builder.py` | `build_system_prompt()` — entrada única para todos os canais |
| `registry.py` | Catálogo dinâmico de agentes para o prompt |
| `models.py` | Estruturas de dados do sistema de prompts |

**Composição do system prompt:**
1. Persona (`SOUL.md` — vive em `app/prompts/SOUL.md`)
2. Catálogo de agentes disponíveis (gerado dinamicamente do `AgentRegistry`)
3. Configurações do workspace (`ai_config` — prompt customizado, políticas de ação)
4. Contexto de conversa (canal, contato, histórico)

O arquivo `app/prompts/SOUL.md` define apenas persona e valores. Nunca contém lógica de negócio.

---

### 5. `app/llm/` — Provedores de LLM

Abstração provider-agnóstica.

| Arquivo | Provider |
|---------|----------|
| `claude_provider.py` | Anthropic Claude (padrão) |
| `openai_provider.py` | OpenAI GPT |
| `gemini_provider.py` | Google Gemini |
| `factory.py` | `LLMFactory.create_from_config()` |
| `base.py` | `BaseLLMProvider` + `format_tools()` (converte JSON Schema neutro → wire format do provider) |

---

### 6. `app/verification/` — Proveniência e Confiança

| Arquivo | Responsabilidade |
|---------|-----------------|
| `data_provenance.py` | Rastreia origem de cada dado na resposta (`API_RESPONSE`, `LLM_INFERENCE`, `CACHED`, etc.) |
| `response_verifier.py` | Valida e enriquece a resposta com badges de confiança |

---

### 7. `app/eval_engine/` — Sistema de Avaliação

Testes E2E automatizados com LLM e APIs reais (modo sandbox).

Componentes: `EvalRunner`, `FixtureManager`, `AssertionEngine`, `LLMJudge`, `MockOrchestrator`.

Para detalhes: [eval_flow.md](eval_flow.md)

---

## Modelo de Dados (Principais Tabelas)

```sql
users (id, email, password_hash, created_at, subscription_tier)

workspaces (id, owner_id, name, created_at)

workspace_members (id, workspace_id, user_id, role)  -- OWNER/MEMBER

api_credentials (id, workspace_id, provider, credentials_encrypted, is_active)
-- credentials_encrypted: AES-256-GCM, chave única por workspace

ai_config (id, workspace_id, system_prompt, action_policies JSONB, limits JSONB)

channels (id, workspace_id, type, provider, config JSONB, is_active)
-- type: whatsapp | instagram | telegram
-- provider: dialog360 | twilio | meta_cloud

conversations (id, workspace_id, channel_id, contact_id, status, created_at)

contacts (id, workspace_id, phone, name, external_id)

chat_messages (id, conversation_id, role, content, metadata JSONB, created_at)

knowledge_base (id, workspace_id, name, file_path, status, extracted_text)
knowledge_chunks (id, document_id, content, chunk_index, page_number)
```

---

## Segurança

### Credenciais
- **Em repouso:** AES-256-GCM (Fernet), chave única por workspace
- **Em trânsito:** TLS 1.3
- **Acesso:** `ToolExecutor` resolve credenciais do workspace no momento da execução

### Autenticação de Usuários
- JWT short-lived (15min) + Refresh token em httpOnly cookie
- Rate limiting por endpoint (`app/core/rate_limiter.py`)

### ActionGuard
- Toda ação de agente passa pelo `ActionGuard` antes de ser executada
- Políticas configuráveis por workspace via `ai_config.action_policies`

---

## Configuração por Workspace

Cada workspace configura seu assistente independentemente:

```python
{
    "system_prompt": "Você é assistente da Pousada Sol...",
    "action_policies": {
        "asaas_list_payments": "auto",      # READ — sempre executa
        "asaas_create_payment": "confirm",  # CREATE — pede confirmação
        "asaas_cancel_payment": "blocked"   # DELETE — bloqueado
    },
    "limits": {
        "max_payment_amount": 1000.00,
        "daily_actions_limit": 50
    }
}
```

---

## Documentos de Referência

| Documento | Conteúdo |
|-----------|----------|
| [backend_flow.md](backend_flow.md) | Fluxo completo de uma requisição (sequence diagram) |
| [agentic_loop_design.md](agentic_loop_design.md) | Design doc do AgenticLoop — análise de alternativas e decisão |
| [eval_flow.md](eval_flow.md) | Arquitetura do sistema de evals |
| [API_AGENTS_ARCHITECTURE.md](API_AGENTS_ARCHITECTURE.md) | Interface detalhada dos agentes e como criar novos |
