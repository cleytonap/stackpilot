# Design Document: Agentic Loop para Multi-Turn Tool Calls

**Autor:** Claude
**Data:** 2026-02-09
**Status:** Implementado
**Revisores:** StackPilot Contributors

---

## 1. Contexto e Problema

### 1.1 Situação Atual

O `QueryOrchestrator` atual suporta apenas **uma rodada** de tool calls:

```
User Query → LLM → Tool Calls (paralelos) → LLM → Response
```

Isso funciona bem para cenários onde o LLM pode pedir todas as tools necessárias de uma vez (ex: Asaas `list_payments` + `get_statistics`).

### 1.2 Problema Identificado

Alguns fluxos requerem **múltiplas rodadas sequenciais** de tool calls, onde o resultado de uma tool é necessário para parametrizar a próxima:

```
User: "Liste meus eventos no calendário Stack Pilot testes"

Rodada 1:
  LLM → list_calendars() → {calendars: [{id: "abc123", name: "Stack Pilot testes"}]}

Rodada 2:
  LLM → list_events(calendar_id="abc123") → {events: [...]}

Rodada 3:
  LLM → Response final para o usuário
```

**Evidência:** Nos testes do Google Calendar, 7 de 10 testes falharam porque o agente parou após a primeira rodada de tools.

### 1.3 Requisitos Funcionais

| ID | Requisito | Prioridade |
|----|-----------|------------|
| RF1 | Suportar múltiplas rodadas de tool calls | Must |
| RF2 | Limitar número máximo de rodadas (evitar loops infinitos) | Must |
| RF3 | Permitir que LLM se recupere de erros de tools | Should |
| RF4 | Manter compatibilidade com fluxos existentes (Asaas, etc.) | Must |
| RF5 | Rastrear todas as tool calls no trace/provenance | Must |

### 1.4 Requisitos Não-Funcionais

| ID | Requisito | Métrica |
|----|-----------|---------|
| RNF1 | Latência aceitável | < 30s para 5 rodadas |
| RNF2 | Testabilidade | Cobertura > 80% |
| RNF3 | Observabilidade | Logs estruturados por rodada |
| RNF4 | Configurabilidade | max_rounds configurável |

---

## 2. Alternativas de Design

### 2.1 Alternativa A: Loop Inline no QueryOrchestrator

**Descrição:** Adicionar um `while` loop diretamente no método `process_query_verified`.

```python
# query_orchestrator.py

async def process_query_verified(self, user, query, max_rounds=5):
    messages = self._build_messages(query)
    tools = self._get_available_tools(user)

    round_count = 0
    while round_count < max_rounds:
        round_count += 1

        response = await self.llm.generate(messages, tools=tools)

        if not response.tool_calls:
            return self._create_response(response.content, ...)

        # Execute tools and append to messages
        results = await self._execute_tool_calls(user, response.tool_calls)
        messages = self._append_tool_results(messages, response, results)

    # Max rounds reached
    return self._create_response(...)
```

**Diagrama:**

```
┌─────────────────────────────────────────────────┐
│            QueryOrchestrator                     │
│  ┌─────────────────────────────────────────┐    │
│  │       process_query_verified()          │    │
│  │  ┌─────────────────────────────────┐    │    │
│  │  │   while loop (max_rounds)       │    │    │
│  │  │   - llm.generate()              │    │    │
│  │  │   - _execute_tool_calls()       │    │    │
│  │  │   - _append_tool_results()      │    │    │
│  │  └─────────────────────────────────┘    │    │
│  └─────────────────────────────────────────┘    │
└─────────────────────────────────────────────────┘
```

---

### 2.2 Alternativa B: Classe AgenticLoop Separada

**Descrição:** Extrair a lógica de loop para uma classe dedicada que encapsula o comportamento de múltiplas rodadas.

