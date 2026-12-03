# Advanced Eval Strategy — Referência de Implementação

> Estratégia de testes avançados com base de dados pré-populada para validar a inteligência analítica do assistente (não apenas operações CRUD). Implementada inicialmente para o agente Asaas; extensível para outros providers (MercadoPago, PagSeguro, etc.).

---

## Contexto e Motivação

As suites de evals "básicas" (ex: `asaas_only`, `pagseguro_only`) validam operações simples contra uma conta com poucos ou nenhum dado: criar um cliente, listar cobranças, verificar saldo. Elas são suficientes para testar o contrato de integração com a API.

O produto é um **agente inteligente**, não uma GUI de API. Para validar sua inteligência, os testes precisam:

- Ter dados históricos suficientes para extrair padrões
- Permitir perguntas analíticas (projeções, comparações, anomalias, ranking)
- Verificar se o agente **buscou os dados** antes de responder (anti-alucinação)
- Verificar se o agente **sintetizou corretamente** os dados retornados

---

## Arquitetura da Solução

### Três Componentes

```
evals/
├── seed_<agent>_advanced.py      # Script de setup one-time (idempotente)
└── suites/
    ├── <agent>_advanced.jsonl    # Test cases analíticos
    └── <agent>_advanced.suite.yaml  # Manifesto: pinning de usuário fixo
```

### Ciclo de Vida

```
[Setup — one-time]
  Roda seed_<agent>_advanced.py
    ├── Popula dados no provider externo (via API)
    └── Registra usuário no banco local com credencial encriptada

[Execução — recorrente]
  python run_evals.py --file evals/suites/<agent>_advanced.jsonl
    ├── EvalRunner detecta user: no .suite.yaml
    ├── FixtureManager.setup_existing_user() — sem criar/deletar nada
    ├── Executa os testes com as credenciais do banco
    └── Salva resultados em evals/results/
```

---

## Script de Seed

### Responsabilidades

1. **Popular o provider externo** com dados realistas e variados
2. **Registrar o usuário de teste** no banco local com a credencial encriptada

### Idempotência via `externalReference`

Antes de criar qualquer objeto, o script verifica se já existe um registro com o `externalReference` de teste previsto. Se sim, pula. Isso torna o script seguro para rodar múltiplas vezes.

```python
# Padrão de nomeação:
externalReference = "EVAL_ADVANCED_CLIENTE_001"
```

O prefixo `EVAL_ADVANCED_` serve de tag de limpeza: uma varredura por esse prefixo remove apenas os dados de teste, sem risco de tocar dados reais.

### Datas Relativas (nunca fixas)

O seed usa sempre datas relativas ao momento de execução — nunca datas absolutas:

```python
from datetime import datetime, timedelta

hoje = datetime.now().date()
vencimento_proxima_semana = hoje + timedelta(days=7)
vencimento_3_meses = hoje + timedelta(days=90)
```

Datas fixas causariam "data rot": cobranças "futuras" que se tornam "passadas" em semanas, quebrando os testes.

### Usuário Não-Efêmero

O usuário criado pelo seed **não usa o domínio `stackpilot.test`** (reservado para efêmeros) e **não sofre teardown** ao final dos evals. O `FixtureManager` respeita `is_ephemeral=False` e não deleta o usuário.

Convenção de e-mail: `eval-<agent>-advanced@stackpilot.internal`

### Volume de Dados (Suite `asaas_advanced`)

O script `seed_asaas_advanced.py` cria o seguinte dataset no Asaas Sandbox:

| Entidade | Quantidade |
|---|---|
| Clientes | 20 |
| Cobranças (PENDING, datas futuras) | 105 |
| Perfis de comportamento distintos | 6 |

### Perfis de Clientes (Implementados)

