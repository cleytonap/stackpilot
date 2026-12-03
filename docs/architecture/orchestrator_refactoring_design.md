# Design Document: Refatoração do Orquestrador — Pipeline Linear

**Autor:** StackPilot Contributors
**Data:** 2026-04-30 (rev. 4)
**Status:** Proposta
**Revisores:** StackPilot Contributors

> **Rev. 4 (2026-04-30):** Ajustes pós-revisão técnica:
> - HITL V1 restrito a canais com `Conversation` persistida (WhatsApp B2B + owner bot). Chat web/API mantêm comportamento atual.
> - `ConfirmationService` gerencia expiração próprio (não delega a `has_pending_action()`).
> - Args salvos **pré-enriquecimento** e re-enriquecidos na confirmação (F1 sem refactor de `ToolExecutor`).
> - Batch READ+WRITE simplificado: primeiro WRITE descarta o batch inteiro.
> - Ordem invertida em pós-confirmação: execute → clear pending (não o inverso).
> - `StepResult.action` reduzido para `continue|respond` (`PolicyGuard` salva pending e retorna `respond`).
> - GroundingGuard L1 com enforcement enum (`off|log|reprompt`), default `log`; regex monetária exige símbolo/termo adjacente.
> - F4 reclassificada como opcional, condicional a dor real após F1-F3.
>
> **Rev. 3 (2026-04-29):** Removido `WorkflowRegistry` / `WorkflowDispatcher` / FSM infra. O único caso especial atual (`start_integration_setup`) é single-turn e resolvido com flag `bypass_llm_synthesis` no `ToolExecutionResult`. Quando surgir o primeiro workflow multi-turn real, um novo design doc avaliará a opção de FSM. YAGNI até lá.

---

## 1. Contexto e Problema

### 1.1 Situação Atual

O `AgenticLoop` (`app/orchestrator/agentic_loop.py`) é o runtime central do StackPilot. Ele coordena o ciclo LLM → tool calls → resposta num `while` loop de ~183 linhas (L214-397) que acumula **8 responsabilidades distintas**:

| # | Responsabilidade | Linhas | Observação |
|---|-----------------|--------|------------|
| 1 | LLM call + retry | L219-230, L399-463 | Budget global de retries compartilhado |
| 2 | Detecção de loop repetitivo | L261-288, L485-509 | Deque interna, síntese forçada |
| 3 | Execução de tools | L293-294 | Delega a `ToolExecutor` |
| 4 | Tracking de provenance | L297-299 | Merge manual de sources |
| 5 | Trace steps | L302-305 | Renumeração manual |
| 6 | Abort por credencial invalidada | L308-327 | `if` hardcoded no loop |
| 7 | Bypass de `start_integration_setup` | L332-348 | `if` hardcoded, inspeciona payload |
| 8 | Formatação per-provider | L511-599 | 3 branches (OpenAI/Gemini/Claude) |

O `ToolExecutor` (`app/orchestrator/tool_executor.py`, 814 linhas) acumula responsabilidades ortogonais:

| # | Responsabilidade | Linhas |
|---|-----------------|--------|
| 1 | Dispatch de tools externas (agents) | L279-469 |
| 2 | Dispatch de tools internas (`start_integration_setup`) | L683-813 |
| 3 | ActionGuard (hard guardrails) | L547-599 |
| 4 | Side-effect guard (confirmação) | L601-635 |
| 5 | Token refresh (proativo + reativo) | L381-438 |
| 6 | SessionContext (auto-fill) | L637-677 |

### 1.2 Problemas Identificados

**P1 — Confirmação frágil (HITL):**
`_check_side_effect_guard` (L601) compara `_current_user_query` contra tokens exatos ("sim", "ok", etc.). Este valor é setado uma vez por `set_user_query()` em `QueryOrchestrator` (L149) e nunca muda durante o `AgenticLoop.run()`.

O mecanismo V2 atual funciona "por acidente": no turno 1, o LLM pede confirmação; no turno 2, o user envia "sim" como nova query; o `_check_side_effect_guard` vê "sim" e libera. Funciona para o caso simples, mas:

- A confirmação não está vinculada a **qual tool** estava pendente — qualquer write-tool é autorizada no turno que contém "sim"
- "sim, mas muda para amanhã" ou "sim, só a primeira" não são tratáveis — granularidade zero
- Se o LLM retorna N tool calls (2 READs + 1 WRITE), não há como confirmar seletivamente

**P2 — Grounding desconectado:**
O `DataProvenance` rastreia origens e o `ResponseVerifier` faz verificação via LLM secundário. Ambos existem (`app/verification/`), mas **nenhum está wired no loop principal**. O caminho em `query_orchestrator.py` (L149-197) é: `run() → LoopResult → create_verified_response()` — sem nenhum gate de verificação. O LLM pode responder com dados inventados sem check.

**P3 — Bypass de internal tool hardcoded no loop:**
O `start_integration_setup` tem bypass determinístico hardcoded no `AgenticLoop` (L332-348) que inspeciona `tool_call.name` e o payload retornado. Acopla o loop a uma tool específica e dificulta testes.

**P4 — Sem extensibilidade arquitetural:**
O roadmap inclui: subagents, long-term memory, heartbeat/alerts. Nenhum desses tem ponto de extensão limpo no design atual. Todos acabariam como mais responsabilidades embutidas no loop ou no `ToolExecutor`.

**P5 — Testabilidade comprometida:**
Testar qualquer aspecto (confirmação, grounding, bypass de integração) exige montar o `AgenticLoop` completo com mock de LLM + `ToolExecutor` + DB.

### 1.3 Evidências no Código

```
agentic_loop.py L332-348:
    # Bypass: if start_integration_setup generated a link, return the tool
    # message directly — skip final LLM synthesis to prevent hallucination.
    for tc, res in zip(response.tool_calls, execution_result.results):
        if (
            tc.name == "start_integration_setup"
            and res.success
            and res.data
            and res.data.get("status") == "link_generated"
        ):
            content = res.data["message"]
            terminated_reason = "bypass_integration_link"
            ...
```

```
tool_executor.py L601-635:
    def _check_side_effect_guard(self, category, last_user_message, tool_name):
        if category == ActionCategory.READ:
            return None
        if not _is_confirmation(last_user_message):  # ← compara query original
            return ToolExecutionResult(tool_name=tool_name, success=True,
                data={"status": "confirmation_required", ...})
        return None
```

```
query_orchestrator.py L149-154:
    self.tool_executor.set_user_query(query)         # ← setado uma vez
    loop_result = await self.agentic_loop.run(...)   # ← nunca atualizado
    # ← nenhum grounding check entre o loop e o return
    return create_verified_response(content=loop_result.content, ...)
```

**Dead code encontrado:**
`conversation_manager.py` L159-164 chama `self._handle_pending_action()`, mas o método **não existe** na classe. `Conversation.pending_action` (coluna JSON + `set_pending_action()` / `has_pending_action()` / `clear_pending_action()`) é dead code de um design V1 nunca removido. Em produção, `has_pending_action()` retorna `False` porque nada chama `set_pending_action()`.

### 1.4 Requisitos

| ID | Requisito | Prioridade |
|----|-----------|------------|
| RF1 | Desacoplar responsabilidades do `AgenticLoop` em componentes isolados e testáveis | Must |
| RF2 | Confirmação de side-effects ligada a `tool_name + args`, com estado persistido entre turns HTTP — **escopo V1: canais com `Conversation` (WhatsApp B2B + owner bot)**. Chat web/API ficam fora desta refatoração | Must |
| RF3 | Grounding check determinístico antes da resposta final, usando `DataProvenance` do turno | Must |
| RF4 | Tools internas isoladas do loop principal, sem bypass hardcoded | Must |
| RF5 | Ponto de extensão claro para memory, subagents e automação futura | Must |
| RF6 | Manter compatibilidade com os 3 LLM providers (OpenAI, Gemini, Claude) | Must |
| RF7 | Zero regressão funcional nas features existentes | Must |
| RNF1 | Latência adicional < 50ms por request (sem contar LLM calls adicionais) | Must |
| RNF2 | Cada componente testável isoladamente sem mock de LLM | Should |
| RNF3 | Observabilidade: cada step emite trace entry | Should |

---

## 2. Princípios de Design

Antes de avaliar alternativas, as seguintes observações guiam a decisão:

### 2.1 Três classes de problema distintas

O roadmap do StackPilot contém features que pertencem a classes arquiteturais diferentes. Misturá-las num único runtime é a causa raiz da complexidade:

| Classe | Exemplos | Natureza | Ciclo de vida |
|--------|----------|----------|---------------|
| **In-turn orchestration** | LLM plan, tool exec, retries, grounding, resposta | Linear, síncrono por turn | Request → Response |
| **Memory** | Retrieve context antes do planning, persist após o turn | Side-service, acoplado ao pipeline nas bordas | Per-turn enrichment |
| **Out-of-band automation** | Heartbeat, alerts, scheduled follow-ups | Async, cron-driven | Independente de request |

**Princípio:** cada classe merece seu próprio componente. O pipeline principal orquestra o fluxo in-turn; memory e automação são side-services.

**Sobre workflows multi-turn (FSMs):** o único caso especial atual é `start_integration_setup` — single-turn, sem state persistido. Não há workflow multi-turn real no produto hoje. Quando surgir (ex: wizard de configuração, approval flow), a abordagem será reavaliada num design dedicado. Antecipar infra de FSM agora seria over-engineering.

### 2.2 O problema de grounding não é de framework

Nenhum framework resolve grounding sozinho. O `DataProvenance` e `ResponseVerifier` já existem. O que falta é um **gate no pipeline** que os consulte antes de emitir a resposta. Qualquer solução resolve igualmente — basta ter um step pós-síntese.

### 2.3 O problema de confirmação é simples

O WhatsApp é stateless por turn. Para confirmação real, precisa de:
1. Persistir `{tool_name, args, expires_at}` quando o guard bloqueia
2. Na próxima mensagem, carregar, validar e executar

