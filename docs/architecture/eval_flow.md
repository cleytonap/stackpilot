# Eval Tests Architecture Overview

Este documento descreve o fluxo de execução dos testes de avaliação (evals) no **StackPilot**, com foco no modo **sandbox** que utiliza LLM e APIs reais.

## Diagrama de Fluxo Principal

```mermaid
sequenceDiagram
    participant CLI as run_evals.py
    participant ER as EvalRunner
    participant FM as FixtureManager
    participant ORCH as QueryOrchestrator
    participant LOOP as AgenticLoop
    participant EXEC as ToolExecutor
    participant LLM as LLM Provider
    participant AGENT as Agent (Asaas Sandbox)
    participant AE as AssertionEngine
    participant JUDGE as LLMJudge

    CLI->>ER: EvalRunner(mode="sandbox")
    ER->>ER: get_sandbox_orchestrator()
    Note over ER: Inicializa QueryOrchestrator real<br/>com AgenticLoop + ToolExecutor

    CLI->>ER: load_tests("asaas_only.jsonl")
    ER-->>CLI: [TestCase, TestCase, ...]

    CLI->>ER: _setup_fixture()
    ER->>FM: FixtureManager.setup()
    FM->>FM: Create User (eval_XXX@stackpilot.test)
    FM->>FM: Create Workspace + APICredential
    FM-->>ER: FixtureContext (user, workspace, credentials)

    loop Para cada TestCase
        CLI->>ER: run_test(test_case)
        ER->>ORCH: process_query_verified(user, query)

        ORCH->>ORCH: _get_available_tools(user)
        ORCH->>LOOP: run(messages, tools, user)

        Note over LOOP,LLM: Agentic Loop (multi-turn)

        loop Até max_rounds ou resposta final
            LOOP->>LLM: generate(messages, tools)
            LLM-->>LOOP: Tool Call(s) ou Resposta

            alt Se houver Tool Calls
                LOOP->>EXEC: execute(user, tool_calls)
                EXEC->>AGENT: execute_action(action, params)
                Note over AGENT: Chama API Sandbox real<br/>api-sandbox.asaas.com
                AGENT-->>EXEC: AgentResponse (data real)
                EXEC-->>LOOP: ToolExecutionBatchResult
                LOOP->>LOOP: Append results to messages
            end
        end

        LOOP-->>ORCH: LoopResult (content, provenance, trace)
        ORCH-->>ER: VerifiedResponse + Provenance

        ER->>AE: check_assertions(response, assertions)
        AE->>AE: Verificações determinísticas

        opt Se houver judge_standard ou judge_custom
            AE->>JUDGE: evaluate(response, rubric)
            JUDGE->>LLM: Avaliação semântica
            LLM-->>JUDGE: Score + Justificativa
            JUDGE-->>AE: JudgeResult
        end

        AE-->>ER: [AssertionResult, ...]
        ER-->>CLI: TestResult (passed, trace, assertions)
    end

    CLI->>ER: _teardown_fixture()
    ER->>FM: FixtureManager.teardown()
    FM->>FM: Delete Workspace (CASCADE)
    FM->>FM: Delete User

    CLI->>ER: save_detailed_results()
    Note over ER: Salva em evals/results/run_TIMESTAMP.json
```

### Multi-Turn Tool Calling nos Evals

O AgenticLoop permite que o agente faça múltiplas chamadas sequenciais de tools em uma única query. Por exemplo, para a query "Liste os eventos do meu calendário":

1. **Round 1**: `google_calendar_list_calendars` - Lista calendários disponíveis
2. **Round 2**: `google_calendar_list_events` - Lista eventos do calendário escolhido
3. **Round 3**: LLM gera resposta final formatada

O trace completo de todos os rounds é capturado no `LoopResult` e incluído nos resultados do eval.

## Componentes Principais

### 1. Entry Point ([`run_evals.py`](../../run_evals.py))
- Script CLI para execução dos testes
- Aceita parâmetros: `--mode`, `--file`, `--filter`, `--verbose`
- Coordena setup, execução e teardown

### 2. EvalRunner ([`app/eval_engine/eval_runner.py`](../../app/eval_engine/eval_runner.py))
- Orquestrador principal do sistema de evals
- Gerencia o ciclo de vida completo dos testes
- **Modo Sandbox**: Usa `QueryOrchestrator` real com LLM e APIs
- **Modo Mock**: Usa `MockOrchestrator` com respostas simuladas

### 3. FixtureManager ([`app/eval_engine/fixture_manager.py`](../../app/eval_engine/fixture_manager.py))
- Provisiona usuários efêmeros para testes isolados
- Cria `User`, `Workspace` e `APICredential` no banco
- Limpa recursos automaticamente após os testes
- **Fail-safe**: Registra `atexit` handler para crashes