| Tag `externalReference` | Clientes | Cobranças criadas | Comportamento simulado |
|---|---:|---:|---|
| `EVAL_ADVANCED_PONTUAL_*` | 5 | 8 por cliente (40 total) | 6 mensalidades + 2 futuras via PIX |
| `EVAL_ADVANCED_ATRASO_LEVE_*` | 4 | 7 por cliente (28 total) | 5 mensalidades + 1 vencendo em 8d + 1 futura |
| `EVAL_ADVANCED_ATRASO_GRAVE_*` | 3 | 6 por cliente (18 total) | 4 mensalidades + 2 com vencimento longo (atraso esperado) |
| `EVAL_ADVANCED_INADIMPLENTE_*` | 3 | 3 por cliente (9 total) | Cobranças curtas com descrição "2ª tentativa contato" |
| `EVAL_ADVANCED_CHURN_*` | 3 | 2 por cliente (6 total) | Volume muito reduzido (R$400 e R$350), descrição "avulso" |
| `EVAL_ADVANCED_NOVO_*` | 2 | 2 por cliente (4 total) | "Primeira mensalidade" + "Segunda mensalidade" |

> **Limitação:** como `dateCreated` é server-side no Asaas, todas as cobranças têm `dateCreated = data de execução do seed`. Ver seção "Limitação de `dateCreated`" abaixo.

---

## Suite de Evals `.suite.yaml`

```yaml
name: <agent>_advanced
description: "Suite avançada <Agent> — testes analíticos e inteligência financeira"
category: "finance"
user: "eval-<agent>-advanced@stackpilot.internal"
prerequisites:
  credentials: []  # vazio: usuário fixo já tem credenciais no banco
  notes: "Requer execução prévia de evals/seed_<agent>_advanced.py"
```

O campo `user:` aciona o `FixtureManager.setup_existing_user()` e pula o `PrerequisiteChecker` de env vars.

---

## Padrão de Asserções (Dual-Layer)

### Por que dois níveis são obrigatórios

Um LLM pode responder corretamente sem ter chamado nenhuma ferramenta — alucinando com base em conhecimento de treinamento. Uma asserção só de `judge_custom` não detecta isso.

**Regra:** Todo teste analítico **deve conter ambas as camadas:**

```json
{
  "id": "cashflow_projection_month",
  "mode": "sandbox",
  "input": "Faça uma projeção do meu fluxo de caixa até o fim do mês",
  "assertions": {
    "tool_calls_made": ["<agent>_sandbox_list_payments"],
    "judge_custom": {
      "rubric": "O agente deve: (1) ter consultado cobranças via ferramenta; (2) apresentar estimativa de recebimentos futuros baseada nos dados retornados; (3) não inventar valores ausentes da resposta da API."
    }
  }
}
```

### Camada 1 — `tool_calls_made` (Determinística)

- Valida que a ferramenta correta **foi chamada**
- Falha imediatamente se o LLM respondeu sem consultar a API
- Rápido e sem custo de LLM no judge

### Camada 2 — `judge_custom` (Semântica)

- Valida que a **síntese** foi correta, coerente e grounded nos dados
- Usa rubrica em linguagem natural (não regex frágil)
- Avalia raciocínio, não valor exato

### Quando usar `judge_standard` vs `judge_custom`

| Situação | Tipo |
|---|---|
| Verificar se o valor X da API foi mencionado corretamente | `judge_standard` (rubrics: fidelidade) |
| Verificar se o agente raciocinou sobre padrão de comportamento | `judge_custom` |
| Verificar que o agente não inventou dados | `judge_standard` (rubrics: alucinação) |
| Verificar que a recomendação faz sentido de negócio | `judge_custom` |

---

## Categorias de Testes Analíticos

### `analytics` — Projeções e Tendências

Perguntam sobre o **futuro ou padrões históricos** com base nos dados mais recentes.

Exemplos:
- "Faça uma projeção de fluxo de caixa até o fim do mês"
- "Como foram meus recebimentos no último trimestre mês a mês?"
- "Teve alguma anomalia financeira esse mês?"

| Tool(s) esperada(s) | Razão |
|---|---|
| `list_payments` com filtros de data | Dados brutos são necessários; o LLM não pode inventar |

### `risk` — Identificação de Risco

Perguntam sobre **exposição a inadimplência** ou **clientes problemáticos**.

Exemplos:
- "Quem tem maiores chances de atrasar esse mês?"
- "Quanto tenho em risco de não receber?"