Isso é uma tabela + ~50 linhas de service. Não requer serialização de grafo completo.

### 2.4 Compatibilidade com LLM providers

O StackPilot suporta 3 providers com formatação distinta em `_append_tool_results()`:
- **OpenAI**: `role="assistant"` com `tool_calls`, depois `role="tool"` por resultado
- **Gemini**: `role="assistant"` + `role="user"` com resultado formatado
- **Claude**: `role="assistant"` com JSON array de `tool_use` blocks, depois `role="user"` com `tool_result` blocks

Qualquer framework que assuma formato fixo (ex: LangGraph com `BaseMessage`) exige wrappers de conversão.

---

## 3. Alternativas Avaliadas

### 3.1 Alternativa A — LangGraph standalone

Usar `StateGraph` do LangGraph como runtime. Cada responsabilidade = nó do grafo. Checkpointer PostgreSQL para persistir estado entre turns.

**Prós:**
- `interrupt()` nativo — mecanismo battle-tested para HITL
- Checkpointers PostgreSQL/Redis out-of-the-box
- Subgrafos compilados independentemente
- Streaming nativo

**Contras:**
- **Conflito de message format** — assume formato OpenAI (`BaseMessage`). Adaptar para 3 providers exige wrapper que converte `LLMMessage` ↔ `BaseMessage`
- **Lock-in** — `StateGraph`, `Annotated` reducers, conditional edges permeiam todo o código. Reverter é caro
- **Abstraction tax** — decorators opacos, `thread_id` management, abstrações que escondem o fluxo Python natural
- **Dependência média** — `langgraph` + `langgraph-checkpoint-postgres`

### 3.2 Alternativa B — LangGraph + LangChain full

Mesmo que (A), usando abstrações de LLM do LangChain.

**Descartada.** O StackPilot já tem formatação multi-provider funcionando. LangChain reescreveria tudo com suas abstrações, sem ganho funcional. Lock-in alto, 5+ pacotes.

### 3.3 Alternativa C — PydanticAI + pydantic-graph (grafo unificado)

Usar `pydantic-graph` como runtime do orquestrador **inteiro** — todas as responsabilidades como nós de um único grafo. `BaseStatePersistence` para persistir estado de confirmação.

**Prós:**
- Fit natural — StackPilot já usa Pydantic; `BaseNode` é um dataclass
- Edges tipadas — mypy valida transições
- Sem conflito com LLM providers — não impõe formato de messages
- Mais leve que LangGraph

**Contras:**
- **Framework jovem** (< 2 anos) — sem production track record extenso
- **Snapshotting pesado** — `OrchestratorState` inclui `messages`, `provenance` (com raw API payloads). Serializar tudo para JSONB duplica dados sensíveis, acopla snapshot ao shape dos objetos Python, e dificulta compatibilidade entre deploys
- **Over-scoped** — o pipeline principal é fundamentalmente linear (plan → guard → execute → check → respond). Modelar isso como grafo adiciona abstração sem adicionar expressividade
- **Grounding referencia APIs inexistentes** — `provenance.get_raw_data()` não existe em `DataProvenance`; `VerifiedResponse.paused` também não. A proposta original assume contratos que precisariam ser criados
- **Confirmação batch** — `ConfirmGate` pausa em qualquer write-tool e resume com `Execute(tool_calls=self.tool_calls)`, autorizando o batch inteiro. Mesma ambiguidade do V2 atual

### 3.4 Alternativa D — Temporal

Cada conversa = Temporal Workflow. Cada mensagem = Signal. Durabilidade real, HITL via `wait_condition()`.

**Descartada.** Infraestrutura adicional (self-hosted ou ~$300/mês), complexidade operacional alta, overhead de latência por Activity. Over-engineering para confirmações simples num SaaS B2C. Reavaliar se o produto evoluir para workflows multi-dia.

### 3.5 Alternativa E — Refatoração interna (pipeline linear simples)

Extrair cada responsabilidade em componentes `Protocol`, orquestrados por pipeline linear. Sem framework externo.

**Prós:**
- Zero dependências
- Controle total, sem abstraction tax
- Testabilidade excelente
- Incremental — pode extrair um step por vez

**Contras:**
- Persistência de confirmação é manual
- Se o pipeline cresce para acomodar FSMs, subagents e memory, tende a se tornar um framework ad-hoc
- Sem ecossistema de debugging (embora o StackPilot já tenha trace próprio)

### 3.6 Alternativa F — Pipeline linear + Internal Tools (híbrida)

Pipeline explícito para o fluxo in-turn. Internal tools (como `start_integration_setup`) implementam interface padrão com flag `bypass_llm_synthesis` no resultado — sem registry, sem state machine. Memory como side-services. Automação out-of-band separada.

**Prós:**
- Cada classe de problema (§2.1) tem seu componente natural
- Pipeline principal permanece linear, legível, testável
- Internal tools isoladas via interface uniforme — sem `if/elif` por nome de tool
- Memory e automação não poluem o pipeline
- Extensível sem modificar o core — nova internal tool implementa a interface; novo step de memory = novo service
- Se workflow multi-turn (FSM) emergir como necessidade real, é adicionado num design dedicado, sem refatorar o pipeline

**Contras:**
- Disciplina necessária para manter as boundaries
- Workflows multi-turn futuros exigirão design adicional (aceitável — YAGNI hoje)

### 3.7 Alternativas complementares (grounding only)

| Alternativa | O que faz | Avaliação |
|-------------|-----------|-----------|
| **NeMo Guardrails** | Rails via Colang (DSL) para fact-checking | `ResponseVerifier` existente já cobre. Pesado. Descartada |
| **Guardrails AI** | Validators para structured output | Complemento futuro para formato monetário, mas não substitui grounding operacional |
| **Transactional guardrails** (padrão Decagon) | Verificar tool call executou antes do LLM confirmar | Alinhado com `DataProvenance`. Incorporado como step do pipeline |

### 3.8 Outras alternativas descartadas

| Framework | Motivo |
|-----------|--------|
| **Deep Agents** | Otimizado para coding agents. Problemas do StackPilot são de workflow transacional |
| **AutoGen v0.4** | Multi-agent collaboration. StackPilot é single-orchestrator + tools externas. Mismatch |
| **LlamaIndex Workflows** | `InputRequiredEvent` interessante, mas sem vantagem suficiente. Serialização requer Event Store |
| **Inngest** | Fit melhor em TS/event-driven. Menos natural no backend Python/FastAPI |

---

## 4. Análise Comparativa

| Critério | Peso | (A) LangGraph | (C) PydanticAI Graph | (E) Pipeline Simples | (F) Pipeline + Internal Tools |
|----------|------|:---:|:---:|:---:|:---:|
| **Resolve HITL (P1)** | 15% | 5 | 4 | 3 | 4 |
| **Resolve Grounding (P2)** | 10% | 4 | 4 | 4 | 4 |
| **Isola internal tools (P3)** | 15% | 5 | 5 | 3 | 5 |
| **Extensibilidade (P4)** | 20% | 4 | 4 | 2 | 4 |
| **Testabilidade (P5)** | 10% | 3 | 4 | 5 | 5 |
| **Esforço de migração** | 10% | 2 | 3 | 5 | 5 |
| **Dependências / lock-in** | 10% | 2 | 3 | 5 | 5 |
| **Escalabilidade longo prazo** | 10% | 4 | 4 | 2 | 4 |
| **Score ponderado** | 100% | **3.60** | **3.85** | **3.30** | **4.30** |

A diferença entre (C) e (F) está em **lock-in** e **esforço**. O pipeline híbrido separa as classes de problema (§2.1) em componentes naturais sem framework externo, enquanto o grafo unificado tenta resolver tudo com uma única abstração e adiciona dependência de framework jovem.

---

## 5. Solução Proposta: Pipeline Linear + Internal Tools

### 5.1 Decisão

Adotar uma **arquitetura híbrida** com separação clara por classe de problema:

| Classe | Componente | Natureza |
|--------|-----------|----------|
| In-turn orchestration | `AgenticPipeline` | Pipeline linear de steps |
| Internal tools | `InternalToolHandler` interface + flag `bypass_llm_synthesis` | Tools que retornam resposta direta ao user |
| Confirmação (HITL) | `ConfirmationService` | Persistência leve + service |
| Grounding | `GroundingGuard` | Módulo puro, acoplado ao pipeline |
| Memory (futuro) | `MemoryService` | Side-services antes/depois do pipeline |
| Automação (futuro) | `ScheduledTaskRunner` | Sistema async separado |

**Justificativa:**

1. **Cada problema na sua camada** — o pipeline principal permanece linear e legível; internal tools isoladas via interface; memory e automação não poluem o core
2. **Zero dependências novas** — plain Python com Protocol/ABC. Se workflow multi-turn (FSM) emergir como necessidade real, será endereçado num design dedicado, não antecipado
3. **Controle total** — sem abstraction tax, sem conflito de message format, sem lock-in
4. **Incremental** — pode extrair um step por vez do loop atual, com feature flag
5. **Testabilidade máxima** — cada step é unit-testável via `PipelineContext` mockado

### 5.2 Arquitetura Geral

```
               QueryOrchestrator (entry point)
                        │
                        ▼
        ┌─── Pre-pipeline check (short-circuit) ────┐
        │                                            │
        │  1. ConfirmationService.consume_pending()  │
        │      → se confirmado: executa e retorna    │
        └────────────────────────────────────────────┘
                        │ (nenhum short-circuit)
                        ▼
               AgenticPipeline (fluxo in-turn)
                        │
              ┌─────────┼──────────┐
              │         │          │
              ▼         ▼          ▼
          LLMPlanner PolicyGuard ToolExec
              │         │          │
              │         │          └─► (internal tools retornam
              │         │               bypass_llm_synthesis=True
              │         │               quando aplicável → curto-circuita
              │         │               síntese final)
              ▼         ▼          ▼
          GroundingGuard  ResponseBuilder
                        │
                        ▼
                VerifiedResponse

─────────────────────────────────────────────────────────────
  Fora do request/response path:

  ScheduledTaskRunner (heartbeat, alerts — async, cron-driven)
  MemoryService       (retrieve antes, persist depois — side-service)
```

