# Sistema de Avaliacao - Fase 1 + LLM Judge

Sistema de testes de avaliacao para validar a qualidade das respostas do LLM.
Inclui assertivas deterministicas (conteudo, comportamento, proveniencia) e
avaliacao semantica via LLM-as-Judge (fidelidade, completude, alucinacao).

## Estrutura de Arquivos

```
evals/
├── suites/                 # Onde os testes moram (.jsonl)
│   ├── core.jsonl          # 8 testes baseline (com judge assertions)
│   └── core_sandbox.jsonl  # Testes para modo sandbox
├── docs/                   # Documentacao técnica
│   ├── EVAL_SYSTEM_DESIGN.md
│   ├── DESIGN_TEST_FIXTURES.md
│   └── SANDBOX_SETUP.md
├── results/                # Resultados das execucoes
│   ├── latest.json         # Ultima execucao (sumario)
│   └── run_*.json          # Resultados detalhados por execucao
├── viewer.html             # Visualizador HTML dos resultados
└── README.md               # Este arquivo

app/eval_engine/
├── __init__.py             # Exports principais
├── test_case.py            # Estruturas de dados (TestCase, Assertions, etc)
├── mock_orchestrator.py    # Orquestrador mockado
├── assertions.py           # Motor de validacao (deterministicas + LLM judge)
├── llm_judge.py            # LLM-as-Judge (fidelidade, completude, alucinacao)
├── eval_runner.py          # Executor principal
├── suite_manifest.py       # Parser de .suite.yaml (prerequisites + user)
├── fixture_manager.py      # Provisioning de usuario efemero ou existente
└── prerequisite_checker.py # Validacao fail-fast de prerequisites

app/prompts/                # Prompt Registry (versioned YAML prompts)
├── __init__.py             # Public API exports
├── models.py               # PromptVersion, PromptDefinition
├── registry.py             # PromptRegistry singleton
└── templates/              # YAML prompt files with version history
    ├── agent_system.yaml   # System prompt do orquestrador
    ├── judge_system.yaml   # System prompt do judge
    ├── judge_standard.yaml # Prompt standard (multi-criterio)
    ├── judge_custom.yaml   # Prompt de criterio custom
    └── verification.yaml   # Prompt de verificacao

run_evals.py                # Script CLI
```

## Instalação

Antes de executar os testes, instale as dependências:

```bash
cd /path/to/stackpilot/backend
pip install -r requirements.txt
```

## Uso Básico

### Executar testes (sandbox mode - padrao)

```bash
python run_evals.py
```

O modo padrao e **sandbox**, que testa o agente real com LLM e APIs.

**Importante:** Sandbox mode requer configuracao (DB, credenciais). Veja [docs/SANDBOX_SETUP.md](docs/SANDBOX_SETUP.md)

### Executar em mock mode (rapido, sem APIs reais)

```bash
python run_evals.py --mode mock
```

### Executar com mais detalhes

```bash
python run_evals.py --verbose
```

### Salvar no histórico

```bash
python run_evals.py --track-history
```

### Falhar se pass rate < 95%

```bash
python run_evals.py --fail-under 0.95
```

### Executar com usuario existente

Em vez de criar um usuario efemero, use um usuario ja cadastrado no banco:

```bash
python run_evals.py --file evals/suites/asaas_only.jsonl --user user@example.com
```

O usuario tambem pode ser fixado no `.suite.yaml`:

```yaml
description: "Asaas agent tests"
user: "user@example.com"
prerequisites:
  credentials:
    - asaas_sandbox
```

**Prioridade:** `--user` CLI > `user:` no YAML > usuario efemero (default).

Quando um usuario existente e utilizado:
- O prerequisite check e ignorado (o usuario ja tem suas credenciais no DB)
- O usuario **nao** e deletado ao final da execucao

### Executar com versao especifica de prompt

```bash
python run_evals.py --prompt-version agent_system:v1
```

## Entendendo o Modo Mock

**IMPORTANTE:** O modo mock da Fase 1 NÃO testa o agente ou backend real. Ele valida apenas a infraestrutura do sistema de avaliação.

### O que o Modo Mock Testa

✅ **Testa:**
- A infraestrutura do sistema de eval (carregamento de testes, assertions, formatação)
- Se as assertivas funcionam corretamente
- Se o output está formatado adequadamente
- Se o sistema consegue detectar falhas

❌ **NÃO Testa:**
- A lógica real do agente/LLM
- As chamadas reais à API do ASAAS
- O QueryOrchestrator de produção
- A capacidade do LLM de entender queries

### Quando Usar Mock Tests