| Tool(s) esperada(s) | Razão |
|---|---|
| `list_payments` (OVERDUE/PENDING) | Histórico de atrasos |
| `list_customers` | Vinculação dos pagamentos a pessoas |

### `collections` — Gestão de Cobranças

Perguntam por **ações concretas** para reduzir inadimplência.

Exemplos:
- "O que faço com meus inadimplentes?"
- "Quem vence essa semana e costuma atrasar?"

### `intelligence` — Inteligência de Cliente

Rankings, comparações e segmentação de base.

Exemplos:
- "Quais meus melhores e piores clientes?"
- "Tem algum cliente que sumiu das compras?"
- "Quanto eu faturei vs quanto efetivamente entrou?"

---

## Replicando para Outros Agentes

Para expandir esta estratégia para **MercadoPago**, **PagSeguro** ou outro agente:

### Checklist de Criação

1. **Criar conta Sandbox/Teste** no provider e obter credencial de teste
2. **Mapear as entidades** equivalentes (clientes, transações, assinaturas, etc.)
3. **Definir perfis** de comportamento relevantes para o domínio
4. **Criar `seed_<agent>_advanced.py`** seguindo o padrão:
   - `externalReference` como chave de idempotência
   - Datas relativas ao momento de execução
   - `get_or_create` no banco local para o usuário de teste
5. **Criar `.suite.yaml`** com `user: eval-<agent>-advanced@stackpilot.internal`
6. **Criar `.jsonl`** com testes dual-layer (`tool_calls_made` + `judge_custom`)
7. **Documentar** em `evals/docs/` os cenários cobertos e limitações conhecidas do provider

### Adaptações por Provider

| Aspecto | Asaas | MercadoPago | PagSeguro |
|---|---|---|---|
| Auth | `api_key` | `access_token` (OAuth) | `api_key` ou OAuth |
| Entidade principal | `payments` | `payments` | `transactions` |
| Clientes | `customers` | `customers` | não nativo |
| Idempotência | `externalReference` | `external_reference` | `reference` (verificar) |

---

## Custos de Queries Sofisticadas

Cenários analíticos avançados consomem mais tokens que suites CRUD, principalmente quando:

- Há múltiplas rodadas de tool call
- O resultado das tools traz payload grande (listas extensas)
- O contexto acumulado é reenviado ao LLM a cada rodada

### Modelo de Custo de Referência

Preços definidos em `app/llm/pricing.py` para `gemini-3-flash-preview`:

- Input: **USD 0.50 / 1M tokens**
- Output: **USD 3.00 / 1M tokens**

```text
cost_usd = (input_tokens / 1_000_000 * 0.50) + (output_tokens / 1_000_000 * 3.00)
```

### Estimativa por Test Case (Suite `asaas_advanced`)

Fonte: execução `evals/results/asaas_advanced_2026-03-13_110613.json`.

> O `EvalRunner` não persiste tokens reais por teste no JSON final; os valores abaixo são estimativas técnicas, suficientes para comparação relativa entre casos.

| test_id | input_tokens (est.) | output_tokens (est.) | total_tokens (est.) | custo USD (est.) |
|---|---:|---:|---:|---:|
| quarterly_revenue_trend | 104704 | 370 | 105074 | 0.053462 |
| cashflow_projection_quarter | 103686 | 178 | 103864 | 0.052377 |
| cashflow_projection_month | 89412 | 420 | 89832 | 0.045966 |
| churn_detection | 78064 | 303 | 78367 | 0.039941 |
| revenue_received_vs_billed | 75864 | 94 | 75958 | 0.038214 |
| best_worst_clients_quarter | 63357 | 72 | 63429 | 0.031894 |
| chronic_late_payers | 63313 | 38 | 63351 | 0.031771 |
| new_client_revenue_impact | 52754 | 98 | 52852 | 0.026671 |
| monthly_comparison | 49385 | 269 | 49654 | 0.025499 |
| anomaly_detection | 46786 | 149 | 46935 | 0.023840 |
| overdue_risk_assessment | 36702 | 566 | 37268 | 0.020049 |
| overdue_action_suggestion | 16141 | 266 | 16407 | 0.008868 |
| bad_debt_exposure | 13152 | 304 | 13456 | 0.007488 |
| proactive_reminder_this_week | 13125 | 39 | 13164 | 0.006679 |
| **TOTAL DA SUITE** | **806445** | **3166** | **809611** | **0.412720** |