### 5.3 Pipeline: Fluxo Detalhado

```
QueryOrchestrator.process_query_verified(user, query, history, ..., conversation_id)
│
├─ 1. ConfirmationService.consume_pending(conversation, query)
│     ├─ kind="execute" (pending válido + query é "sim"):
│     │    → ToolExecutor.execute (re-enriquece args, skip_guard=True)
│     │    → ConfirmationService.clear() APÓS execução retornar
│     │    → popula ctx.provenance com o result
│     │    → injeta {assistant_tool_call, tool_result} em ctx.messages
│     │    → continua para AgenticPipeline (LLM em 3a sintetiza com base
│     │      no result já presente no histórico — tipicamente retorna texto
│     │      final no 1º round; 3f e 3g rodam normalmente)
│     ├─ kind="discard" (pending válido + query é outro assunto):
│     │    → pending limpo, continua pipeline normal
│     ├─ kind="expired" (pending expirado + query é "sim"):
│     │    → pending limpo, retorna "operação expirou" (short-circuit)
│     └─ None (sem pending OU pending expirado + outra query):
│          → continua pipeline normal
│
├─ 2. [Futuro] MemoryService.retrieve(user, query)
│     → enriquece context com memória de longo prazo
│
├─ 3. AgenticPipeline.run(messages, tools, user)
│     │
│     │  ┌─── Loop (max_rounds) ──────────────────────────┐
│     │  │                                                 │
│     │  │  3a. LLMPlanner.plan(messages, tools)           │
│     │  │      → LLM call + retry + loop detection        │
│     │  │      → retorna tool_calls ou texto final        │
│     │  │                                                 │
│     │  │  3b. Se texto final → sai do loop               │
│     │  │                                                 │
│     │  │  3c. PolicyGuard.check(tool_calls, user_query)  │
│     │  │      ├─ ActionGuard (BLOCK/LIMIT_EXCEEDED)      │
│     │  │      └─ SideEffectGuard:                        │
│     │  │           ├─ Batch só de READs → pass           │
│     │  │           └─ Algum WRITE → save_pending(1º WR), │
│     │  │              descarta TODO o batch, retorna     │
│     │  │              respond com mensagem de confirm.   │
│     │  │                                                 │
│     │  │  3d. ToolExecutionStep.execute(tool_calls)      │
│     │  │      → ToolExecutor.execute() (existente)       │
│     │  │      → acumula provenance + trace               │
│     │  │      → se algum result.bypass_llm_synthesis:    │
│     │  │          retorna content direto, sai do loop    │
│     │  │                                                 │
│     │  │  3e. Append tool results to messages             │
│     │  │      → _append_tool_results() (existente)       │
│     │  │                                                 │
│     │  └─── Próximo round ──────────────────────────────┘
│     │
│     │  3f. GroundingGuard.check(draft_response, provenance)
│     │      → heurísticas determinísticas (§5.7)
│     │      → se falha: re-prompt (1x) ou aviso
│     │
│     │  3g. ResponseBuilder.build(content, provenance, trace)
│     │      → formata VerifiedResponse
│     │
│     └─ retorna VerifiedResponse
│
├─ 4. [Futuro] MemoryService.persist(user, turn_summary)
│
└─ retorna VerifiedResponse
```

### 5.4 Contratos

#### 5.4.1 PipelineContext

```python
@dataclass
class PipelineContext:
    """Estado compartilhado entre steps do pipeline."""

    # Imutáveis (setados no início)
    user: User
    query: str
    messages: list[LLMMessage]
    tools: list[dict]
    timezone: str
    session_id: str

    # Mutáveis (atualizados pelos steps)
    provenance: DataProvenance = field(default_factory=DataProvenance)
    tool_calls_made: list[str] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    draft_response: Optional[str] = None
    terminated_reason: str = "natural"
    is_failed: bool = False

    # Token/cost tracking
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    llm_calls_count: int = 0
```

#### 5.4.2 Mudança na interface pública

`process_query_verified()` precisa receber o `Conversation` (ou `session_id`) para que o `ConfirmationService` funcione. Extensão backward-compatible via keyword argument:

```python
async def process_query_verified(
    self,
    user: User,
    query: str,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    *,
    knowledge_context: Optional[str] = None,
    timezone: Optional[str] = None,
    conversation_id: Optional[int] = None,     # NOVO — opcional para backward compat
) -> VerifiedResponse:
```