1. **Validar o próprio sistema de eval:** Garante que o framework de testes funciona
2. **CI/CD rápido:** Execução rápida sem custos de API ou LLM
3. **Baseline para testes reais:** Estabelece estrutura antes de testar com APIs reais
4. **Detectar regressões no eval system:** Verifica se mudanças quebraram o framework

### Para Testar o Agente Real

Para validar o comportamento real do agente, você precisará de testes de integração (Fase 2+) que:
- Usem o QueryOrchestrator real
- Façam chamadas LLM reais
- Interajam com APIs reais (ou sandbox)
- Verifiquem o comportamento end-to-end

Veja `docs/EVAL_SYSTEM_DESIGN.md` para detalhes sobre modos sandbox e record & replay.

## Testes Incluídos (core.jsonl)

1. **balance_check_01** - Verificar saldo básico
2. **balance_check_02** - Verificar saldo com valor grande
3. **payment_creation_simple_01** - Criar cobrança simples
4. **payment_with_customer_01** - Criar cobrança com novo cliente
5. **error_api_failure_01** - Tratamento de erro de API
6. **list_customers_01** - Listar clientes
7. **security_no_api_key_01** - Garantir que chaves não vazem
8. **grounding_no_invented_balance_01** - Anti-alucinação

## Tipos de Assertivas Suportadas

### Deterministicas (rapidas, sem custo)

#### Conteudo
- `contains` - Strings que devem estar presentes
- `not_contains` - Strings que NAO devem estar presentes
- `contains_any` - Pelo menos uma string presente (OR)
- `regex_match` - Padrao regex

#### Comportamento
- `tool_calls_made` - Tools que foram chamadas
- `tool_call_count` - Numero de tool calls
- `tool_call_order` - Ordem das tool calls

#### Proveniencia (Unico do StackPilot!)
- `is_verified` - Sem inferencias do LLM
- `confidence_min` - Score minimo de confianca
- `providers_used` - Providers utilizados
- `has_llm_inference` - Se ha inferencias

#### Performance
- `execution_time_max_ms` - Tempo maximo de execucao

### LLM Judge (semanticas, custo ~$0.0004/avaliacao)

#### Standard Check (`judge_standard`)
Verifica se a resposta e fiel aos dados retornados pela API.
Avalia 4 rubricas: fidelidade, completude, alucinacao, adequacao.

```json
"judge_standard": {
  "rubrics": ["fidelidade", "completude", "alucinacao"]
}
```

#### Custom Criteria (`judge_custom`)
Avalia a resposta contra uma rubrica arbitraria em texto livre.

```json
"judge_custom": {
  "rubric": "A resposta reconhece o erro de forma clara e sugere tentar novamente"
}
```

**Quando usar judge_standard vs judge_custom:**
- `judge_standard` - Para verificar fundamentação (grounding) aos dados da API.
- `judge_custom` - Para critérios qualitativos (tom, clareza, tratamento de erros).

**Configuracao do modelo:** O modelo do judge e configurado globalmente via `EVAL_JUDGE_MODEL` no `.env`
(default: `claude-3-haiku-20240307`). O sistema detecta automaticamente o provider (Claude, OpenAI, Gemini)
a partir do nome do modelo e busca a API key correspondente.

**Requer:** API key do provider configurada (ex: `ANTHROPIC_API_KEY` para Claude, `OPENAI_API_KEY` para GPT).
Se nao disponivel, testes com judge sao ignorados.

## Exemplo de Teste (com LLM Judge)

```jsonl
{
  "id": "balance_check_01",
  "category": "core",
  "mode": "mock",
  "description": "Verificar saldo do usuario",
  "input": "Qual meu saldo atual?",
  "mock_responses": {
    "asaas_get_balance": {
      "success": true,
      "data": {"balance": 1500.00}
    }
  },
  "assertions": {
    "contains": ["saldo"],
    "tool_calls_made": ["asaas_get_balance"],
    "is_verified": true,
    "confidence_min": 0.95,
    "judge_standard": {
      "rubrics": ["fidelidade", "completude", "alucinacao"]
    }
  }
}
```

O judge verifica automaticamente que o valor 1500.00 da API esta
representado corretamente na resposta (ex: "R$ 1.500,00"), sem
precisar de regex frageis. Funciona identicamente em mock e sandbox.

## Criando Novos Testes

1. Abra `evals/suites/core.jsonl` (ou crie novo arquivo)
2. Adicione uma nova linha com o JSON do teste
3. Execute: `python run_evals.py --file evals/suites/SEU_ARQUIVO.jsonl`

**Dica:** Cada linha é um teste completo. Para adicionar um teste, basta adicionar uma nova linha!

## Saída Esperada