```python
# agentic_loop.py

@dataclass
class LoopConfig:
    max_rounds: int = 5
    timeout_per_round_ms: int = 10000
    retry_on_error: bool = True

@dataclass
class LoopResult:
    content: str
    tool_calls: List[str]
    rounds_executed: int
    trace: List[Dict]
    provenance: DataProvenance

class AgenticLoop:
    def __init__(
        self,
        llm: BaseLLMProvider,
        tool_executor: ToolExecutor,
        config: LoopConfig = None
    ):
        self.llm = llm
        self.tool_executor = tool_executor
        self.config = config or LoopConfig()

    async def run(
        self,
        messages: List[LLMMessage],
        tools: List[Dict]
    ) -> LoopResult:
        """Execute the agentic loop until completion or max rounds."""
        ...

    def _should_continue(self, response, round_count) -> bool:
        """Decide if loop should continue."""
        ...

    def _handle_error(self, error, round_count) -> ErrorAction:
        """Decide how to handle tool execution errors."""
        ...


# tool_executor.py

class ToolExecutor:
    """Executes tool calls and tracks provenance."""

    def __init__(self, agent_registry: AgentRegistry, db: Session):
        self.registry = agent_registry
        self.db = db

    async def execute(
        self,
        user: User,
        tool_calls: List[ToolCall]
    ) -> Tuple[List[Dict], DataProvenance]:
        """Execute tools and return results with provenance."""
        ...


# query_orchestrator.py (refatorado)

class QueryOrchestrator:
    def __init__(self, llm, agent_registry, db):
        self.llm = llm
        self.tool_executor = ToolExecutor(agent_registry, db)
        self.agentic_loop = AgenticLoop(llm, self.tool_executor)

    async def process_query_verified(self, user, query):
        messages = self._build_messages(query)
        tools = self._get_available_tools(user)

        result = await self.agentic_loop.run(messages, tools)

        return create_verified_response(
            content=result.content,
            provenance=result.provenance,
            tool_calls=result.tool_calls,
            trace=result.trace
        )
```

**Diagrama:**

```
┌─────────────────────────────────────────────────────────────┐
│                    QueryOrchestrator                         │
│  - _build_messages()                                         │
│  - _get_available_tools()                                    │
│  - process_query_verified() ─────────────┐                   │
└──────────────────────────────────────────│───────────────────┘
                                           │
                                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      AgenticLoop                             │
│  - run()                                                     │
│  - _should_continue()                                        │
│  - _handle_error()                                           │
│                          │                                   │
│                          ▼                                   │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  while should_continue:                              │    │
│  │    response = llm.generate()                         │    │
│  │    if response.tool_calls:                           │    │
│  │      results = tool_executor.execute()               │    │
│  │      messages.append(results)                        │    │
│  └─────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────│───────────────────┘
                                           │
                                           ▼
┌─────────────────────────────────────────────────────────────┐
│                     ToolExecutor                             │
│  - execute()                                                 │
│  - _get_credentials()                                        │
│  - _track_provenance()                                       │
└─────────────────────────────────────────────────────────────┘
```

---

### 2.3 Alternativa C: Strategy Pattern com LoopStrategy

**Descrição:** Usar o padrão Strategy para permitir diferentes comportamentos de loop, mantendo o `QueryOrchestrator` como façade.