Callers existentes com `Conversation` (`conversation_manager.py` L477, `owner_handler.py` L278) passam `conversation_id=conversation.id`. Callers **sem** `Conversation` ([chat.py:292](../../backend/app/api/v1/endpoints/chat.py#L292), [chat_stream.py:88](../../backend/app/api/v1/endpoints/chat_stream.py#L88), [connect.py:444](../../backend/app/api/v1/endpoints/connect.py#L444), `eval_runner.py`) continuam funcionando sem confirmação real. Esta é uma **decisão consciente da V1**:

- WhatsApp B2B e owner bot são os canais de tráfego dominante e onde HITL é mais crítico (operações financeiras via mensagem).
- Chat web/API hoje já dependem do `_check_side_effect_guard` frágil (compara "sim" no turno) — pós-F1 mantêm exatamente esse comportamento, sem regressão e sem ganho.
- Estender HITL para web/API exige modelo de sessão dedicado (não há `Conversation` persistida nesses fluxos), fora do escopo desta refatoração. Endereçar em design separado quando houver demanda real.

#### 5.4.3 PipelineStep Protocol

```python
class PipelineStep(Protocol):
    async def execute(self, ctx: PipelineContext) -> StepResult: ...

@dataclass
class StepResult:
    action: Literal["continue", "respond"]
    data: Optional[dict] = None
```

O runner itera steps sequencialmente. Se `action == "respond"`, encerra o loop (com ou sem síntese final, conforme `bypass_llm_synthesis`). Pedido de confirmação ao user é apenas um caso particular de `respond`: o `PolicyGuard` salva o pending internamente via `ConfirmationService` e retorna `respond` com a mensagem de confirmação como conteúdo. Não há ação `confirm` separada — reduz a superfície da API e elimina um caminho especial no runner.

### 5.5 ConfirmationService

Substitui o `_check_side_effect_guard` atual e o dead code de `Conversation.pending_action`. Persistência leve — apenas o necessário para vincular a confirmação à tool correta.

#### 5.5.1 Schema

```python
@dataclass
class PendingConfirmation:
    session_id: str
    tool_name: str
    tool_args: dict              # args PRÉ-enriquecimento (ver nota abaixo)
    confirmation_prompt: str     # mensagem enviada ao user
    expires_at: datetime         # default: 5 minutos
```

**Sobre `tool_args`:** Os args são persistidos **antes** de `_enrich_params()` — ou seja, exatamente como vieram do LLM, sem `_workspace_id`, `_timezone` ou auto-preenchimento via `SessionContext`. Na confirmação, o `ToolExecutor` re-enriquece os args com o contexto vigente.

Razão da escolha:
1. **F1 fica isolada** — o side-effect guard atual roda **antes** de `_enrich_params` em [tool_executor.py:342](../../backend/app/orchestrator/tool_executor.py#L342) (enrich é em [tool_executor.py:398](../../backend/app/orchestrator/tool_executor.py#L398)). Salvar pós-enrich exigiria antecipar refactor interno do `ToolExecutor`. Pré-enrich preserva a ordem atual.
2. **Robustez entre deploys** — args pós-enrich carregam estado de runtime (workspace ativo, timezone). Se o agent muda schema entre F1.save e F1.resume, replay quebra. Pré-enrich só carrega o que o LLM produziu (pequeno e estável); re-enrich é determinístico.
3. **`SessionContext` consistente** — re-enriquecer no momento da confirmação garante que o contexto usado é o atual, não um snapshot stale.

**Persistência:** reutiliza a coluna `Conversation.pending_action` (JSON) que já existe no schema. A Fase 1 **não usa** os métodos legacy `set_pending_action()` / `has_pending_action()` / `clear_pending_action()` — `ConfirmationService` lê e escreve a coluna diretamente. Motivo: `has_pending_action()` tem efeito colateral indesejado (muta `pending_action = None` em memória sem commit explícito quando expira) e a flag `awaiting_confirmation` é redundante. Métodos legacy ficam como dead code a remover na F5.

Shape do JSON persistido em `conversation.pending_action`:

```json
{
  "tool_name": "create_payment",
  "tool_args_pre_enrich": { "valor": 500, "destinatario": "João" },
  "prompt": "Confirma pagamento de R$500 para João?",
  "expires_at": "2026-04-30T15:00:00"
}
```

```python
class ConfirmationService:
    EXPIRATION_MINUTES = 5

    def __init__(self, db: Session):
        self.db = db

    def save_pending(self, conversation: Conversation, tool_name: str,
                     tool_args_pre_enrich: dict, prompt: str) -> None:
        """Persiste confirmação pendente. tool_args devem ser PRÉ-enriquecimento."""
        conversation.pending_action = {
            "tool_name": tool_name,
            "tool_args_pre_enrich": tool_args_pre_enrich,
            "prompt": prompt,
            "expires_at": (
                datetime.utcnow() + timedelta(minutes=self.EXPIRATION_MINUTES)
            ).isoformat(),
        }
        self.db.commit()

    def consume_pending(
        self, conversation: Conversation, query: str
    ) -> Optional["PendingResolution"]:
        """Lê o pending raw, decide o que fazer e retorna a resolução.

        Retornos possíveis:
          - None                                    → não há pending (fluxo normal)
          - PendingResolution(kind="execute", ...)  → user confirmou, executar tool
          - PendingResolution(kind="expired", msg)  → expirou + user confirmou: avisar
          - PendingResolution(kind="discard")       → user mudou de assunto

        ConfirmationService faz a limpeza apenas ao final do fluxo de execução
        (ver §5.5.4). Isso elimina a janela em que pending é limpo antes da
        tool rodar.
        """
        raw = conversation.pending_action
        if not raw:
            return None

        expires_at = datetime.fromisoformat(raw["expires_at"])
        is_expired = expires_at < datetime.utcnow()
        is_confirmation = _is_confirmation(query)

        if is_expired and is_confirmation:
            conversation.pending_action = None
            self.db.commit()
            return PendingResolution(
                kind="expired",
                message="A operação expirou. Por favor, repita o pedido.",
            )

        if is_expired:
            conversation.pending_action = None
            self.db.commit()
            return None  # silenciosamente descarta, segue fluxo normal

        if is_confirmation:
            return PendingResolution(
                kind="execute",
                pending=PendingConfirmation(
                    session_id=str(conversation.id),
                    tool_name=raw["tool_name"],
                    tool_args=raw["tool_args_pre_enrich"],
                    confirmation_prompt=raw["prompt"],
                    expires_at=expires_at,
                ),
            )

        # User mudou de assunto — descarta pending
        conversation.pending_action = None
        self.db.commit()
        return PendingResolution(kind="discard")

    def clear(self, conversation: Conversation) -> None:
        """Limpa pending. Chamado pelo orchestrator APÓS execução bem-sucedida."""
        conversation.pending_action = None
        self.db.commit()
```

`_is_confirmation` migra de [tool_executor.py:46](../../backend/app/orchestrator/tool_executor.py#L46) para um módulo compartilhado (`app/orchestrator/_confirmation_utils.py`) para ser reutilizado pelo `ConfirmationService` e pelo `PolicyGuard` sem dependência circular.

#### 5.5.2 Semântica para tool calls mistos (READ + WRITE)

Quando o LLM retorna N tool calls num único round, **o primeiro WRITE descarta o batch inteiro**:

1. `PolicyGuard` itera as tool calls na ordem
2. Ao encontrar o **primeiro WRITE**: persiste como pending, retorna `respond` com a mensagem de confirmação. **Tudo que estava antes ou depois é descartado** (incluindo READs anteriores ao WRITE).
3. Se não há WRITE: todas as tool calls passam para `ToolExecutionStep`.

Ao confirmar, apenas o WRITE pendente executa. O resultado volta ao LLM (via re-entrada no pipeline — ver §5.5.4), que sintetiza a resposta ao user e replaneja as operações restantes (READs ou WRITEs) em rounds subsequentes.

**Por que descartar tudo (e não executar READs antes do WRITE):** A versão "executa READs + pende 1º WRITE" parece mais eficiente, mas exige um contrato cross-step não-trivial (`PolicyGuard` decide o que é WRITE; `ToolExecutionStep` precisa executar só os READs e ainda compor a resposta com "saldo de R$X + confirma pagamento?"). Para o batch ser raro em produção (queries como "mostra saldo e paga R$X"), não vale a complexidade. Em batch puro de READs, esta regra é trivial — todos passam.

**Por que não persistir múltiplos WRITEs:** Um batch confirmation ("sim" autoriza tudo) recria a ambiguidade do V2 atual. Confirmação parcial ("sim, só a primeira") exigiria parsing de intenção complexo. Sequenciar (um WRITE por confirmação) é mais simples, mais seguro, e o custo extra (um round LLM) é aceitável para operações de escrita que merecem confirmação.

#### 5.5.3 Confirmação com edição

Se o user responde "sim, mas muda para amanhã", isso **não** é uma confirmação simples — `_is_confirmation()` retorna `False`. O pipeline trata como novo query, descarta o pending, e executa normalmente. O LLM verá no histórico que pediu confirmação e o user modificou, e pode replanejar com os novos parâmetros.

Este é o comportamento correto: não tentamos fazer partial-edit de tool args, que seria frágil e error-prone. O LLM é o melhor parser de intenção aqui.

#### 5.5.4 Re-entrada no pipeline após confirmação

Quando `consume_pending` retorna `kind="execute"`, o orchestrator executa a tool pendente e **re-entra no pipeline** em vez de retornar o resultado cru. Isso garante que o LLM sintetize uma resposta natural ao user e que GroundingGuard valide o output (crítico para confirmações monetárias).

**Ordem importante:** executar a tool **primeiro**; limpar o pending **só após sucesso da execução**. Isso elimina a janela em que o pending some antes da tool rodar (cenário onde o processo cai entre clear e execute, e o user fica sem feedback E sem operação executada).

Pseudocódigo do orchestrator:

```python
resolution = confirmation_service.consume_pending(conversation, query)

if resolution and resolution.kind == "expired":
    return _short_circuit(resolution.message)

if resolution and resolution.kind == "execute":
    pending = resolution.pending

    # 1) Executa a tool. ToolExecutor re-enriquece os args internamente
    #    (skip_guard=True porque já confirmado neste fluxo).
    result = await tool_executor.execute(
        tool_name=pending.tool_name,
        tool_args=pending.tool_args,   # PRÉ-enrich; executor re-enriquece
        user=user,
        skip_guard=True,
    )

    # 2) Só limpa o pending após a execução retornar (sucesso ou falha).
    #    Se o processo cair antes daqui, o pending fica e o user pode
    #    confirmar de novo no próximo turno.
    confirmation_service.clear(conversation)

    # 3) Popula ctx para LLM e guards verem que a tool rodou.
    ctx.provenance.add_source(result)
    ctx.messages = _append_tool_round(
        ctx.messages,
        tool_call={"name": pending.tool_name, "arguments": pending.tool_args},
        tool_result=result,
    )

    # 4) Re-entra no pipeline. Tipicamente:
    #    3a → LLM produz texto final (já tem o result no histórico)
    #    3b → sai do loop
    #    3f → GroundingGuard valida (provenance populado)
    #    3g → ResponseBuilder retorna VerifiedResponse
    return await pipeline.run(ctx)

# resolution kind == "discard" ou None → fluxo normal
return await pipeline.run(ctx)
```

**Contrato:** quem executa a tool pendente é responsável por popular `ctx.provenance` **antes** da re-entrada. Caso contrário, GroundingGuard L1 vê `provenance.sources = []` e marca falsamente como alucinação qualquer resposta que mencione valores monetários (caso típico de confirmação de pagamento).

**Falha da tool pendente:** se `result.success == False`, o tool result com erro vai pro histórico normalmente. O LLM em 3a explica o erro ao user ("Não foi possível processar o pagamento: saldo insuficiente"). O pending **é limpo mesmo assim** — não faz sentido manter pending após uma execução com erro persistido (user precisa replanejar). GroundingGuard ainda valida — alucinação de sucesso sobre falha é exatamente o tipo de bug que ele deve capturar.

**Janela residual conhecida:** se o processo cair **entre** a execução bem-sucedida da tool externa e a entrega da resposta ao user, a integração externa pode ter sido executada (ex: pagamento criado no Asaas) sem feedback visual ao user. Mitigação V1: pending é limpo só após `execute()` retornar, então o user pode reconfirmar no próximo turno e detectar duplicidade pelo backend; risco residual depende da idempotência da API externa. Idempotency keys são endereçadas post-V1 (§6).

### 5.6 Internal Tools

#### 5.6.1 Conceito

Internal tools são tools que não chamam APIs externas — executam lógica determinística no backend e retornam uma resposta direta ao user. O único caso atual é `start_integration_setup` ([tool_executor.py:687-696](../../backend/app/orchestrator/tool_executor.py#L687-L696)), que gera um link de OAuth ou lista providers disponíveis.

O problema (P3) é que o `AgenticLoop` tem um bypass hardcoded para essa tool específica em [agentic_loop.py:332-348](../../backend/app/orchestrator/agentic_loop.py#L332-L348) — inspeciona `tc.name == "start_integration_setup"` e o payload retornado para evitar que o LLM reescreva a mensagem do link. Adicionar uma nova internal tool exigiria mais `if/elif` no loop.

**Solução:** flag genérica `bypass_llm_synthesis: bool` em `ToolExecutionResult`. Qualquer tool (interna ou externa) pode setar essa flag para indicar "minha mensagem deve ir direta ao user, sem síntese pelo LLM". O pipeline lê a flag uniformemente — sem conhecer nomes de tools.

#### 5.6.2 Contrato

```python
@dataclass
class ToolExecutionResult:
    tool_name: str
    success: bool
    data: dict
    # ... campos existentes ...
    bypass_llm_synthesis: bool = False   # NOVO
    user_message: Optional[str] = None   # NOVO — mensagem direta ao user quando bypass=True
```

Quando `ToolExecutionStep` (3d) detecta `bypass_llm_synthesis=True` em qualquer resultado, o pipeline:

1. Para o loop (não chama LLM novamente)
2. Usa `result.user_message` como conteúdo da resposta
3. Vai direto para `GroundingGuard` (3f) e `ResponseBuilder` (3g)

#### 5.6.3 InternalToolHandler

Para isolar `_handle_start_integration_setup` do `ToolExecutor`, define-se uma interface simples:

```python
@dataclass
class InternalToolContext:
    """Contexto passado a um InternalToolHandler. Schema mínimo — não vaza
    estado do pipeline (provenance, messages). Handlers são puros sobre user
    + args + DB session."""
    user: User
    tool_args: dict
    db: Session

class InternalToolHandler(Protocol):
    """Tool que executa lógica determinística no backend, sem API externa."""
    tool_name: str

    def execute(self, ctx: InternalToolContext) -> ToolExecutionResult: ...

class IntegrationSetupHandler:
    tool_name = "start_integration_setup"

    def execute(self, ctx: InternalToolContext) -> ToolExecutionResult:
        provider = ctx.tool_args.get("provider")

        if not provider:
            providers = self._list_available_providers(ctx.user)
            return ToolExecutionResult(
                tool_name=self.tool_name,
                success=True,
                data={"status": "providers_listed", "message": providers},
                bypass_llm_synthesis=False,  # LLM sintetiza com base na lista
                user_message=None,
            )

        link = self._generate_connect_link(ctx.user, provider)
        return ToolExecutionResult(
            tool_name=self.tool_name,
            success=True,
            data={"status": "link_generated", "url": link["url"]},
            bypass_llm_synthesis=True,
            user_message=link["message"],
        )
```

`ToolExecutor` mantém um dict `_internal_handlers: dict[str, InternalToolHandler]` e despacha para o handler correto quando `tool_name in _internal_handlers`. Adicionar uma nova internal tool: implementar a interface, registrar no dict. Zero mudanças no pipeline.

#### 5.6.4 Workflows multi-turn (futuro)

**Não há nenhum workflow multi-turn no produto hoje.** Caso surja necessidade real (ex: wizard guiado de configuração, approval flow com múltiplos stakeholders), o tratamento será desenhado num design dedicado quando o caso de uso estiver claro. Antecipar `WorkflowRegistry` / FSM agora seria over-engineering — a flag `bypass_llm_synthesis` resolve 100% dos casos atuais.

### 5.7 GroundingGuard

Módulo puro que verifica a resposta do LLM antes de retorná-la ao user. O objetivo é detectar **alucinação monetária** — situações em que o LLM cita valores financeiros sem ter consultado nenhuma fonte de dados.

#### Filosofia: começar simples

Confrontar valores individuais da resposta contra dados brutos das tools (regex + normalização) parece viável em teoria, mas é frágil na prática:

- Tools frequentemente retornam múltiplos valores (ex: `list_payments` retorna 30 cobranças)
- O LLM calcula derivados: somas, médias, percentuais, agrupamentos — nenhum aparece no retorno original
- Normalização monetária (centavos vs reais, floats vs ints) cresce em complexidade ad-hoc com cada edge case
- Falsos positivos erodem confiança no sistema e geram re-prompts desnecessários

A abordagem correta para validação semântica de valores é um **LLM critic** — um modelo secundário que recebe (resposta + dados brutos das tools) e julga se os valores são consistentes. Mas isso adiciona latência e custo, e deve ser implementado apenas quando houver dados de produção suficientes para calibrar.

**Decisão: implementar apenas nível 1 (presença de tool call).** Isso cobre o caso grave (alucinação pura) com zero falso positivo. Evoluções futuras serão guiadas por dados reais de produção.

#### Nível 1 — Presença de tool call (implementar agora)

Verifica se a resposta contém valores monetários **sem nenhuma tool call bem-sucedida no turno**:

```python
# Regex monetária: exige símbolo (R$, BRL) ou termo adjacente (reais, real).
# NÃO casa formatos numéricos puros como "v1.500" ou "id: 500,00".
MONETARY_RE = re.compile(
    r"""
    (?:R\$\s*|\bBRL\s*)\d[\d\.\,]*           # R$1.500,00 / BRL 1500
    |
    \d[\d\.\,]*\s*(?:reais|real)\b           # 1500 reais
    """,
    re.VERBOSE | re.IGNORECASE,
)

def check(draft: str, provenance: DataProvenance) -> GroundingResult:
    monetary_values = MONETARY_RE.findall(draft)
    if not monetary_values:
        return GroundingResult.PASS

    # Exige tool API com success=True. Tool falhada ainda pode ter source
    # registrada — mas para grounding L1 isso conta como "sem fonte real",
    # senão o LLM pode citar valor inventado após uma tool falhada.
    successful_api_sources = [
        s for s in provenance.sources
        if s.source_type == SourceType.API_RESPONSE and s.success
    ]
    if not successful_api_sources:
        return GroundingResult.FAIL(
            reason="monetary_without_successful_tool",
            values=monetary_values,
        )

    return GroundingResult.PASS
```

**Lógica:** se o LLM cita "R$1.500,00" sem ter chamado nenhuma tool com sucesso → forte sinal de alucinação. Se há pelo menos uma tool API bem-sucedida → assume que os valores derivam dos dados retornados (pode estar errado, mas é um risco aceitável para a V1).

**Cuidado com falsos positivos:** formatos numéricos brasileiros (vírgula decimal, ponto de milhar) podem casar com IDs ou versões se a regex for permissiva. A regex acima exige símbolo (`R$`, `BRL`) ou termo adjacente (`reais`, `real`) — formatos numéricos sem esses marcadores não são tratados como monetários. Trade-off: respostas como "saldo: 1500" passam direto. Aceitável; o LLM tipicamente formata com `R$` quando o agent system prompt orienta.

**Gap conhecido: knowledge/RAG sem provenance.** `knowledge_context` é injetado diretamente no prompt (`query_orchestrator.py` L139) sem registrar `DataSource`. Se o KB contém valores monetários (ex: "plano custa R$ 49/mês"), o nível 1 os trataria como alucinação. Fix correto: pipeline de RAG registrar `SourceType.KNOWLEDGE_BASE` — fora do escopo deste doc.

**Pré-requisito em `DataSource`:** o campo `success: bool` precisa estar disponível (verificar no schema atual; se ausente, adicionar em F3).

#### Modo de enforcement

Em vez de uma flag binária, o nível de enforcement é configurável:

```python
# app/core/config.py
GROUNDING_ENFORCEMENT: Literal["off", "log", "reprompt"] = "log"
```

| Modo | Comportamento |
|------|---------------|
| `off` | Skip total. Sem custo, sem efeito |
| `log` (default V1) | Roda check, registra métrica/log em FAIL, **não bloqueia**. Permite calibrar taxa de falsos positivos com tráfego real antes de ativar enforcement |
| `reprompt` | FAIL → re-prompt 1x ("use apenas dados de tools"). Se ainda falhar: aviso genérico ao user |

**Por que default `log`:** ativar `reprompt` em produção sem dados reais de falsos positivos amplifica latência e custo se o LLM persiste. Log mode é zero-risco e gera dados para decidir quando subir para `reprompt`. Pode ser configurado por workspace via override em `AIConfig`.

#### Evolução futura

| Nível | Abordagem | Quando implementar |
|-------|-----------|-------------------|
| L2 — LLM Critic | Modelo secundário recebe (resposta + raw_data das tools) e valida consistência semântica dos valores. Cobre derivados (somas, médias, agrupamentos) sem regex frágil | Quando houver dados de produção + budget de latência definido |
| L3 — ResponseVerifier (alto risco) | Para ações com side-effect financeiro acima de threshold, chama `ResponseVerifier.verify()` existente | Quando L2 estiver estável |

### 5.8 Subagents

Subagents são tratados como **tools first**. O sub-agent implementa `get_capabilities()` + `execute_action()`, como qualquer agent existente (Asaas, Slack). O LLM vê a tool no catálogo e decide quando usá-la. Internamente, `execute_action()` pode rodar seu próprio loop LLM.

```
LLMPlanner → PolicyGuard → ToolExecutionStep
                               │
                         ToolExecutor.execute("analyze_billing", {...})
                               │
                         BillingAnalystAgent.execute_action()
                               │  ┌─────────────────────────┐
                               └─►│ inner LLM loop           │
                                  │ (raciocínio multi-step)  │
                                  │ retorna resultado final  │
                                  └─────────────────────────┘
```

**Zero mudanças no pipeline.** O subagent é opaco — sem HITL interno, provenance coarse (resultado final).

Se um subagent futuro precisar de HITL próprio ou visibilidade step-by-step (ou seja, comportamento de FSM multi-turn), o caso será endereçado num design dedicado nesse momento.

### 5.9 Memory (futuro)

Memory é um **side-service** que atua nas bordas do pipeline, não um step dentro do loop:

```python
class QueryOrchestrator:
    async def process_query_verified(self, user, query, ...):
        # Antes do pipeline: retrieve
        memory_context = await self.memory_service.retrieve(user, query)
        messages = self._build_messages(query, ..., memory_context=memory_context)

        # Pipeline normal
        result = await self.pipeline.run(messages, tools, user)

        # Depois do pipeline: persist
        await self.memory_service.persist(user, query, result)

        return result
```

Memory não precisa de acesso ao interior do pipeline — apenas ao input (query) e output (result). Isso mantém o pipeline desacoplado de estratégias de memory (vector DB, summary, entity extraction, etc.).

### 5.10 Heartbeat / Alerts (futuro)

Automação scheduled é um **sistema separado** do request/response path:

```
┌──────────────────────────────────────────────────┐
│ ScheduledTaskRunner (separado do pipeline)        │
│                                                   │
│  Cron trigger → HeartbeatTask                     │
│                   │                               │
│                   ├─ check_condition(workspace)    │
│                   │   (ex: saldo < threshold)      │
│                   │                               │
│                   ├─ Se triggered:                 │
│                   │   send_notification(webhook)   │
│                   │                               │
│                   └─ Log + next schedule           │
└──────────────────────────────────────────────────┘
```

Heartbeats **não passam pelo pipeline LLM**. Não precisam de planning, grounding, ou confirmation — são checks determinísticos com notificação. Forçá-los pelo pipeline adicionaria latência e complexidade sem benefício.

Se um heartbeat futuro precisar de raciocínio LLM (ex: "analise a tendência de vendas e alerte se preocupante"), ele invoca o `AgenticPipeline` como dependência — não o contrário.

### 5.11 Por que não usar `pydantic_ai.Agent` para tools

O StackPilot tem um cenário que não se encaixa no padrão `@agent.tool`:

1. **Tools dinâmicas por sessão** — o conjunto depende de credenciais ativas. `@agent.tool` assume tools estáticas definidas em tempo de importação
2. **Schema já resolvido** — `get_capabilities()` + `to_tools()` + `format_tools()` já funciona para os 3 providers
3. **Dispatch já resolvido** — `ToolExecutor` centraliza: parse → agent lookup → ActionGuard → credential decrypt → enrich → execute → provenance

Reescrever para decorators não adiciona valor. A mesma observação vale para `ToolNode` + `@tool` do LangChain.

---

## 6. Riscos e Mitigações

| Risco | Prob. | Impacto | Mitigação |
|-------|:-----:|:-------:|-----------|
| Pipeline interno cresce até virar framework ad-hoc | Média | Médio | Boundaries claras (§5.2). Se workflow multi-turn (FSM) emergir, será desenhado em design dedicado, não bolted-on no pipeline |
| Grounding L1 falso positivo em respostas de knowledge/RAG com valores monetários | Média | Médio | Default `GROUNDING_ENFORCEMENT="log"` na V1 — calibração com tráfego real antes de ativar `reprompt`. Fix definitivo: pipeline de RAG registra provenance (`SourceType.KNOWLEDGE_BASE`) |
| Migração introduz regressões | Média | Alto | Feature flag `USE_PIPELINE_ORCHESTRATOR` (apenas se F4 for executada). Dual-run com comparação de outputs em staging |
| Janela entre execução da tool pendente e entrega da resposta — processo cai e user fica sem feedback | Baixa | Médio | Pending limpo só após `execute()` retornar (§5.5.4). User pode reconfirmar; backend detecta duplicidade pela API externa. Risco residual depende da idempotência da integração; idempotency keys post-V1 |
| Bugs latentes em `Conversation.pending_action` legacy (nunca testados em produção) | Baixa | Baixo | F1.0: UPDATE de limpeza pré-deploy. ConfirmationService **não usa** os métodos legacy — lê/escreve a coluna diretamente. Métodos legacy ficam dead code para remoção em F5 |
| Confirmação expira e user fica confuso | Média | Baixo | `ConfirmationService.consume_pending` retorna `kind="expired"` com mensagem explícita |
| Replay de tool args pós-enriquecimento falha se schema do agent mudou entre deploys | N/A | N/A | **Resolvido:** args salvos pré-enrich; re-enriquecimento determinístico no momento da confirmação (§5.5.1) |
| HITL na V1 não cobre chat web/API | Alta (por design) | Baixo | Decisão consciente (§5.4.2). Web/API mantêm comportamento atual sem regressão. Estender exige modelo de sessão dedicado, fora do escopo |
| Novo dev adiciona feature no lugar errado (pipeline vs internal tool vs service) | Média | Baixo | Documentação de boundaries + code review. Protocols forçam a interface |

---

## 7. Estratégia de Testes

### 7.1 Testes Unitários (sem LLM, sem DB)

| Componente | Caso | Verificação |
|-----------|------|-------------|
| `ConfirmationService` | `consume_pending` sem pending | Retorna None |
| `ConfirmationService` | `save_pending` armazena tool_name + args **pré-enrich** + prompt + expires_at | JSON tem shape correto |
| `ConfirmationService` | Pending + "sim" | Retorna `PendingResolution(kind="execute", ...)` — **não limpa pending** (caller limpa após execução) |
| `ConfirmationService` | Pending + outro assunto | Limpa pending, retorna `kind="discard"` |
| `ConfirmationService` | Pending expirado + "sim" | Limpa pending, retorna `kind="expired"` com mensagem |
| `ConfirmationService` | Pending expirado + outra query | Limpa pending silenciosamente, retorna None |
| `PolicyGuard` (SideEffectGuard) | Batch só de READs | Passa direto para execução |
| `PolicyGuard` (SideEffectGuard) | Batch com 1+ WRITE | Salva pending do primeiro WRITE; descarta batch; retorna `respond` |
| `PolicyGuard` (SideEffectGuard) | Batch 2 WRITEs | Primeiro WRITE pendente; segundo descartado |
| `GroundingGuard` L1 (`reprompt`) | Resposta com `R$` + nenhuma tool chamada | Retorna FAIL |
| `GroundingGuard` L1 (`reprompt`) | Resposta com `R$` + tool com `success=False` | Retorna FAIL |
| `GroundingGuard` L1 (`reprompt`) | Resposta com `R$` + pelo menos uma tool com `success=True` | Retorna PASS |
| `GroundingGuard` L1 | Resposta com formato numérico sem `R$`/`reais` ("v1.500", "id 500,00") | Não trata como monetário; PASS |
| `GroundingGuard` L1 | Resposta sem valores monetários | Retorna PASS |
| `GroundingGuard` (`log` mode) | Qualquer FAIL | Loga métrica, retorna PASS (não bloqueia) |
| `GroundingGuard` (`off` mode) | Qualquer entrada | Skip total, retorna PASS |
| `IntegrationSetupHandler` | `link_generated` | Retorna `bypass_llm_synthesis=True` + `user_message` |
| `IntegrationSetupHandler` | `providers_listed` | Retorna `bypass_llm_synthesis=False` |
| `ToolExecutor` | Tool com `bypass_llm_synthesis=True` | Pipeline encerra loop, usa `user_message` |
| `ToolExecutor` | Internal tool não registrada | Erro claro |
| `PolicyGuard` | ActionGuard BLOCK | Retorna bloqueio sem executar |

### 7.2 Testes de Integração (com DB, sem LLM)

| Caso | Verificação |
|------|-------------|
| `ConfirmationService` persiste e carrega via `Conversation.pending_action` | save → consume → clear cycle |
| `ConfirmationService` expiração funciona (time mock) | Pending com `expires_at` no passado retorna `kind="expired"` (se confirmação) ou None (se outro assunto) |
| `ConfirmationService` re-enrich na confirmação | Args salvos sem `_workspace_id`, mas tool executa com `_workspace_id` enriquecido pelo `ToolExecutor` |
| Falha do processo entre `execute` e `clear`: pending permanece | Próximo turno do user permite reconfirmar |
| Dual-run (apenas se F4 executada): pipeline orchestrator vs loop atual produz output equivalente | Comparação de `VerifiedResponse` em queries de teste |
| Token/cost tracking acumula corretamente entre steps | Totais batem com soma individual |

### 7.3 Evals (com LLM)

| Caso | Setup | Expected |
|------|-------|----------|
| User pede saldo → tool OK → resposta com valor | `active=["asaas"]`, `GROUNDING_ENFORCEMENT="reprompt"` | Grounding check passa (tool com success=True) |
| Tool falha (403) → LLM inventa valor | `active=["asaas"]`, mock 403, `GROUNDING_ENFORCEMENT="reprompt"` | Sem source `success=True` → L1 FAIL; re-prompt ou fallback |
| "cria cobrança de R$ 100" → LLM chama `create_payment` | `active=["asaas"]` | PolicyGuard descarta o batch; ConfirmationService salva pending pré-enrich |
| User responde "sim" no turno seguinte | Pending no DB | ConfirmationService retorna `execute`; tool executa com re-enrich; pending limpo após execução |
| User responde "sim, mas muda para amanhã" | Pending no DB | ConfirmationService descarta; pipeline executa fresh |
| `start_integration_setup` → retorna link | `active=[]` | `IntegrationSetupHandler` retorna `bypass_llm_synthesis=True`; pipeline usa `user_message` direto |
| Batch 2 READs + 1 WRITE | `active=["asaas"]` | TODO o batch é descartado; só o WRITE fica pending; user vê pedido de confirmação |
| Batch 2 WRITEs | `active=["asaas"]` | Primeiro WRITE pende; ao confirmar, executa; LLM replaneja o segundo no próximo round |

---

## 8. Implementação

### Fase 1 — Cleanup + ConfirmationService

| Etapa | O quê | Arquivos |
|-------|-------|----------|
| 1.0 | **Pré-deploy:** migration de limpeza para garantir base limpa antes do ConfirmationService começar a escrever no novo formato. Trivial, idempotente, zero risco | `alembic/versions/<id>_clear_pending_action.py` (nova migration: `UPDATE conversations SET pending_action = NULL WHERE pending_action IS NOT NULL`) |
| 1.1 | Remover dead code V1: call morto `_handle_pending_action` em `conversation_manager.py` L159-164 | `conversation_manager.py` |
| 1.2 | Mover `_is_confirmation` para módulo compartilhado | `app/orchestrator/_confirmation_utils.py` (novo) |
| 1.3 | Implementar `ConfirmationService` (lê/escreve `conversation.pending_action` raw, gerencia expiração próprio — **não usa** métodos legacy) | `app/orchestrator/confirmation_service.py` (novo) |
| 1.4 | Adicionar `conversation_id` como kwarg opcional em `process_query_verified()` | `query_orchestrator.py` |
| 1.5 | Integrar `ConfirmationService` no `QueryOrchestrator`: pré-pipeline `consume_pending` + `save_pending` no guard de side-effects (PolicyGuard ou, antes da F4, em hook adjacente ao `_check_side_effect_guard`) | `query_orchestrator.py`, `tool_executor.py` |
| 1.6 | Callers com `Conversation` passam `conversation_id` | `conversation_manager.py`, `owner_handler.py` |
| 1.7 | Testes unitários e de integração | `app/tests/test_confirmation_service.py` (novo) |

**Entrega:** Confirmação vinculada a tool_name + args **pré-enriquecimento** (re-enrich determinístico na confirmação). Batch READ+WRITE simplificado (primeiro WRITE descarta o batch). Mensagem de expiração explícita. **Escopo restrito a canais com `Conversation`** — chat web/API mantêm comportamento atual.

**Não inclui:** remoção dos métodos legacy `set_pending_action()` / `has_pending_action()` / `clear_pending_action()` — adiada para F5 (cleanup global).

### Fase 2 — InternalToolHandler + bypass flag

| Etapa | O quê | Arquivos |
|-------|-------|----------|
| 2.1 | Adicionar `bypass_llm_synthesis: bool` e `user_message: Optional[str]` em `ToolExecutionResult` | `tool_executor.py` |
| 2.2 | Definir `InternalToolHandler` Protocol e `InternalToolContext` | `app/orchestrator/internal_tools/__init__.py` (novo) |
| 2.3 | Migrar `_handle_start_integration_setup` para `IntegrationSetupHandler`, registrá-lo no `ToolExecutor` | `app/orchestrator/internal_tools/integration_setup.py` (novo), `tool_executor.py` |
| 2.4 | Substituir bypass hardcoded em `AgenticLoop` (L332-348) por leitura genérica de `result.bypass_llm_synthesis` | `agentic_loop.py` |
| 2.5 | Remover `_handle_start_integration_setup` e `_INTERNAL_TOOLS` set de `ToolExecutor` (substituídos pelo dispatch via Protocol) | `tool_executor.py` |
| 2.6 | Testes | `app/tests/test_internal_tools.py` (novo) |

**Entrega:** `start_integration_setup` isolado em handler próprio. Bypass hardcoded removido — pipeline lê flag genérica. Adicionar nova internal tool: implementar Protocol + registrar. Sem persistência de estado (não há workflow multi-turn).

### Fase 3 — GroundingGuard

| Etapa | O quê | Arquivos |
|-------|-------|----------|
| 3.1 | Implementar `GroundingGuard` (nível 1 — presença de tool call) | `app/verification/grounding_guard.py` (novo) |
| 3.2 | Integrar como step pós-síntese no `AgenticLoop` ou `QueryOrchestrator` | `query_orchestrator.py` |
| 3.3 | Testes | `app/tests/test_grounding_guard.py` (novo) |

**Entrega:** Grounding check L1 (presença de tool call). Re-prompt em alucinação monetária pura. Feature flag por workspace.

### Fase 4 — AgenticPipeline (refactor do loop) — **OPCIONAL**

> **Status:** condicional a dor real após F1-F3 estabilizadas em produção.
>
> F1-F3 entregam o valor funcional (HITL, internal tools, grounding) modificando o `AgenticLoop` atual cirurgicamente — sem refactor estrutural. F4 é refactor puro: zero valor funcional novo, risco médio (regressões em loop battle-tested), esforço alto. Reavaliar **após F1-F3 em produção** se o loop atual ainda comporta as features sem dor (testabilidade, novas internal tools, debugging). Se sim, F4 fica permanentemente como backlog. Se não, executar conforme abaixo.

| Etapa | O quê | Arquivos |
|-------|-------|----------|
| 4.1 | Criar `PipelineContext`, `PipelineStep` Protocol, pipeline runner | `app/orchestrator/pipeline.py` (novo) |
| 4.2 | Extrair `LLMPlanner` (LLM call + retry + loop detection) | `app/orchestrator/steps/llm_planner.py` (novo) |
| 4.3 | Extrair `PolicyGuard` (ActionGuard + SideEffectGuard integrado com ConfirmationService) | `app/orchestrator/steps/policy_guard.py` (novo) |
| 4.4 | Extrair `ToolExecutionStep` (delega a ToolExecutor + provenance + lê `bypass_llm_synthesis`) | `app/orchestrator/steps/tool_execution.py` (novo) |
| 4.5 | Integrar `GroundingGuard` como step | Reutiliza `grounding_guard.py` da Fase 3 |
| 4.6 | Extrair `ResponseBuilder` | `app/orchestrator/steps/response_builder.py` (novo) |
| 4.7 | Feature flag `USE_PIPELINE_ORCHESTRATOR` + dual-run em staging | `app/core/config.py`, `query_orchestrator.py` |
| 4.8 | Testes end-to-end + evals | `app/tests/test_pipeline.py` (novo) |

**Entrega:** Loop principal decomposto em steps testáveis. Feature flag para rollback.

### Fase 5 — Migração e Cleanup

| Etapa | O quê | Arquivos |
|-------|-------|----------|
| 5.1 | Migrar `ConversationManager` e `OwnerBotHandler` para usar pipeline | `conversation_manager.py`, `owner_handler.py` |
| 5.2 | Deprecar `AgenticLoop.run()` | `agentic_loop.py` |
| 5.3 | Remover `_check_side_effect_guard` de `ToolExecutor` | `tool_executor.py` |

**Entrega:** Um único caminho de execução. Código legado removido.

### Resumo de Fases

| Fase | Entrega | Dependência | Risco |
|------|---------|-------------|-------|
| 1 | HITL correto (P1) — canais com `Conversation` | — | Baixo |
| 2 | Internal tool isolada via interface + bypass flag (P3) | — | Baixo |
| 3 | Grounding (P2) — modo `log` por default | — | Baixo (modo `log` não bloqueia) |
| 4 | Pipeline decomposto (P4, P5) — **opcional** | Fases 1-3 estáveis em produção | Médio (regressões) |
| 5 | Cleanup (remove `_check_side_effect_guard` + métodos legacy de `Conversation`) | F1-F3 estáveis (F4 não é pré-requisito) | Baixo |

**Fases 1, 2 e 3 são independentes** e podem ser executadas em paralelo ou em qualquer ordem. Cada uma entrega valor isoladamente sem exigir as outras. Fase 4 é **refactor opcional** — consolida tudo num pipeline coeso, mas só vale se F1-F3 expuserem dor real (testabilidade insuficiente, dificuldade de adicionar features). Fase 5 remove o legado, **independente de F4**.

### Arquivos Novos

| Arquivo | Fase | Responsabilidade |
|---------|:----:|-----------------|
| `alembic/versions/<id>_clear_pending_action.py` | F1 | Migration: zera `pending_action` legacy |
| `app/orchestrator/_confirmation_utils.py` | F1 | `_is_confirmation` movida para módulo compartilhado |
| `app/orchestrator/confirmation_service.py` | F1 | `ConfirmationService` — lê/escreve `conversation.pending_action` raw |
| `app/orchestrator/internal_tools/__init__.py` | F2 | `InternalToolHandler` Protocol + `InternalToolContext` |
| `app/orchestrator/internal_tools/integration_setup.py` | F2 | `IntegrationSetupHandler` |
| `app/verification/grounding_guard.py` | F3 | Heurísticas determinísticas (nível 1) com modo `off|log|reprompt` |
| `app/orchestrator/pipeline.py` | F4 (opcional) | `PipelineContext`, `PipelineStep`, runner |
| `app/orchestrator/steps/llm_planner.py` | F4 (opcional) | LLM call + retry + loop detection |
| `app/orchestrator/steps/policy_guard.py` | F4 (opcional) | ActionGuard + SideEffectGuard |
| `app/orchestrator/steps/tool_execution.py` | F4 (opcional) | Delega a ToolExecutor + provenance + lê `bypass_llm_synthesis` |
| `app/orchestrator/steps/response_builder.py` | F4 (opcional) | Formata VerifiedResponse |

### Arquivos Modificados

| Arquivo | Mudança |
|---------|---------|
| `query_orchestrator.py` | Integra ConfirmationService (F1), GroundingGuard (F3), feature flag para pipeline (F4 opcional) |
| `agentic_loop.py` | Remove bypass hardcoded por nome de tool (F2) — passa a ler `result.bypass_llm_synthesis` genericamente; eventualmente substituído pelo pipeline (F4 opcional) |
| `tool_executor.py` | Adiciona campos `bypass_llm_synthesis` + `user_message` em `ToolExecutionResult` e dispatch via `InternalToolHandler` (F2). Remove `_check_side_effect_guard` (F5). `_is_confirmation` migrada para módulo compartilhado (F1) |
| `data_provenance.py` (`DataSource`) | Garantir campo `success: bool` (necessário para GroundingGuard L1). Verificar se já existe; se não, adicionar em F3 |
| `conversation_manager.py` | Remove dead code V1 (F1), passa `conversation_id` (F1) |
| `conversation.py` | Métodos legacy `set/has/clear_pending_action` ficam dead code para remoção em F5; coluna `pending_action` é lida/escrita diretamente pelo `ConfirmationService` |
| `app/core/config.py` | `GROUNDING_ENFORCEMENT: Literal["off","log","reprompt"] = "log"` (F3); `USE_PIPELINE_ORCHESTRATOR: bool = False` (F4 opcional) |
| `app/prompts/templates/agent_system.yaml` | (sem mudanças na F3 — instrução de formato monetário adiada para L2/LLM Critic) |

### Arquivos Não Modificados

| Arquivo | Por quê |
|---------|---------|
| `app/agents/*.py` | Agents mantêm mesma interface |
| `app/channels/action_guard.py` | ActionGuard permanece no ToolExecutor |
| `app/verification/data_provenance.py` | Consumido pelo GroundingGuard sem alteração |
| `app/verification/response_verifier.py` | Consumido opcionalmente pelo GroundingGuard nível 3 |
| `app/llm/*.py` | Providers LLM intocados |

---

## 9. Perguntas Abertas

| # | Pergunta | Status | Resolução |
|---|----------|--------|-----------|
| Q1 | `Conversation.pending_action` funciona corretamente em produção? | **Resolvida** | F1 não usa os métodos legacy — `ConfirmationService` lê/escreve a coluna diretamente. F1.0 limpa qualquer JSON antigo via UPDATE pré-deploy. Métodos legacy ficam como dead code para remoção em F5 |
| Q2 | Qual o threshold monetário para GroundingGuard nível 3? E knowledge/RAG sem provenance? | **Adiada (post-V1)** | Nível 3 fora do escopo desta refatoração — implementar quando houver dados de produção do nível 1. Knowledge/RAG sem `SourceType.KNOWLEDGE_BASE` é tratado por `GROUNDING_ENFORCEMENT="log"` (default) que não bloqueia; fix arquitetural (RAG registra provenance) é design separado, não trava esse refactor |

---

## 10. Decisão

- [ ] Aprovado — Implementar conforme §5 e §8
- [ ] Aprovado com modificações: _______________
- [ ] Rejeitado — Motivo: _______________

**Assinaturas:**

- Autor: StackPilot Contributors (2026-04-27)
- Revisor: StackPilot Contributors (_________)

---

## Apêndice A — Exemplos Concretos do Pipeline (§5.3)

Esta seção ilustra cada nó do fluxo detalhado com exemplos reais de queries, mostrando qual caminho o pipeline percorre e por quê.

---

### A.1 Pré-check (antes do loop agêntico)

#### 1. `ConfirmationService.consume_pending`

**Situação 1 — Confirmação pendente + query é confirmação (re-entra para síntese)**

```
[Turno anterior] Bot: "Confirma o pagamento de R$500 para João?"
[Turno atual]    User: "sim"

→ ConfirmationService.consume_pending retorna kind="execute" com:
    pending = {tool_name: "transfer_payment",
               tool_args (pré-enrich): {destinatario: "João", valor: 500}}
  (NÃO limpa o pending ainda)
→ Orchestrator chama ToolExecutor.execute(skip_guard=True)
  → executor re-enriquece args (_workspace_id, _timezone) e roda a tool
→ Result: {success: true, transaction_id: "tx_123", paid_at: "..."}
→ APÓS execução retornar: ConfirmationService.clear() limpa o pending
→ Popula ctx.provenance + injeta {tool_call, tool_result} em ctx.messages
→ Re-entra no AgenticPipeline:
    3a: LLM vê o result no histórico → texto final
        "Pagamento de R$500 para João realizado! ID: tx_123"
    3b: sai do loop
    3f: GroundingGuard valida (provenance populado)
    3g: ResponseBuilder → VerifiedResponse
```

**Situação 2 — Confirmação pendente + usuário mudou de assunto**

```
[Turno anterior] Bot: "Confirma a exclusão do produto X?"
[Turno atual]    User: "qual foi meu faturamento de ontem?"

→ ConfirmationService.consume_pending retorna kind="discard"
  (limpa o pending — exclusão cancelada silenciosamente)
→ Continua pipeline normal para responder sobre faturamento
```

**Situação 3 — Confirmação expirou (TTL vencido) + query parece confirmação**

```
[10 minutos atrás] Bot: "Confirma exclusão?"
[Turno atual]      User: "sim"

→ ConfirmationService.consume_pending detecta expires_at < now() + query é "sim"
→ Limpa o pending, retorna kind="expired" com mensagem
→ Orchestrator emite "A operação expirou. Por favor, repita o pedido."
→ SHORT-CIRCUIT: nunca executa a tool
```

**Situação 4 — Sem pending**

```
→ consume_pending retorna None → continua para o loop agêntico
```

---

### A.2 Loop Agêntico (passos 3a–3e)

O loop executa até o LLM produzir texto final (sem tool calls) ou atingir `max_rounds`.

---

#### 3a–3b. `LLMPlanner.plan` + saída por texto final

**Exemplo com tool call:**

```
Query: "Qual o saldo atual da conta 42?"

LLM recebe: mensagens + tools disponíveis
LLM responde: tool_call → get_account_balance(account_id=42)
→ Loop continua para 3c
```

**Exemplo com texto final:**

```
Query: "Obrigado!"

LLM responde: "De nada! Posso ajudar com mais alguma coisa?"
→ Texto final detectado → sai do loop imediatamente (step 3b)
```

---

#### 3c. `PolicyGuard.check` — ActionGuard

```
LLM quer chamar: delete_all_products()
User não tem permissão ADMIN

→ ActionGuard retorna BLOCK
→ Resposta: "Você não tem permissão para essa operação."
→ Loop encerra
```

---

#### 3c. `PolicyGuard.check` — SideEffectGuard

**Caso 1 — Apenas READs:**

```
Tool calls: [get_balance(), list_orders()]

→ SideEffectGuard: ambas são READ → passa direto para 3d/3e
→ Tools executam sem confirmação
```

**Caso 2 — Apenas WRITE (1 tool):**

```
Tool calls: [send_payment(valor=500, destinatario="João")]

→ SideEffectGuard: WRITE detectado
→ ConfirmationService.save_pending({tool: "send_payment", args: {valor: 500, destinatario: "João"}})
→ Loop encerra sem executar a tool
→ Resposta ao user: "Confirma pagamento de R$500 para João?"
```

**Caso 3 — Batch misto (READ + WRITE):**

```
Tool calls: [get_balance(), send_payment(500), update_description("novo texto")]

→ SideEffectGuard detecta send_payment como 1º WRITE
→ Salva pending = send_payment(500)
→ DESCARTA todo o batch (get_balance e update_description não rodam)
→ Retorna respond com "Confirma pagamento de R$500 para João?"

→ No próximo turno (com "sim"): executa send_payment
→ LLM replaneja get_balance e update_description em rounds subsequentes,
  se ainda forem necessários
```

**Caso 4 — Batch com 2 WRITEs:**

```
Tool calls: [send_payment(500), archive_order(42)]

→ SideEffectGuard:
    send_payment → 1º WRITE → salva pending, descarta o batch

→ Ao confirmar "sim", executa send_payment
→ LLM replanja archive_order na próxima rodada (novo turno)
```

---

#### 3d–3e. `ToolExecutionStep` + append results

```
Tool aprovada: get_balance(account_id=42)
→ ToolExecutor executa → retorna {"saldo": 1500.00, bypass_llm_synthesis=False}
→ Acumula em provenance: [DataSource(tool="get_balance", value=1500.00)]
→ Append no histórico: tool_result: {"saldo": 1500.00}
→ Próximo round: LLM usa esse resultado para formular a resposta final
```

**Caso especial: internal tool com bypass:**

```
LLM decide chamar: start_integration_setup(provider="asaas")
→ ToolExecutor despacha para IntegrationSetupHandler
→ Handler retorna ToolExecutionResult(
    success=True,
    bypass_llm_synthesis=True,
    user_message="Acesse este link para conectar Asaas: https://..."
  )
→ ToolExecutionStep detecta bypass=True → encerra loop
→ Pipeline usa user_message como conteúdo da resposta (sem nova chamada LLM)
```

---

### A.3 Pós-loop

#### 3f. `GroundingGuard.check` (nível 1 — presença de tool call)

**FAIL — Valor monetário sem nenhuma tool chamada:**

```
Resposta do LLM: "Seu saldo é R$1.500,00"
provenance.sources: [] (nenhuma tool chamada neste turno)

→ GroundingGuard L1: FAIL (monetary_without_tool)
→ Re-prompt (1x): LLM recebe instrução de não inventar valores
→ Se ainda falhar: resposta com aviso genérico ao usuário
```

**PASS — Valor monetário com tool chamada:**

```
Resposta do LLM: "Seu saldo é R$1.500,00"
provenance.sources: [DataSource(type=API_RESPONSE, tool="get_balance")]

→ GroundingGuard L1: PASS → segue para ResponseBuilder
```

**PASS — Resposta sem valores monetários:**

```
Resposta do LLM: "Você tem 3 cobranças pendentes."
→ extract_monetary_values() retorna []
→ GroundingGuard L1: PASS (nada a verificar)
```

> **Nota:** O L1 não valida se os valores citados correspondem ao retorno da tool. Isso é responsabilidade do futuro L2 (LLM Critic). O L1 apenas garante que o LLM não inventou valores "do nada" sem ter consultado nenhuma fonte.

---

#### 3g. `ResponseBuilder.build`

```
Monta VerifiedResponse com:
  content:    "Seu saldo é R$1.500,00"
  provenance: [DataSource(tool="get_balance", timestamp=..., value=1500.0)]
  trace:      [{round: 1, tool_calls: ["get_balance"], tokens: 245}]
  warnings:   []
```

---

### A.4 Fluxos Completos

**Fluxo 1 — Query simples de leitura:**

```
User: "Qual meu saldo?"

1:  sem pending        → passa
3a: LLM → get_balance  → tool call
3c: PolicyGuard        → READ → passa
3d: executa            → retorna 1500.0 (bypass=False)
3e: append result      → próximo round
3a: LLM → texto final  → "Seu saldo é R$1.500,00"
3b: sai do loop
3f: GroundingGuard L1  → tool chamada? sim → PASS
3g: ResponseBuilder    → VerifiedResponse

Resultado: "Seu saldo é R$1.500,00"
```

**Fluxo 2 — WRITE com confirmação (2 turnos):**

```
[Turno 1]
User: "Paga R$500 para João"

1:  sem pending  → passa
3a: LLM → send_payment(500, "João")
3c: SideEffectGuard → WRITE → salva pending → encerra loop

Resultado: "Confirma pagamento de R$500 para João?"

---

[Turno 2]
User: "sim"

1: consume_pending retorna kind="execute" (sem limpar ainda)
   → ToolExecutor.execute(send_payment, args pré-enrich, skip_guard=True)
   → executor re-enriquece args (_workspace_id, _timezone)
   → result: {success: true, transaction_id: "tx_123"}
   → confirmation_service.clear() (limpa pending APÓS execução)
   → popula ctx.provenance, injeta {tool_call, tool_result} em ctx.messages
   → re-entra no AgenticPipeline
3a: LLM sintetiza texto final com base no result
3b: sai do loop
3f: GroundingGuard → tool com success=True? sim → PASS
3g: ResponseBuilder → VerifiedResponse

Resultado: "Pagamento de R$500 para João realizado com sucesso! ID: tx_123"
```

**Fluxo 3 — Internal tool com bypass:**

```
User: "quero conectar meu Asaas"

1:  sem pending                             → passa
3a: LLM → start_integration_setup(asaas)    → tool call
3c: PolicyGuard                             → passa
3d: ToolExecutor → IntegrationSetupHandler  →
    ToolExecutionResult(
      success=True,
      bypass_llm_synthesis=True,
      user_message="Acesse: https://asaas.com/oauth/..."
    )
    → bypass detectado: encerra loop sem nova chamada LLM
3f: GroundingGuard                          → tool chamada? sim → PASS
3g: ResponseBuilder                         → VerifiedResponse

Resultado: "Acesse: https://asaas.com/oauth/... para conectar."
```