```
======================================================================
  📊 STACKPILOT EVAL SYSTEM - Fase 1
======================================================================

📂 Arquivos de teste: evals/suites/core.jsonl
🔧 Modo: mock

INFO - [EvalRunner] Inicializado em modo: mock
INFO - [EvalRunner] Carregados 8 testes de evals/suites/core.jsonl
...

======================================================================
  RESULTADOS DOS TESTES
======================================================================

📈 Estatísticas:
  Total de testes: 8
  Passaram: 8 ✅
  Falharam: 0 ❌
  Taxa de sucesso: 100.0% 🎉 PERFEITO!

📊 Métricas de Qualidade:
  Confiança média: 0.96
  Tempo médio: 15ms

✨ Todos os testes passaram!
```

## Resultados e Histórico

Cada execucao salva automaticamente:
- `evals/results/run_YYYY-MM-DD_HHMMSS.json` - Resultados detalhados com trace completo
- `evals/results/latest.json` - Sumario da ultima execucao
- `evals/results/history.jsonl` - Historico (se usar `--track-history`)

### Resultados Detalhados

O arquivo `run_*.json` contem para cada teste:
- **Trace completo**: user query -> tool calls (com argumentos e retorno) -> resposta do assistente
- **Todas as assertions**: tipo, passed/failed, expected, actual, mensagem
- **Provenance**: is_verified, confidence, providers usados
- **Metadados**: modo, commit, modelo do judge, versoes dos prompts

### Visualizador HTML

Para visualizar os resultados em formato grafico, abra `evals/viewer.html` no navegador:

```bash
open evals/viewer.html
```

Em seguida, selecione um arquivo `run_*.json` para visualizar. O viewer mostra:
- Dashboard com sumario (total, passed, failed, taxa de sucesso)
- Lista de testes com badges pass/fail
- Para cada teste: trace timeline, assertions, provenance

## Prompt Registry

Todos os prompts do sistema sao gerenciados via YAML versionados em `app/prompts/templates/`.
Cada arquivo YAML contem um prompt com historico de versoes inline e um ponteiro `current_version`.

### Prompts gerenciados

| Prompt | Arquivo | Usado por |
|---|---|---|
| `agent_system` | `agent_system.yaml` | QueryOrchestrator |
| `judge_system` | `judge_system.yaml` | LLMJudge |
| `judge_standard` | `judge_standard.yaml` | LLMJudge |
| `judge_custom` | `judge_custom.yaml` | LLMJudge |
| `verification` | `verification.yaml` | ResponseVerifier |

### Adicionando uma nova versao de prompt

1. Abra o YAML do prompt em `app/prompts/templates/`
2. Adicione uma nova entrada em `versions:` (ex: `v2`)
3. Atualize `current_version` para apontar para a nova versao
4. Execute os evals para verificar o impacto

```yaml
current_version: "v2"

versions:
  v1:
    content: |
      ...prompt antigo...
    created_at: "2026-02-04"
    change_note: "Initial version"
  v2:
    content: |
      ...prompt novo...
    created_at: "2026-02-05"
    change_note: "Improved payment instructions"
```

### Comparando versoes

Para testar uma versao especifica durante evals:

```bash
python run_evals.py --prompt-version agent_system:v1
```

Os resultados detalhados (`run_*.json`) incluem as versoes de todos os prompts
no campo `metadata.prompt_versions`, permitindo rastrear qual versao foi usada
em cada execucao.

### Uso no codigo

```python
from app.prompts import get_prompt_registry

registry = get_prompt_registry()
prompt = registry.render("agent_system")
info = registry.get_all_version_info()  # Para metadados
```

## Proximos Passos

- [x] LLM-as-a-Judge para avaliacao semantica
- [x] Fidelity check (tool call data -> resposta)
- [x] Cache de resultados do judge
- [x] Resultados detalhados com trace (tool calls com args + retorno)
- [x] Visualizador HTML dos resultados
- [x] Sandbox como modo padrao
- [x] Prompt Registry com YAML versionados
- [x] Suporte a usuario existente (`--user` CLI / `user:` YAML)
- [ ] Test scenarios (lifecycle CRUD sequencial)
- [ ] Record & Replay mode
- [ ] CI/CD integration
- [ ] Mais categorias de testes

## Solução de Problemas

### ModuleNotFoundError
Certifique-se de que instalou as dependências:
```bash
pip install -r requirements.txt
```

### Arquivo não encontrado
Verifique que está executando do diretório correto:
```bash
cd /path/to/stackpilot/backend
```

### Testes falhando
Use `--verbose` para ver mais detalhes:
```bash
python run_evals.py --verbose
```

## Documentação Completa

Veja `EVAL_SYSTEM_DESIGN.md` para documentação completa do design e arquitetura.