```python
# loop_strategies.py

class LoopStrategy(ABC):
    """Base strategy for controlling the agentic loop."""

    @abstractmethod
    async def execute(
        self,
        llm: BaseLLMProvider,
        messages: List[LLMMessage],
        tools: List[Dict],
        tool_executor: Callable
    ) -> LoopResult:
        pass


class SingleRoundStrategy(LoopStrategy):
    """Original behavior: one round of tool calls."""

    async def execute(self, llm, messages, tools, tool_executor):
        response = await llm.generate(messages, tools=tools)

        if response.tool_calls:
            results = await tool_executor(response.tool_calls)
            # One more LLM call to format response
            messages = append_results(messages, response, results)
            final = await llm.generate(messages, tools=None)
            return LoopResult(content=final.content, rounds=1, ...)

        return LoopResult(content=response.content, rounds=0, ...)


class MultiRoundStrategy(LoopStrategy):
    """Multi-turn agentic loop with configurable max rounds."""

    def __init__(self, max_rounds: int = 5):
        self.max_rounds = max_rounds

    async def execute(self, llm, messages, tools, tool_executor):
        rounds = 0
        all_tool_calls = []

        while rounds < self.max_rounds:
            rounds += 1
            response = await llm.generate(messages, tools=tools)

            if not response.tool_calls:
                return LoopResult(
                    content=response.content,
                    rounds=rounds,
                    tool_calls=all_tool_calls
                )

            all_tool_calls.extend([tc.name for tc in response.tool_calls])
            results = await tool_executor(response.tool_calls)
            messages = append_results(messages, response, results)

        # Force final response
        final = await llm.generate(messages, tools=None)
        return LoopResult(content=final.content, rounds=rounds, ...)


class AdaptiveStrategy(LoopStrategy):
    """Adapts behavior based on error rate and latency."""

    def __init__(self, max_rounds=5, error_threshold=0.5):
        self.max_rounds = max_rounds
        self.error_threshold = error_threshold

    async def execute(self, llm, messages, tools, tool_executor):
        # Tracks errors and adapts behavior
        ...


# query_orchestrator.py

class QueryOrchestrator:
    def __init__(self, llm, agent_registry, db, loop_strategy=None):
        self.llm = llm
        self.registry = agent_registry
        self.db = db
        self.loop_strategy = loop_strategy or MultiRoundStrategy()

    async def process_query_verified(self, user, query):
        messages = self._build_messages(query)
        tools = self._get_available_tools(user)

        result = await self.loop_strategy.execute(
            llm=self.llm,
            messages=messages,
            tools=tools,
            tool_executor=lambda tc: self._execute_tool_calls(user, tc)
        )

        return create_verified_response(...)
```

**Diagrama:**

```
┌─────────────────────────────────────────────────────────────┐
│                    QueryOrchestrator                         │
│                          │                                   │
│                          ▼                                   │
│              loop_strategy.execute()                         │
└──────────────────────────│───────────────────────────────────┘
                           │
           ┌───────────────┼───────────────┐
           │               │               │
           ▼               ▼               ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ SingleRound  │  │ MultiRound   │  │  Adaptive    │
│  Strategy    │  │  Strategy    │  │  Strategy    │
│              │  │              │  │              │
│ (1 rodada)   │  │ (N rodadas)  │  │ (dinâmico)   │
└──────────────┘  └──────────────┘  └──────────────┘
```

---

## 3. Análise Comparativa

### 3.1 Matriz de Avaliação

| Critério | Peso | Alt. A (Inline) | Alt. B (AgenticLoop) | Alt. C (Strategy) |
|----------|------|-----------------|----------------------|-------------------|
| **Simplicidade** | 20% | ⭐⭐⭐⭐⭐ (5) | ⭐⭐⭐ (3) | ⭐⭐ (2) |
| **Separação de Concerns** | 20% | ⭐⭐ (2) | ⭐⭐⭐⭐⭐ (5) | ⭐⭐⭐⭐ (4) |
| **Testabilidade** | 20% | ⭐⭐ (2) | ⭐⭐⭐⭐⭐ (5) | ⭐⭐⭐⭐ (4) |
| **Escalabilidade** | 15% | ⭐⭐ (2) | ⭐⭐⭐⭐ (4) | ⭐⭐⭐⭐⭐ (5) |
| **Manutenibilidade** | 15% | ⭐⭐⭐ (3) | ⭐⭐⭐⭐ (4) | ⭐⭐⭐ (3) |
| **Risco de Implementação** | 10% | ⭐⭐⭐⭐⭐ (5) | ⭐⭐⭐ (3) | ⭐⭐ (2) |
| **Score Ponderado** | 100% | **3.05** | **4.15** | **3.45** |