### Padrões Observados

- O custo é dominado por **input tokens**, não por output.
- Casos com mais rounds e payload de tool maior concentram o gasto.
- O crescimento é aproximadamente linear com número de rounds e tamanho do JSON retornado por tool.

### Diretrizes de Controle de Custo

- Aplicar janela temporal explícita (`dateCreated_gte/lte`, `dueDate_gte/lte`) antes de buscar listas grandes.
- Limitar paginação em tools e fazer agregação incremental, evitando enviar listas completas ao LLM.
- Introduzir tools de agregação de negócio (`sum_by_month`, `top_debtors`, `risk_summary`) para reduzir payload bruto.
- Definir budget por query (tokens/custo) e encerrar com resposta parcial quando exceder limite.
- Persistir telemetria por test case (`input_tokens`, `output_tokens`, `cost_usd`, `llm_calls_count`) para substituir estimativa por medição real.

---

## Considerações de Segurança

> [!CAUTION]
> A API key da conta de teste **nunca deve ser commitada** em arquivos do repositório (`.env`, YAML, Python hardcoded). Ela deve ser fornecida ao script via variável de ambiente ou argumento CLI e persistida **apenas no banco local encriptada** via `encryption_service`.

```bash
# Forma segura de passar a key ao script
ASAAS_ADVANCED_KEY="$key" python evals/seed_asaas_advanced.py

# Ou via argumento CLI (a key não fica no arquivo)
python evals/seed_asaas_advanced.py --api-key "$ASAAS_ADVANCED_KEY"
```

---

## Manutenção e Longevidade

### Data Rot

Cobranças criadas com datas relativas ao seed continuam relativas à **data de criação**, mas o ambiente envelhece. Em 3-6 meses, cobranças "futuras" tornam-se "passadas" e os testes podem começar a falhar.

**Solução atual:** para refrescar os dados do sandbox, é necessário deletar os pagamentos com prefixo `EVAL_ADVANCED_` diretamente na API Asaas e re-executar o seed. O script aceita `--update-credentials` para atualizar apenas a credencial no banco local sem re-popular o Asaas; não há flag `--refresh-dates`.

### Limitação: `dateCreated` é Server-Side no Asaas

O campo `dateCreated` de pagamentos é **somente-leitura**: definido pelo servidor no momento da criação e não pode ser passado nem sobrescrito via API.

**Confirmado via testes (2026-03-13):**

| Tentativa | Resultado |
|---|---|
| `POST /payments/{id}` com `dateCreated` retroativo | `unknow.error` |
| `POST /payments` com `dueDate` no passado | `invalid_dueDate: Não é permitido data de vencimento inferior a hoje` |
| `POST /payments` com `dueDate` futuro + `dateCreated` passado | Criado, mas `dateCreated` **ignorado silenciosamente** — usa data atual |

**Consequência para os evals:** todos os pagamentos criados pelo seed têm `dateCreated = data de execução do seed`. Testes que filtram por períodos históricos (`dateCreated_gte/lte`) retornam zero resultados até que o sandbox acumule dados naturalmente com o passar do tempo.

### Convenção de Desabilitação de Testes (`#`)

O `eval_runner.py` suporta linhas iniciadas com `#` como comentários (linha 314):

```python
if not line or line.startswith("#"):
    # Ignora linhas vazias e comentários
    continue
```

Para desabilitar temporariamente um teste por dependência de dados:

```
# DISABLED [data-dependent]: <razão curta>. Habilitar após <condição>.
# {"id": "...", ...json completo do teste...}
```

**Testes atualmente desabilitados na suite `asaas_advanced` (9 de 14):**

