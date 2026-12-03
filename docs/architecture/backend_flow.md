# Backend Architecture Overview

Este documento descreve o fluxo de uma requisição no backend do **StackPilot**, desde a chegada da query do usuário até a resposta final verificada.

## Diagrama de Fluxo

```mermaid
sequenceDiagram
    participant U as Usuário (Frontend)
    participant API as Chat API (chat_stream.py)
    participant ORCH as QueryOrchestrator
    participant LOOP as AgenticLoop
    participant EXEC as ToolExecutor
    participant LLM as LLM Provider (Claude/OpenAI)
    participant AG as ActionGuard (Segurança)
    participant AGENT as Agent (Asaas/Google/etc)
    participant EXT as External API (Asaas/Google)

    U->>API: Envia Query (ex: "Liste eventos do calendário")
    API->>ORCH: process_query_verified()
    ORCH->>ORCH: _get_available_tools(user)
    ORCH->>LOOP: run(messages, tools, user)

    Note over LOOP,LLM: Agentic Loop (multi-turn tool calling)

    loop Até max_rounds ou resposta final
        LOOP->>LLM: generate(messages, tools)
        LLM-->>LOOP: Tool Call(s) ou Resposta final

        alt Se houver Tool Calls
            LOOP->>EXEC: execute(user, tool_calls)

            loop Para cada tool call
                EXEC->>AG: check_action(tool_name, params)

                alt Ação permitida (AUTO)
                    AG-->>EXEC: ALLOW
                    EXEC->>AGENT: execute_action(action, params)
                    AGENT->>EXT: Chamada HTTPS/REST
                    EXT-->>AGENT: Resposta JSON
                    AGENT-->>EXEC: AgentResponse
                else Requer Confirmação (CONFIRM)
                    AG-->>EXEC: CONFIRM + prompt
                    Note right of EXEC: Retorna para pedir confirmação
                end
            end

            EXEC-->>LOOP: ToolExecutionBatchResult
            LOOP->>LOOP: Append tool results to messages
            Note right of LOOP: Próxima iteração com resultados
        else Resposta final (sem tool calls)
            Note right of LOOP: Loop termina naturalmente
        end
    end

    LOOP-->>ORCH: LoopResult (content, provenance, trace)
    ORCH->>ORCH: create_verified_response()
    Note right of ORCH: Adiciona metadados de<br/>proveniência e confiança.

    ORCH-->>API: VerifiedResponse
    API-->>U: Stream SSE (status -> content -> done)
```

### Exemplo de Fluxo Multi-Turn

Quando o usuário pergunta "Liste os eventos do meu calendário para amanhã":

1. **Round 1**: LLM chama `google_calendar_list_calendars` para descobrir calendários disponíveis
2. **Round 2**: Com a lista de calendários, LLM chama `google_calendar_list_events` com o calendar_id correto
3. **Round 3**: LLM gera resposta final formatada com os eventos

## Componentes Principais

### 1. API Endpoints ([`app/api/v1/endpoints/`](app/api/v1/endpoints/))
*   **[`chat.py`](app/api/v1/endpoints/chat.py)** / **[`chat_stream.py`](app/api/v1/endpoints/chat_stream.py)**: Recebem a query, gerenciam a sessão do banco de dados e iniciam o **ExecutionTracker** para feedback em tempo real via SSE.

### 2. QueryOrchestrator ([`app/orchestrator/query_orchestrator.py`](app/orchestrator/query_orchestrator.py))
*   Ponto de entrada para processamento de queries.
*   Constrói o contexto de mensagens e lista de tools disponíveis.
*   Delega execução para o AgenticLoop.
*   Retorna VerifiedResponse com proveniência.

### 3. AgenticLoop ([`app/orchestrator/agentic_loop.py`](app/orchestrator/agentic_loop.py))
*   Implementa o loop multi-turn de tool calling.
*   Permite que o LLM faça chamadas sequenciais de tools (ex: listar calendários → listar eventos).
*   Configurável via `LoopConfig`:
    - `max_rounds`: Máximo de iterações (padrão: 5)
    - `max_retries_per_call`: Retentativas para falhas de LLM (padrão: 3)
    - `detect_repetitive_loops`: Detecta loops infinitos
*   Retorna `LoopResult` com content, provenance e trace completo.

### 4. ToolExecutor ([`app/orchestrator/tool_executor.py`](app/orchestrator/tool_executor.py))
*   Executa batch de tool calls com tracking de proveniência.
*   Mantém `SessionContext` para enriquecer parâmetros entre chamadas (ex: `customer_id`).
*   Retorna `ToolExecutionBatchResult` com resultados e metadados.

### 5. LLM Providers ([`app/llm/`](app/llm/))
*   Abstração para diferentes modelos (Claude, OpenAI, Gemini).
*   Formatam as mensagens e ferramentas no padrão proprietário de cada API.

### 6. ActionGuard ([`app/channels/action_guard.py`](app/channels/action_guard.py))
*   Sistema de segurança que decide se uma ação (CREATE/UPDATE/DELETE) pode ser feita automaticamente ou se deve pedir permissão ao usuário.

### 7. Agents ([`app/agents/`](app/agents/))
*   Tradutores para APIs externas.
*   O `AsaasAgent`, por exemplo, sabe converter um comando de "Criar cobrança" em uma chamada HTTP real para a Asaas.

### 8. Verification & Provenance ([`app/verification/`](app/verification/))
*   **[`data_provenance.py`](app/verification/data_provenance.py)**: Rastreia de qual fonte veio cada dado na resposta final.
*   **[`verified_response.py`](app/orchestrator/verified_response.py)**: Estrutura de dados que retorna para o frontend, incluindo badges de confiança e avisos de alucinação.

## Owner Bot Flow (Sprint 2+)

The StackPilot platform has **two distinct channel types** routed at the webhook level:

```
POST /webhooks/channel/{channel_id}
           │
           ▼
  channel.is_owner_channel?
       │              │
      YES             NO
       │              │
       ▼              ▼
OwnerBotHandler  ConversationManager
```

### Owner Bot — `app/channels/owner/owner_handler.py`

Handles messages to the StackPilot number (+5511999990000). Senders are **SME owners** (StackPilot's own clients).

```
SME Owner → WhatsApp → OwnerBotHandler
  → No user_id? → OnboardingService (name → email → company → connect menu)
  → Has user_id? → Typing indicator + Emoji reaction
      → QueryOrchestrator(user=contact.user_id's User)   ← KEY: uses SME owner's creds
        → AgenticLoop → ToolExecutor → Agent → 3rd-party API
      → ChannelResponse → send_message()

  → On connect (web link): connect.py fires background task
      → QueryOrchestrator fetches real data summary
      → adapter.send_message() proactively to SME owner's WhatsApp (WOW moment)
```

**Critical rule**: always resolve user via `contact.user_id`, never via `channel.workspace_id` (which points to the StackPilot admin workspace, not the SME owner).

### B2B Customer Service — `app/channels/conversation_manager.py`

Handles messages to a workspace's own channel (their bot talking to their end-customers). The workspace OWNER's credentials are used.

## Design Documents

Para detalhes sobre decisões arquiteturais:
*   **[Agentic Loop Design](agentic_loop_design.md)**: Documento de design com análise de alternativas e justificativa para a arquitetura escolhida.