### 3.2 Análise Detalhada por Critério

#### Simplicidade

- **A (Inline):** Menor mudança, fácil de entender, não introduz novas abstrações.
- **B (AgenticLoop):** Nova classe, mas com responsabilidade clara e bem definida.
- **C (Strategy):** Múltiplas classes, padrão de design que requer familiaridade.

#### Separação de Concerns

- **A (Inline):** `process_query_verified` fica ainda mais sobrecarregado (já faz message building, tool execution, provenance tracking, E agora loop control).
- **B (AgenticLoop):** Clara separação: Orchestrator monta contexto, Loop executa iterações, ToolExecutor executa tools.
- **C (Strategy):** Boa separação, mas a estratégia precisa conhecer detalhes de execução de tools.

#### Testabilidade

- **A (Inline):** Difícil testar o loop isoladamente. Testes precisam mockar LLM e tools juntos.
- **B (AgenticLoop):** `AgenticLoop` pode ser testado com mocks de LLM e ToolExecutor. Cada componente testável isoladamente.
- **C (Strategy):** Strategies testáveis isoladamente, mas o acoplamento com tool_executor como callable dificulta.

#### Escalabilidade

- **A (Inline):** Difícil adicionar novos comportamentos (retry strategies, rate limiting, etc.).
- **B (AgenticLoop):** Extensível via composição. Pode adicionar decorators ou hooks.
- **C (Strategy):** Máxima flexibilidade. Novos comportamentos = novas strategies.

#### Manutenibilidade

- **A (Inline):** Código concentrado em um lugar, fácil de encontrar, mas difícil de modificar sem afetar outras partes.
- **B (AgenticLoop):** Mudanças no loop não afetam o orchestrator. Responsabilidades claras.
- **C (Strategy):** Múltiplos arquivos para manter. Pode gerar confusão sobre qual strategy usar.

#### Risco de Implementação

- **A (Inline):** Baixo risco. Mudança localizada, fácil de reverter.
- **B (AgenticLoop):** Risco médio. Refatoração moderada, novos arquivos/classes.
- **C (Strategy):** Risco alto. Mais mudanças, mais pontos de falha, precisa definir interface estável.

---

## 4. Considerações Adicionais

### 4.1 Error Handling

Todas as alternativas precisam tratar:

1. **Tool retorna erro:** LLM recebe erro e decide (retry diferente, reportar, etc.)
2. **Timeout de rodada:** Interromper e retornar melhor esforço
3. **Loop infinito:** LLM fica pedindo mesma tool repetidamente

**Proposta para B:**

```python
class AgenticLoop:
    async def run(self, messages, tools):
        recent_tool_calls = []  # Track last N tool calls

        for round in range(self.config.max_rounds):
            response = await self._execute_round(messages, tools)

            if not response.tool_calls:
                return self._finalize(response)

            # Detect infinite loop
            current_calls = [tc.name for tc in response.tool_calls]
            if self._is_repetitive(current_calls, recent_tool_calls):
                logger.warning("Detected repetitive tool calls, breaking loop")
                break

            recent_tool_calls.append(current_calls)
            ...
```

### 4.2 Observabilidade

```python
# Structured logging por rodada
logger.info("agentic_loop.round", extra={
    "round": round_count,
    "tool_calls": [tc.name for tc in response.tool_calls],
    "elapsed_ms": elapsed,
    "user_id": user.id
})
```

### 4.3 Compatibilidade com Streaming

O design atual assume resposta completa. Para streaming futuro:

- **A:** Difícil adaptar
- **B:** `AgenticLoop.run()` pode retornar `AsyncGenerator`
- **C:** Strategy pode ter variante `StreamingMultiRoundStrategy`

---

## 5. Recomendação