| test_id | Razão | Estimativa de reabilitação |
|---|---|---|
| `anomaly_detection` | Compara 2 meses históricos — todos dados são da data do seed | mai/2026 |
| `monthly_comparison` | Mês atual vs anterior — sem dados de meses passados | mai/2026 |
| `quarterly_revenue_trend` | Distribuição em 3 meses — todos dados do mesmo dia | jun/2026 |
| `chronic_late_payers` | Precisa de status OVERDUE — dueDates todos no futuro | abr/2026 |
| `bad_debt_exposure` | OVERDUE >60 dias — impossível com dados atuais | mai/2026 |
| `overdue_action_suggestion` | Rubric exige inadimplentes (status OVERDUE) | abr/2026 |
| `churn_detection` | 2 períodos históricos para comparação de volume | mai/2026 |
| `best_worst_clients_quarter` | Distribuição trimestral — todos dados de um único dia | jun/2026 |
| `revenue_received_vs_billed` | Precisa de pagamentos com status RECEIVED — todos PENDING | abr/2026 |

**Testes habilitados (5 de 14):**

| test_id | Por quê funciona agora |
|---|---|
| `cashflow_projection_month` | PENDING com dueDate futuro dentro do mês corrente |
| `cashflow_projection_quarter` | PENDING com dueDate nos próximos 3 meses |
| `overdue_risk_assessment` | Rubric aceita cobranças PENDING próximas ao vencimento |
| `proactive_reminder_this_week` | dueDate dos clientes NOVO e INADIMPLENTE cai na semana corrente |
| `new_client_revenue_impact` | Clientes criados nos últimos 60 dias inclui os criados hoje |

### API Keys Expiradas

Se os evals começarem a falhar com `401 Unauthorized`, atualizar a credencial no banco local:

```bash
python evals/seed_asaas_advanced.py --update-credentials --api-key "$NOVA_KEY"
```

---

---

## Controle de Budget de Tokens no AgenticLoop

> **Contexto:** Descoberta durante a execução da suite `asaas_advanced` em 2026-03-13. Dois dos 5 testes habilitados falhavam com respostas truncadas no meio da frase. A investigação revelou uma cadeia de três problemas interligados: o judge LLM com `max_tokens=500` truncando o JSON de avaliação, o AgenticLoop com `max_tokens=2000` insuficiente para modelos de pensamento, e `ai_config.max_tokens` do banco sendo silenciosamente ignorado em produção.

---

### Diagnóstico: Modelos de Pensamento Consomem o Budget Total

Modelos de pensamento (ex: `gemini-3-flash-preview`) utilizam o parâmetro `max_output_tokens` para **tanto o raciocínio interno quanto o texto visível**. Com o limite anterior de 2000 tokens:

- ~1900 tokens consumidos pelo raciocínio interno (thinking)
- ~100 tokens restantes para o texto da resposta → truncamento no meio da frase

Evidência observada nas runs:
- `cashflow_projection_quarter`: resposta com 517 chars, cortada abruptamente
- `new_client_revenue_impact`: resposta com 266 chars, cortada abruptamente

O `GeminiProvider` já preservava o `thought_signature` (necessário para multi-turn com thinking models), confirmando que o modelo operar em modo de pensamento era esperado e desejado — apenas o budget era insuficiente.

---

### Decisões de Design

#### D1: `LoopConfig` como única fonte de verdade para budget de tokens do agente

**Decisão:** Os parâmetros `max_tokens` e `thinking_budget` vivem em `LoopConfig` — não em `GeminiProvider.__init__()`, não hardcoded em `QueryOrchestrator`, não espalhados por módulos.

**Justificativa:** `LoopConfig` já é a fonte de verdade para `temperature` e `max_tokens` do loop. Adicionar `thinking_budget` aqui segue o padrão estabelecido: quem instancia o loop controla o comportamento do LLM. Colocar em `GeminiProvider.__init__()` quebraria a regra de single source of truth — qualquer código que criasse um provider com parâmetros distintos estaria duplicando config.

**Fluxo de configuração:**
```
LoopConfig.max_tokens / .thinking_budget
    └─→ AgenticLoop._call_llm_with_retry()
        └─→ self.llm.generate(max_tokens=..., thinking_budget=...)
            ├─→ GeminiProvider: usa thinking_budget via GenerateContentConfig
            ├─→ ClaudeProvider: aceita e ignora (sem suporte nativo)
            └─→ OpenAIProvider: aceita e ignora (sem suporte nativo)
```