### 4. AssertionEngine ([`app/eval_engine/assertions.py`](../../app/eval_engine/assertions.py))
- Avalia todas as asserções de cada teste
- **Determinísticas**: `contains`, `tool_calls_made`, `is_verified`, etc.
- **Semânticas**: Delega para `LLMJudge` quando necessário

### 5. LLMJudge ([`app/eval_engine/llm_judge.py`](../../app/eval_engine/llm_judge.py))
- Avaliação semântica usando LLM como juiz
- Suporta rubricas padrão e customizadas
- Cache de resultados para eficiência

### 6. TestCase & Results ([`app/eval_engine/test_case.py`](../../app/eval_engine/test_case.py))
- Estruturas de dados para testes e resultados
- `TestCase`: Definição do teste (input, assertions)
- `TestResult`: Resultado com trace completo e provenance

## Diagrama de Fixture Lifecycle

```mermaid
flowchart TD
    subgraph Setup["Setup Phase"]
        A[Load .suite.yaml] --> B[PrerequisiteChecker.validate]
        B --> C{Env vars OK?}
        C -->|No| D[Abort with error]
        C -->|Yes| E[Create User<br/>eval_XXX@stackpilot.test]
        E --> F[Create Workspace<br/>eval-XXX]
        F --> G[Create APICredential<br/>from TEST_MASTER_KEY_*]
        G --> H[Register atexit handler]
        H --> I[Return FixtureContext]
    end

    subgraph Execution["Test Execution"]
        I --> J[Run Tests with<br/>ephemeral user]
        J --> K[All tests use<br/>same credentials]
    end

    subgraph Teardown["Teardown Phase"]
        K --> L[Delete Workspace<br/>CASCADE: members, credentials]
        L --> M[Delete User]
        M --> N[Cleanup stale users<br/>older than 1 hour]
    end

    style Setup fill:#e1f5fe
    style Execution fill:#fff3e0
    style Teardown fill:#fce4ec
```

## Modo Sandbox vs Modo Mock

| Aspecto | Sandbox | Mock |
|---------|---------|------|
| **LLM** | Real (Claude/OpenAI) | Não usado |
| **APIs Externas** | Real (sandbox env) | Simuladas |
| **Banco de Dados** | PostgreSQL real | Não necessário |
| **Custo** | ~$0.01-0.05/teste | Zero |
| **Velocidade** | 2-10s/teste | <100ms/teste |
| **Caso de Uso** | CI/CD, validação E2E | Dev rápido, unitários |

### Inicialização por Modo

```python
# Sandbox Mode
if mode == "sandbox":
    orchestrator, db = get_sandbox_orchestrator()
    # → QueryOrchestrator real
    #   → AgenticLoop (multi-turn tool calling)
    #   → ToolExecutor (execução com provenance)
    # → LLMFactory.create_from_config()
    # → get_agent_registry()

# Mock Mode
else:
    orchestrator = MockOrchestrator()
    # → Respostas do campo mock_responses
```

## Tipos de Asserções

### Determinísticas (Rápidas, Sem Custo)

```json
{
  "assertions": {
    "contains": ["saldo", "R$"],
    "contains_any": ["disponível", "balance"],
    "not_contains": ["erro", "falha"],
    "regex_match": "R\\$\\s*[\\d.,]+",
    "tool_calls_made": ["asaas_sandbox_get_balance"],
    "tool_call_count": 1,
    "is_verified": true,
    "confidence_min": 0.9,
    "execution_time_max_ms": 5000
  }
}
```

### LLM Judge (Semânticas)

```json
{
  "assertions": {
    "judge_standard": {
      "rubrics": ["fidelidade", "completude", "alucinacao"]
    },
    "judge_custom": {
      "rubric": "O agente deve reportar o saldo quando disponível e comunicar claramente quando não estiver"
    }
  }
}
```

## Estrutura de um TestCase

```json
{
  "id": "asaas_get_balance",
  "category": "finance",
  "mode": "sandbox",
  "description": "Verifica consulta de saldo na conta Asaas",
  "input": "Quanto eu tenho de saldo disponível na minha conta?",
  "assertions": {
    "tool_calls_made": ["asaas_sandbox_get_balance"],
    "contains": ["saldo"],
    "judge_custom": {
      "rubric": "Sistema reporta saldo quando disponível; comunica indisponibilidade caso contrário"
    }
  }
}
```

## Fluxo de Execução Detalhado