### Escolha: Alternativa B - AgenticLoop Separada

**Justificativa:**

1. **Melhor score ponderado (4.15)** considerando todos os critérios.

2. **Separation of Concerns clara:**
   - `QueryOrchestrator`: Monta contexto (messages, tools, credentials)
   - `AgenticLoop`: Controla o fluxo de iterações
   - `ToolExecutor`: Executa tools e rastreia provenance

3. **Testabilidade superior:**
   ```python
   # Teste unitário do loop isolado
   def test_loop_stops_after_max_rounds():
       mock_llm = MockLLM(always_returns_tool_calls=True)
       mock_executor = MockToolExecutor()

       loop = AgenticLoop(mock_llm, mock_executor, LoopConfig(max_rounds=3))
       result = await loop.run(messages, tools)

       assert result.rounds_executed == 3
       assert mock_llm.call_count == 3
   ```

4. **Extensibilidade sem over-engineering:**
   - Não introduz o overhead de múltiplas strategies como C
   - Mas permite adicionar hooks/callbacks se necessário no futuro

5. **Risco moderado e controlado:**
   - Refatoração pode ser feita incrementalmente
   - Primeiro extrair `ToolExecutor`, depois `AgenticLoop`
   - Cada passo pode ser validado com testes

6. **Alinhamento com práticas de mercado:**
   - Padrão similar ao usado em LangChain (`AgentExecutor`)
   - Padrão similar ao usado em AutoGen (`ConversableAgent`)
   - Facilita onboarding de novos devs familiarizados com essas libs

### Plano de Implementação Sugerido

| Fase | Entregável | Esforço |
|------|------------|---------|
| 1 | Extrair `ToolExecutor` do `QueryOrchestrator` | Baixo |
| 2 | Criar `AgenticLoop` com loop básico | Médio |
| 3 | Adicionar error handling e loop detection | Baixo |
| 4 | Adicionar testes unitários | Médio |
| 5 | Validar com eval suite do Google Calendar | Baixo |

---

## 6. Decisão

- [x] Aprovado - Implementar Alternativa B
- [ ] Aprovado com modificações: _______________
- [ ] Rejeitado - Motivo: _______________
- [ ] Mais discussão necessária

**Assinaturas:**

- Autor: Claude (2026-02-09)
- Revisor: StackPilot Contributors (2026-02-09)

---

## 7. Implementação

### 7.1 Arquivos Criados

| Arquivo | Descrição |
|---------|-----------|
| `app/orchestrator/agentic_loop.py` | Classe `AgenticLoop` com `LoopConfig` e `LoopResult` |
| `app/orchestrator/tool_executor.py` | Classe `ToolExecutor` com `SessionContext` para enriquecimento de parâmetros |

### 7.2 Arquivos Modificados

| Arquivo | Mudança |
|---------|---------|
| `app/orchestrator/query_orchestrator.py` | Refatorado para usar `AgenticLoop` e `ToolExecutor` |
| `app/orchestrator/__init__.py` | Exporta novos componentes |

### 7.3 Configuração Implementada

```python
@dataclass
class LoopConfig:
    max_rounds: int = 5                    # Máximo de iterações
    max_retries_per_call: int = 3          # Retries para falhas de LLM
    retry_delay_seconds: float = 1.0       # Delay entre retries
    detect_repetitive_loops: bool = True   # Detectar loops infinitos
    repetitive_window_size: int = 3        # Janela para detecção
```

### 7.4 Resultados da Validação

Testes com a suite `google_calendar.jsonl`:

| Métrica | Antes | Depois |
|---------|-------|--------|
| Pass Rate | 30% | 70% |
| Casos com multi-turn | 0/10 | 7/10 |

O aumento no pass rate confirma que o loop multi-turn está funcionando corretamente para casos que requerem chamadas sequenciais (ex: `list_calendars` → `list_events`).

---