#### D2: `thinking_budget=2000` + `max_tokens=4000` (não `max_tokens=8000`)

**Decisão:** Separar o budget em `thinking_budget=2000` (raciocínio interno) e `max_tokens=4000` (output total = thinking + texto visível). O texto visível disponível é `max_tokens - thinking_budget = 2000` tokens.

**Comparação de alternativas:**

| Estratégia | max_tokens | thinking_budget | Texto visível | Custo máximo (vs 2000) |
|---|---|---|---|---|
| Anterior | 2000 | não configurado | ~100 tokens (thinking não limitado) | 1× |
| Alternativa A | 8000 | não configurado | imprevisível | até 4× |
| **Adotada** | **4000** | **2000** | **~2000 tokens** | **2×** |

**Justificativa:** `thinking_budget` dá previsibilidade ao raciocínio e reserva explicitamente 2000 tokens para o texto visível — suficiente para respostas analíticas completas do WhatsApp. `max_tokens=8000` sem `thinking_budget` poderia desperdiçar tokens em raciocínio sem limite, custando até 4× mais.

#### D3: `thinking_budget` propagado via `BaseLLMProvider.generate()` — não via `__init__()`

**Decisão:** O parâmetro `thinking_budget: Optional[int] = None` é adicionado à assinatura de `BaseLLMProvider.generate()` e implementado apenas em `GeminiProvider`. Os demais providers (Claude, OpenAI) aceitam e ignoram silenciosamente.

**Justificativa:** Mantém o contrato da interface consistente entre providers. Providers que não suportam thinking budget continuam funcionando sem alteração de comportamento. Não é necessário modificar o `LLMFactory.create()` — o parâmetro vai via call-time, não via construção do provider.

#### D4: `LLMJudge` usa `thinking_budget=0` — thinking desabilitado

**Decisão:** `LLMJudge._call_judge()` passa explicitamente `thinking_budget=0` ao chamar `provider.generate()`.

**Justificativa:** A tarefa do judge é parsear e avaliar um JSON estruturado — simples demais para justificar raciocínio estendido. Com `thinking_budget=0`, todos os 2000 tokens de `max_tokens` ficam disponíveis para o JSON de saída, eliminando o risco de truncamento que causou os falsos falhos iniciais. Custo adicional: zero.

#### D5: `ai_config.max_tokens` injetado em `LoopConfig` no `conversation_manager.py`

**Decisão:** `_get_orchestrator()` passa `max_tokens=ai_config.max_tokens` ao construir `LoopConfig`. Antes, `ai_config.max_tokens` era silenciosamente ignorado.

**Justificativa:** Bug de produção confirmado — a coluna `max_tokens` da tabela `ai_configs` não tinha efeito. Qualquer override configurado pelo workspace era descartado. O fix torna o campo funcional sem alterar a estrutura da UI.

#### D6: `eval_runner.get_sandbox_orchestrator()` com `LoopConfig` explícito

**Decisão:** `get_sandbox_orchestrator()` instancia `QueryOrchestrator` com `loop_config=LoopConfig(max_tokens=4000)` explícito.

**Justificativa:** O eval runner não passa por `conversation_manager.py` — ele cria o orquestrador diretamente. Sem `LoopConfig` explícito, os evals usam os defaults do dataclass, que mudando no código de produção podem divergir dos valores necessários para os evals. Tornar explícito garante que evals sempre rodem com budget adequado, independente dos defaults.

---

### `pricing.py` — Sem Alterações Necessárias

O módulo `app/llm/pricing.py` já contabiliza tokens de thinking corretamente: o Gemini SDK reporta thinking tokens incluídos em `candidates_token_count`, que é mapeado para `output_tokens` na resposta. Não é necessário adicionar lógica de custo separada para thinking tokens.

> **Regra:** `pricing.py` é a única fonte de verdade para custos por token. Não adicionar dicionários de custo em nenhum outro módulo.

---

### Impacto nos Componentes