```mermaid
flowchart LR
    subgraph Input
        A[JSONL Test File]
        B[.suite.yaml]
    end

    subgraph EvalRunner
        C[load_tests]
        D[_setup_fixture]
        E[run_test]
        F[_teardown_fixture]
    end

    subgraph Sandbox Orchestration
        G[QueryOrchestrator]
        G1[AgenticLoop]
        G2[ToolExecutor]
        H[LLM Provider]
        I[AsaasSandboxAgent]
    end

    subgraph Validation
        J[AssertionEngine]
        K[LLMJudge]
    end

    subgraph Output
        L[TestResult]
        M[JSON Report]
    end

    A --> C
    B --> D
    C --> E
    D --> E
    E --> G
    G --> H
    G --> I
    I -->|api-sandbox.asaas.com| EXT[(External API)]
    G --> J
    J --> K
    K --> H
    J --> L
    L --> M
    E --> F
```

## Arquivos Principais

| Categoria | Arquivo | Função |
|-----------|---------|--------|
| **Entry Point** | `run_evals.py` | CLI de execução |
| **Core** | `app/eval_engine/eval_runner.py` | Orquestrador principal |
| **Test Data** | `app/eval_engine/test_case.py` | Estruturas de dados |
| **Assertions** | `app/eval_engine/assertions.py` | Motor de validação |
| **LLM Judge** | `app/eval_engine/llm_judge.py` | Avaliação semântica |
| **Fixtures** | `app/eval_engine/fixture_manager.py` | Gestão de usuários efêmeros |
| **Prerequisites** | `app/eval_engine/prerequisite_checker.py` | Validação de env vars |
| **Suite Config** | `app/eval_engine/suite_manifest.py` | Parser de .suite.yaml |
| **Mock** | `app/eval_engine/mock_orchestrator.py` | Modo mock |
| **Test Suites** | `evals/suites/*.jsonl` | Definições de testes |
| **Suite Manifests** | `evals/suites/*.suite.yaml` | Configuração de suites |
| **Results** | `evals/results/` | Relatórios de execução |

## Variáveis de Ambiente Necessárias (Sandbox)

```bash
# LLM Provider
ANTHROPIC_API_KEY=sk-ant-...

# Database
DATABASE_URL=postgresql://user:pass@host:5432/db

# Credenciais de Teste (para fixtures)
TEST_MASTER_KEY_ASAAS=sandbox_api_key_here

# Opcional: Modelo do Judge
EVAL_JUDGE_MODEL=claude-3-haiku-20240307
```

## Estrutura do Resultado

```json
{
  "metadata": {
    "run_id": "abc123",
    "timestamp": "2026-02-09T10:30:00Z",
    "mode": "sandbox",
    "commit": "def456",
    "agent_model": "claude-opus-4-5",
    "eval_judge_model": "claude-3-haiku"
  },
  "summary": {
    "total_tests": 10,
    "passed_tests": 9,
    "failed_tests": 1,
    "pass_rate": 0.9,
    "total_execution_time_ms": 45000
  },
  "tests": [
    {
      "test_id": "asaas_get_balance",
      "passed": true,
      "execution_time_ms": 3200,
      "tool_calls_made": ["asaas_sandbox_get_balance"],
      "trace": [
        {"step": 1, "type": "user_query", "content": "..."},
        {"step": 2, "type": "tool_call", "tool": "...", "result": "..."},
        {"step": 3, "type": "assistant_response", "content": "..."}
      ],
      "assertion_results": [...],
      "provenance": {
        "sources": [...],
        "confidence_score": 0.95
      }
    }
  ]
}
```

## Data Provenance

O sistema rastreia a origem de cada dado na resposta:

```mermaid
flowchart TD
    A[VerifiedResponse] --> B{Fonte do Dado}
    B -->|API_RESPONSE| C[Dado direto da API<br/>confidence: 1.0]
    B -->|API_CALCULATED| D[Cálculo sobre dados API<br/>confidence: 0.95]
    B -->|LLM_INFERENCE| E[Inferência do LLM<br/>confidence: 0.7-0.9]
    B -->|CACHED| F[Dado em cache<br/>confidence: original]

    C --> G[DataSource Object]
    D --> G
    E --> G
    F --> G

    G --> H[provider: asaas]
    G --> I[action: get_balance]
    G --> J[raw_data: {...}]
    G --> K[timestamp: ...]
```

## Design Documents

Para detalhes sobre a arquitetura do AgenticLoop:
*   **[Agentic Loop Design](agentic_loop_design.md)**: Documento de design com análise de alternativas para o loop multi-turn de tool calling.

## Comandos de Execução

```bash
# Executar suite completa em modo sandbox
python run_evals.py --mode sandbox --file evals/suites/asaas_only.jsonl

# Executar com filtro de categoria
python run_evals.py --mode sandbox --file evals/suites/asaas_only.jsonl --filter finance

# Modo verbose (debug)
python run_evals.py --mode sandbox --file evals/suites/asaas_only.jsonl --verbose

# Modo mock (sem custos, para desenvolvimento)
python run_evals.py --mode mock --file evals/suites/asaas_only.jsonl
```