### 7.5 Melhorias Pós-Implantação (2026-03-13)

Descobertas via análise de falhas na suite `asaas_advanced`.

#### 7.5.1 — Assinatura de Detecção com Argumentos

**Problema:** `_is_repetitive_loop` comparava apenas os **nomes** das tools (`tc.name`). Cenários legítimos de multi-query com parâmetros distintos eram tratados como loop repetitivo:

```
list_payments(dateCreated_gte="2026-01-01", dateCreated_lte="2026-01-31")  →  ("asaas_sandbox_list_payments",)
list_payments(dateCreated_gte="2026-02-01", dateCreated_lte="2026-02-28")  →  ("asaas_sandbox_list_payments",)
# Falso positivo: mesmo nome, argumentos distintos → detectado como loop!
```

**Solução:** Novo método `_make_call_signature()` serializa `(tc.name, json.dumps(tc.arguments, sort_keys=True))` para cada tool call. Apenas chamadas com **exatamente os mesmos argumentos** disparam a detecção.

```python
def _make_call_signature(self, tool_calls) -> tuple:
    items = []
    for tc in tool_calls:
        args_str = json.dumps(tc.arguments, sort_keys=True) if tc.arguments else ""
        items.append((tc.name, args_str))
    return tuple(sorted(items))
```

Loop genuíno (mesma query repetida sem progresso) ainda é detectado corretamente.

#### 7.5.2 — Synthesis Call no Path `repetitive_loop`

**Problema:** Ao detectar um loop repetitivo, o código fazia:

```python
content = response.content or "Não foi possível completar a operação após várias tentativas."
```

Como o LLM estava em modo tool-call (`response.content` vazio), o fallback hardcoded era sempre emitido — **descartando todo o contexto acumulado** nas rodadas anteriores.

O path de `max_rounds` já fazia corretamente uma synthesis call (`_call_llm_with_retry(tools=None)`). O path de `repetitive_loop` era inconsistente.

**Solução:** O path `repetitive_loop` agora espelha `max_rounds`:

```python
if self._is_repetitive_loop(current_signature):
    terminated_reason = "repetitive_loop"
    if response.content:
        content = response.content
    else:
        # Força synthesis call com contexto acumulado
        final_response, retries_used = await self._call_llm_with_retry(
            messages, tools=None, retries_remaining=retries_remaining
        )
        content = final_response.content
    break
```

O LLM recebe todo o histórico de tool results e sintetiza a melhor resposta possível com os dados coletados, em vez de emitir uma mensagem genérica de erro.

### 7.6 Resiliência a Falhas de Credencial e API (2026-03-16)

Quatro bugs identificados no manejo de falhas durante o loop, causando alucinações onde o LLM afirmava ter chamado tools quando não o fez. Ver documento completo: [`credential_failure_resilience.md`](credential_failure_resilience.md).

| Bug | Arquivo(s) | Mudança |
|-----|-----------|---------|
| A — Exceção Gemini API vira terminação silenciosa | `gemini_provider.py`, `agentic_loop.py` | `finish_reason="error"` levanta `LLMCallFailedError` em `_call_llm_with_retry` (sem retry) |
| B — `role="tool"` inválido para Gemini | `gemini_provider.py`, `agentic_loop.py` | Branch Gemini separado em `_append_tool_results`; provider retorna `role="user"` |
| C — ThinkingConfig silenciado | `gemini_provider.py` | `except Exception: pass` → `logger.warning(...)` |
| D — Credencial invalidada mid-loop | `tool_executor.py`, `agentic_loop.py` | `ToolExecutionResult.invalidated_provider` + `ToolExecutionBatchResult.invalidated_providers`; loop aborta com mensagem ao usuário |

**Novo `terminated_reason`:** `"credential_invalidated"` — quando atingido, `is_failed=False` (não é falha técnica) e o conteúdo da resposta menciona o provider e sugere reconexão via `start_integration_setup`.