| Arquivo | Mudança |
|---------|---------|
| `app/llm/base.py` | `generate()` aceita `thinking_budget: Optional[int] = None` |
| `app/llm/gemini_provider.py` | Usa `thinking_budget` via `GenerateContentConfig` |
| `app/llm/claude_provider.py` | Aceita e ignora `thinking_budget` |
| `app/llm/openai_provider.py` | Aceita e ignora `thinking_budget` |
| `app/llm/factory.py` | `LLMWithFallback.generate()` repassa `thinking_budget` |
| `app/orchestrator/agentic_loop.py` | `LoopConfig.max_tokens` 2000→4000; `thinking_budget: Optional[int] = 2000`; warning log em `finish_reason="length"` |
| `app/eval_engine/llm_judge.py` | `_call_judge()` passa `thinking_budget=0` |
| `app/models/ai_config.py` | `max_tokens` default 1000→4000 |
| `app/channels/conversation_manager.py` | `_get_orchestrator()` injeta `ai_config.max_tokens` no `LoopConfig` |
| `app/eval_engine/eval_runner.py` | `get_sandbox_orchestrator()` passa `loop_config=LoopConfig(max_tokens=4000)` |
| `alembic/versions/` | Migração: `UPDATE ai_configs SET max_tokens=4000 WHERE max_tokens=1000` |

---

## Changelog

### 2026-03-13 — Token Budget Control: thinking_budget + max_tokens 4000 + ai_config injection

**Problema raiz:** `gemini-3-flash-preview` é um thinking model que consome `max_output_tokens` para raciocínio interno + texto visível. Com `max_tokens=2000`, ~1900 eram consumidos pelo thinking, deixando ~100 para o texto → truncamento.

**Problema secundário (produção):** `_get_orchestrator()` em `conversation_manager.py` não injetava `ai_config.max_tokens` no `LoopConfig` — o campo da tabela `ai_configs` era ignorado silenciosamente.

**Problema terciário (judge):** `LLMJudge._call_judge()` usava `max_tokens=500`, causando truncamento do JSON de avaliação → "Failed to parse judge response" em todos os testes do judge.

**Ações tomadas:**
- `LoopConfig.max_tokens` 2000→4000
- `LoopConfig.thinking_budget: Optional[int] = 2000` (novo parâmetro)
- `thinking_budget` propagado via `BaseLLMProvider.generate()` e implementado em `GeminiProvider`
- `LLMJudge._call_judge()`: `max_tokens=2000` (feito pelo usuário), adicionado `thinking_budget=0`
- `ai_config.max_tokens` injetado no `LoopConfig` em `_get_orchestrator()`
- `get_sandbox_orchestrator()` do `eval_runner.py` com `LoopConfig(max_tokens=4000)` explícito
- `ai_configs.max_tokens` default 1000→4000 no modelo e migration Alembic
- Warning log em `AgenticLoop` quando `finish_reason="length"` para detectar truncamentos futuros

---

### 2026-03-13 — Limitação dateCreated + desabilitação de testes + fix no AgenticLoop

**Descoberta:** `dateCreated` é server-side no Asaas — não é possível criar pagamentos com datas retroativas. Confirmado via testes diretos na API sandbox (3 tentativas diferentes, todas falharam ou ignoraram o campo).

**Impacto:** 9 dos 14 testes da suite `asaas_advanced` dependem de dados históricos e não podem ser executados com os dados atuais do sandbox.

**Ações tomadas:**
- Seção "Limitação: `dateCreated` é Server-Side" adicionada com evidências da API
- Convenção de desabilitação via prefixo `#` documentada e aplicada no JSONL
- 9 testes comentados em `asaas_advanced.jsonl` com razão e estimativa de reabilitação
- Fix no `AgenticLoop` (`agentic_loop.py`): path `repetitive_loop` agora faz synthesis call antes de terminar (espelhando `max_rounds`), evitando que o contexto acumulado seja descartado com fallback hardcoded
- Fix no `AgenticLoop`: detecção de loop passou a usar assinatura completa (nome + argumentos via `_make_call_signature()`), eliminando falsos positivos em cenários com múltiplas queries com parâmetros distintos
