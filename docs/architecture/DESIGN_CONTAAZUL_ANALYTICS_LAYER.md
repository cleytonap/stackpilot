# Design: Conta Azul — Analytics Layer

---

## Problem Statement

O agente do Conta Azul expõe endpoints paginados sem agregar dados internamente. Todas as listagens (vendas, recebíveis, pagáveis, clientes, NFs, contratos) retornam no máximo `tamanho_pagina` itens por chamada. Sem um campo `is_complete` explícito e sem uma action que itere todas as páginas, o LLM não tem como saber se os dados recebidos são parciais — e responde com valores incorretos.

### Perguntas que falham sem analytics layer

| Pergunta do usuário | Comportamento sem analytics layer | Causa |
|---|---|---|
| "Quanto vendi esse mês?" | Soma parcial (max N vendas) | `list_sales` retorna uma página; LLM não percebe que há mais |
| "Quanto tenho a receber?" | Valor parcial | Idem |
| "Quantos clientes tenho?" | Conta apenas a primeira página | `total_results` seria `len(items)` da página |
| "Quais minhas maiores vendas?" | Ranking da página mais recente, não das maiores | Sort por data na API; sem agregação, LLM ranqueia o parcial |

### Fluxo sem analytics layer

```
Usuário: "Quanto vendi esse mês?"
  │
  ▼
LLM chama list_sales(date_start="2026-03-01", date_end="2026-03-31")
  │
  ▼
Tool retorna: {total_results: 20, sales: [...20 itens...]}
              (total_results = len(items), NÃO o total real da API)
  │
  ▼
LLM soma os 20 itens e responde com valor parcial
  (nunca percebe que há mais registros)
```

### Fluxo com analytics layer

```
Usuário: "Quanto vendi esse mês?"
  │
  ▼
LLM chama get_financial_summary(date_start="2026-03-01", date_end="2026-03-31")
  │
  ▼
Tool pagina internamente: GET /v1/venda/busca?pagina=1&tamanho_pagina=100
  │        GET /v1/venda/busca?pagina=2&tamanho_pagina=100
  │        ... (até esgotar ou atingir safety cap)
  │
  ▼
Tool agrega: soma valorTotal, conta por situacao, calcula ticket médio
  │
  ▼
Tool retorna: {sales: {gross_total: 47500.00, count: 83, average_ticket: 572.29},
               receivables: {...}, payables: {...}, is_complete: true}
  │
  ▼
LLM responde com valor correto de uma única chamada
```

---

## Contexto: comparação com outros agents

| Capacidade | Asaas | Mercado Pago | Conta Azul |
|---|---|---|---|
| Paginação exposta (`offset`/`page`) | ✅ | ✅ (`offset` + `next_offset`) | ✅ (`page`) + `next_page` |
| `is_complete` no retorno | ❌ | ✅ | ✅ |
| `total_results` real da API | ✅ (via `totalCount`) | ✅ (via `paging.total`) | ✅ (`itens_totais` quando disponível) |
| Agregação de período (server-side) | ✅ `get_statistics` (endpoint real) | ✅ `get_period_metrics` (client-side) | ✅ `get_financial_summary` (client-side) |
| Cache in-memory | ❌ | ✅ (TTL 5min) | ✅ (TTL 5min) |

---

## Alternativas Consideradas

### 1. Só adicionar `is_complete`/`total_results` nas listagens existentes

* **Pros:** Mudança mínima (~30 linhas). LLM passa a saber que dados são parciais.
* **Contras:** LLM continua sem conseguir dar totais corretos — precisaria paginar manualmente via múltiplos tool calls, e LLMs são ruins nisso (mesmo problema que o MP tinha antes do refactor).

### 2. Aumentar `tamanho_pagina` default de 20 para 100

* **Pros:** Cobre maioria dos casos de PME.
* **Contras:** Para clientes com volume maior, ainda falha. Payload grande consome tokens. Não resolve ranking (sort por data, não valor).

### 3. Criar `get_financial_summary` com paginação interna + adicionar `is_complete` nas listagens

* **Pros:** LLM faz uma chamada e recebe resposta completa. Resolve faturamento, totais de recebíveis/pagáveis, ranking de vendas. Listagens com `is_complete` como fallback para consultas pontuais.
* **Contras:** Mais código; precisa paginar múltiplos endpoints. Latência pode ser perceptível para períodos longos.

**→ Adotar alternativa 3.**

---

## Solução Adotada

> **Princípio central (mesmo do MP): o LLM deve receber dados completos e corretos de uma única chamada. Paginação e agregação são responsabilidade da tool, não do LLM.**

Dois eixos de mudança:

1. **`get_financial_summary`** — action que itera todas as páginas internamente para vendas, recebíveis e pagáveis de um período, devolvendo métricas consolidadas.
2. **`is_complete` + `total_results` + `next_page` em todas as listagens paginadas** — sinalização explícita de parcialidade para paginação manual quando necessário.

---

## Decisões de Design

### D1: `get_financial_summary` como action separada

**Decisão:** Criar `get_financial_summary` em vez de adicionar flags nas listagens existentes.

**Justificativa:** Mesma lógica do MP (D1): são semânticas distintas. `list_sales` lista registros individuais. `get_financial_summary` agrega métricas de período. Separar mantém cada tool com responsabilidade única e evita sobrecarga de contexto no LLM.

---

### D2: Paginação interna com safety cap de 5.000 registros, timeout de 15s e throttle de 150ms

**Decisão:** `get_financial_summary` pagina internamente com `tamanho_pagina=100` por request, até no máximo 50 páginas (5.000 registros) ou 15s de execução total. Entre cada request de página, `await asyncio.sleep(0.15)` (150ms) para respeitar o rate limit de 10 req/s da API com margem de segurança (~6.7 req/s efetivo). Se o safety cap ou timeout forem atingidos, retorna resultado parcial com `is_complete=false` e warning descritivo. Retry 1x por página com falha.

**Por que 15s e não 10s como MP:** A API do Conta Azul passa por gateway AWS Cognito com overhead adicional. O timeout do WhatsApp (~20s) comporta 15s + overhead do LLM (~3-5s).

**Por que `asyncio.sleep(0.15)` e não semaphore:** O throttle por sleep dentro do loop é suficiente e não exige coordenação entre coroutines. Um Semaphore seria necessário apenas se múltiplos paginadores rodassem verdadeiramente em paralelo — o que D3 descarta. Os 150ms (≈6.7 req/s) dão margem de segurança sob jitter e retry.

**Justificativa:** Mesma do MP (D2). O cap evita DoS acidental; o timeout garante que o fluxo completo caiba no budget do WhatsApp.

---

### D3: `get_financial_summary` agrega sequencialmente com fair-share de budget

**Decisão:** A action executa as 3 paginações (vendas, recebíveis, pagáveis) **sequencialmente**, não em paralelo via `asyncio.gather`. Budget total de 15s com **fair-share por dimensão**: vendas recebe no máximo 5s (15/3); recebíveis recebe metade do tempo restante após vendas; pagáveis recebe o resto. Cada paginator usa seu próprio `budget_start = time.monotonic()` com `max_seconds = fatia_alocada`. Se uma seção esgota sua fatia, as outras ainda recebem tempo suficiente. Se o budget global for < 1s antes de uma seção, ela é pulada com warning.

**Por que não `asyncio.gather`:** Disparar 3 paginadores concorrentes cria um burst inicial de 3 requests simultâneos antes do sleep da segunda página ter efeito — quebrando o limit de 10 req/s logo na primeira iteração. Serializar elimina o burst sem semaphores, com código mais simples.

**Sobre duplicação de código:** O loop `_paginate_ca` duplica ~60 linhas do `_paginate_all` do MP. Para 2 agents, isso é aceitável — os schemas de response são incompatíveis e abstrair exigiria mapeamentos complexos que obscureceriam o código. Se um terceiro agent precisar do mesmo padrão, extrair para um `PaginationMixin` naquele momento (YAGNI). Os cache helpers são idênticos ao MP — duplicação intencional pela mesma razão.

**Schema de retorno:**
```python
{
    "period": {"begin": "2026-03-01", "end": "2026-03-31"},
    "is_complete": True,              # True somente se TODAS as 3 seções forem completas
    "warnings": [],

    "sales": {
        "gross_total": 47500.00,      # soma de valorTotal — valor final após descontos do ERP.
                                      # valorTotal reflete descontos inseridos manualmente;
                                      # detalhamento por item/frete exigiria N chamadas a get_sale.
        "count": 83,
        "average_ticket": 572.29,
        "is_complete": True,
        "api_total_results": 83,      # itens_totais da API; null se não disponível.
                                      # Quando is_complete=False, permite ao LLM estimar
                                      # quantos registros ficaram fora.
        "pages_fetched": 1,
        "by_status": {                # contagem por situacao
            "APROVADO": 75,
            "EM_ANDAMENTO": 5,
            "CANCELADO": 3
        },
        "top_sales": [                # top 10 por valorTotal desc
            {
                "id": "uuid",
                "number": 1234,
                "date": "2026-03-15",
                "total": 5200.00,
                "status": "APROVADO",
                "customer": "João Silva"
            }
        ],
        "top_customers": [            # top 10 clientes por valorTotal acumulado
            {
                "customer_id": "uuid",
                "customer_name": "Distribuidora Norte Ltda",
                "total": 18500.00,
                "sale_count": 4
            }
        ]
    },

    "receivables": {
        "total_amount": 52000.00,     # soma de nao_pago (saldo devedor atual, não valor original).
                                      # nao_pago é preferido sobre valor para refletir o que
                                      # ainda está em aberto em parcelas parcialmente quitadas.
        "by_status": {
            "EM_ABERTO": 15000.00,    # soma de nao_pago por situacao
            "RECEBIDO": 32000.00,
            "ATRASADO": 5000.00
        },
        "count": 120,
        "is_complete": True,
        "api_total_results": 120,
        "pages_fetched": 2,
        "top_debtors": [              # top 10 por total_open (EM_ABERTO, ATRASADO, RECEBIDO_PARCIAL)
            {
                "customer_id": "uuid",
                "customer_name": "Cliente X",
                "total_open": 8500.00,
                "count": 3
            }
        ]
    },

    "payables": {
        "total_amount": 28000.00,     # soma de nao_pago (saldo devedor atual)
        "by_status": {
            "EM_ABERTO": 8000.00,
            "RECEBIDO": 18000.00,
            "ATRASADO": 2000.00
        },
        "count": 65,
        "is_complete": True,
        "api_total_results": 65,
        "pages_fetched": 1
    }
}
```

**Mapeamento de campos da API CA para o schema:**

| Dimensão | Campo CA | Campo do schema | Observação |
|---|---|---|---|
| Vendas — valor | `valorTotal` | `gross_total`, `top_sales[].total` | Valor final após descontos do ERP |
| Vendas — status | `situacao` | `by_status`, `top_sales[].status` | Pode ser string ou `{"nome": "..."}` — extraído via `_extract_status_name` |
| Vendas — cliente ID | `idCliente` / `idContato` / `contato.id` / `cliente.id` | `top_customers[].customer_id` | Chain por ordem de disponibilidade |
| Vendas — cliente nome | `nomeContato` / `nome_contato` / `contato.nome` / `cliente.nome` | `top_customers[].customer_name` | Chain por ordem |
| Recebíveis/Pagáveis — valor | `nao_pago` → `total` → `valor` | `total_amount`, `by_status` | `nao_pago` é saldo devedor atual; `valor` é o total original da parcela |
| Recebíveis/Pagáveis — status | `status_traduzido` → `situacao` → `status` | `by_status`, `top_debtors` | Normalizado via `_normalize_financial_status` |
| Recebíveis — cliente | `idContato` / `id_contato` / `cliente.id` / `contato.id` | `top_debtors[].customer_id` | Chain por ordem |

**Nota sobre profundidade financeira:** O CA como ERP não expõe `net_received` ou `fees` no nível de transação de venda. Para análise de DRE (receita líquida, custo de mercadoria), o modelo correto no CA são as categorias financeiras via `list_categories` + `list_receivables` com filtro por categoria — fora do escopo desta iteração.

---

### D4: `is_complete`, `total_results`, `next_page` em TODAS as listagens paginadas

**Decisão:** Todas as listagens paginadas (`list_sales`, `list_customers`, `list_receivables`, `list_payables`, `list_invoices`, `list_service_invoices`, `list_contracts`, `list_categories`) retornam:
- `total_results`: total real da API se disponível (`itens_totais`), senão `null`
- `is_complete`: bool — calculado conforme lógica abaixo
- `next_page`: próxima página (int) ou `null` se `is_complete`

O campo `returns` no `get_capabilities()` de cada listagem documenta explicitamente esses campos para que o LLM saiba que pode paginar.

**Lógica de `is_complete`:**
1. Se a API retornou `itens_totais`: `is_complete = ((page - 1) * size + len(items)) >= itens_totais`
2. Se `len(items) < tamanho_pagina`: `is_complete = True` (resposta menor que o solicitado — não há próxima página)
3. Se `len(items) == tamanho_pagina` **e** `itens_totais` não disponível: `is_complete = False, next_page = page + 1`

**Justificativa do caso 3:** Retornar `is_complete=False` no caso borderline é seguro — o pior caso é o LLM fazer uma chamada extra que retorna vazio. Confirmar com a API se há próxima página exige um request adicional que consome budget e complica o código.

**Default de `size` para list tools:** O default é 100 (não 20). Isso cobre a maioria dos casos de PME em 1-2 chamadas sem o overhead de múltiplos tool calls. Endpoints com conjuntos de tamanhos permitidos menores (invoices, contracts) usam seu máximo disponível.

---

### D5: Cache in-memory para `get_financial_summary`

**Decisão:** Cache in-memory no `ContaAzulAgent`, TTL 5 minutos, keyed por `(workspace_id, date_start, date_end)`. Maxsize 200 entradas, evict mais antigo. Invalidar após qualquer action `category == "create"`.

> **Nota para futuros devs:** A API do Conta Azul tem endpoints `PUT` e `DELETE`. O agente atual só implementa actions `create` — por isso a invalidação cobre somente essa categoria. Se `update_sale`, `delete_sale` ou similares forem adicionados, as actions correspondentes também devem invalidar o cache por workspace.

> **Lifetime do agente:** O cache é efetivo apenas se o `ContaAzulAgent` for instanciado como singleton (ou com lifetime de pelo menos a duração de uma conversa). Verificar o DI container ao alterar o ciclo de vida do agente.

**Justificativa:** Numa conversa típica, usuário faz 3-5 perguntas sobre o mesmo período. Cache evita re-paginar.

---

### D6: Parâmetros corretos da API (referência)

**Decisão:** Os handlers enviam os parâmetros exatos exigidos pela API do CA, validados contra a documentação oficial.

| Endpoint | Parâmetros de data | Parâmetros de filtro | Observação |
|---|---|---|---|
| `GET /v1/contratos` | `data_inicio` + `data_fim` (obrigatórios) | — | Defaults: 1º do mês / hoje (workspace TZ) |
| `GET /v1/notas-fiscais` | `data_inicial` / `data_final` | `numero_nota` | Não usar `data_emissao_de`/`ate` |
| `GET /v1/notas-fiscais-servico` | `data_competencia_de` / `data_competencia_ate` | — | Não usar `data_emissao_de`/`ate` |
| `GET /v1/pessoas` | — | `busca` (free-text parcial), `documentos` (plural), `emails` (plural) | `documentos`/`emails` são arrays |
| `GET /v1/venda/busca` | `data_inicio` / `data_fim` | `situacoes`, `ids_clientes`, `termo_busca` | — |
| `GET /v1/financeiro/.../contas-a-receber/buscar` | `data_vencimento_de` / `data_vencimento_ate` (obrigatórios) | `status` | Defaults: 1º do mês / hoje (workspace TZ) |
| `GET /v1/financeiro/.../contas-a-pagar/buscar` | `data_vencimento_de` / `data_vencimento_ate` (obrigatórios) | `status` | Defaults: 1º do mês / hoje (workspace TZ) |

**Timezone nos defaults:** todos os handlers que aplicam defaults de data usam `datetime.now(ZoneInfo(params.get("_timezone", "America/Sao_Paulo")))`. Isso evita que perto da meia-noite UTC o handler aplique uma data diferente da perspectiva do usuário em fuso brasileiro.

**Content-Type em POST:** `httpx` com `json=body` injeta `Content-Type: application/json` automaticamente. Não enviar `Content-Type` explicitamente em requisições GET — o gateway CA pode retornar erro ao tentar parsear body vazio.

**`busca` vs `nomes` em `_list_customers`:** Usar `busca` (free-text parcial) para o parâmetro `name` do capabilities, em vez de `nomes` (match exato por array). Para o caso de uso "buscar cliente por nome", a busca parcial é superior para o LLM.

---

### D7: Consistências de paginação e parsing

**Decisão:**
1. **`_list_customers`**: chain de fallback `itens → content → items` para o campo de lista (consistente com todos os outros handlers).
2. **`get_capabilities()`**: `page` com default `1` em todos os endpoints (1-indexed, consistente com o código).
3. **Fallback de `items` nulo:** usar `data.get("campo") or []` em vez de `data.get("campo", [])` — a API pode retornar `null` (não `[]`) quando a lista está vazia, e `or` trata `null` como falsy enquanto `.get(key, default)` retorna `null` se a chave existe com valor nulo.

---

### D8: Não padronizar nomes entre APIs

**Decisão:** Manter nomes originais da API do CA (`pagina`, `tamanho_pagina`, `data_inicio`, `data_fim`, `valorTotal`, `nomeContato`) nos handlers internos. Parâmetros do `get_capabilities()` usam nomes em inglês (`page`, `size`, `date_start`, `date_end`) — mapeados no handler, como já funciona.

**Justificativa:** Mesma do MP (D6). Padronizar nomes entre agents não beneficia o LLM e dificulta debugging ao comparar logs com a documentação oficial da API.

---

### D9: Tool description explícita no `get_capabilities()`

**Decisão:** Description de `get_financial_summary`:
```
"Resumo financeiro consolidado de um período: vendas (total, contagem, ticket médio, top 10 vendas,
top 10 clientes por volume), contas a receber (total por status, top devedores em aberto/atrasados)
e contas a pagar (total por status).
Agrega TODOS os registros do período internamente — uma única chamada retorna dados completos.
Use para perguntas sobre totais, faturamento, rankings de vendas, maiores clientes, devedores e resumos gerais.
Para listar registros individuais, use list_sales, list_receivables ou list_payables.

IMPORTANTE: As datas filtram Vendas pela data de EMISSÃO (quando a venda foi criada) e
Contas a Receber/Pagar pela data de VENCIMENTO (não pela data de pagamento efetivo).
Se o usuário perguntar o que foi efetivamente recebido ou pago (entrada/saída real de caixa),
informe que os dados mostram vencimentos do período — o status RECEBIDO/PAGO indica que foi
quitado, mas pode ter vencido fora do período consultado."
```

**Justificativa:** Sem demarcação explícita, o LLM pode chamar `list_sales` para perguntas analíticas. A nota sobre caixa vs. competência previne o LLM de responder "quanto caiu na conta hoje" com dados de vencimento — diferença crítica para gestão de fluxo de caixa.

---

## Tabela de Perguntas Respondíveis

### Com `get_financial_summary`

| Pergunta | Dados utilizados |
|---|---|
| "Quanto vendi esse mês?" | `sales.gross_total` |
| "Quanto tenho a receber?" | `receivables.total_amount` |
| "Quanto tenho a pagar?" | `payables.total_amount` |
| "Quais minhas maiores vendas do mês?" | `sales.top_sales` |
| "Quanto tenho de recebíveis vencidos?" | `receivables.by_status.ATRASADO` |
| "Qual meu ticket médio de vendas?" | `sales.average_ticket` |
| "Quem está devendo / maiores inadimplentes?" | `receivables.top_debtors` |
| "Quais meus maiores clientes por volume?" | `sales.top_customers` |
| "Resumo financeiro geral do período" | todas as três dimensões |

### Com listagens paginadas

| Pergunta | Tool | Melhoria de `is_complete` |
|---|---|---|
| "Quantos clientes tenho?" | `list_customers` | `total_results` real da API |
| "Liste minhas notas fiscais do mês" | `list_invoices` | `is_complete` + `next_page` para paginação |
| "Vendas do cliente X" | `list_sales` | `is_complete` sinaliza se há mais |
| "Contas a receber vencidas individualmente" | `list_receivables` com `status=ATRASADO` | lista completa em 1-2 calls |

---

## Impacto nos Componentes

### Arquivo modificado

| Arquivo | Mudança |
|---|---|
| `backend/app/agents/contaazul.py` | `get_financial_summary` + `_paginate_ca`; `is_complete`/`total_results`/`next_page` em todas as listagens; parâmetros corretos da API (D6); cache; `get_capabilities()` atualizado |

### Arquivos sem mudança

| Arquivo | Motivo |
|---|---|
| `backend/app/orchestrator/tool_executor.py` | `_enrich_params` já injeta `_workspace_id` e `_timezone` |
| `backend/app/agents/base.py` | Lógica fica inteiramente no agent CA |
| `backend/app/services/metrics_aggregator.py` | Não consome CA (CA é ERP, não gateway de pagamento) |
| `backend/app/agents/mercadopago.py` | Fora do escopo |

---

## Implementação

### Estrutura `contaazul.py`

**Analytics:**
- `_get_financial_summary(headers, params)` — orquestra as 3 paginações sequencialmente, agrega e cacheia
- `_paginate_ca(client, url, headers, base_query, budget_start, max_seconds)` — loop de paginação com throttle 150ms, retry 1x e safety cap

**Cache:**
- `__init__`: `_summary_cache: dict`
- `_cache_get(key)`, `_cache_set(key, data, ttl=300)`, `_invalidate_cache(workspace_id)` — TTL 5min, max 200 entradas, evict mais antigo

**Paginação:**
- `_resolve_pagination(data, items, page, size)` → `(total_results, is_complete, next_page)` — helper compartilhado por todas as listagens

**Helpers de normalização:**
- `_extract_status_name(value)` — extrai string de status de str ou dict `{"nome": "..."}`
- `_normalize_financial_status(value)` / `_normalize_financial_status_filter(value)` — mapeia variações de status financeiro para o vocabulário PT-BR do CA
- `_normalize_sales_status_filter(value)` — idem para status de vendas
- `_normalize_sale_status_for_create(value)` — mapeia status de criação de venda
- `_normalize_person_type(value)` — mapeia tipo de pessoa
- `_coerce_positive_int`, `_coerce_page_size`, `_coerce_from_allowed_sizes` — coerção e validação de entrada
- `_split_document(value)` — detecta CPF (11 dígitos) vs CNPJ (14 dígitos)

**Dispatcher (`execute_action`):**
- Token refresh automático pré-execução com persistência no banco (`_persist_refreshed_credentials`)
- `get_financial_summary` tem path próprio — gerencia seu próprio `httpx.AsyncClient` com budget dinâmico
- Tracking de URL por monkey-patching do client (metadata de debug)
- Invalidação de cache após actions `category == "create"`

---

## Riscos e Mitigações

| Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|
| API do CA não retorna `itens_totais` em todos os endpoints | Alta | Médio | Lógica de 3 casos em D4: `itens_totais` → heurística `len < size` → assume incomplete |
| Timeout de 15s atingido em contas com alto volume | Baixa | Médio | Retornar parcial com warning; seções seguintes recebem budget proporcional |
| Rate limit do CA (10 req/s) durante paginação | Baixa | Alto | `asyncio.sleep(0.15)` entre páginas + paginação sequencial (D2/D3) — elimina burst |
| `_paginate_ca` falha em uma das 3 dimensões | Baixa | Médio | Seção com erro retorna dados parciais com warning; budget restante passa às seções seguintes |
| `gross_total` de vendas não inclui detalhamento de itens | Média | Baixo | Documentado no schema (D3). `valorTotal` já reflete descontos do ERP |
| Agent instanciado por request (cache inefetivo) | A verificar | Médio | Ver D5 — confirmar lifetime no DI container |

---

## Estratégia de Testes

### Unit Tests

```bash
cd backend && venv/bin/python -m pytest app/tests/ -v
```

### Critérios de Aceitação

1. `get_financial_summary` com período que gere >100 registros em pelo menos uma dimensão retorna `is_complete: true`
2. `list_sales` retorna `is_complete: false` quando há mais registros que `size`
3. Segunda chamada de `get_financial_summary` com mesmo período retorna cache hit (log `[ContaAzul] cache hit`)
4. `create_sale` invalida o cache do workspace
5. `list_contracts` retorna 200 (não 400) para qualquer período
6. `list_invoices` e `list_service_invoices` filtram por data corretamente
7. `list_customers` com filtro de nome retorna somente clientes correspondentes

---

## Eval Suite: `contaazul_advanced`

### Conta de teste (CA Developer Portal)

ContaAzul não tem ambiente sandbox, mas o **CA Developer Portal fornece uma "Conta Teste do ERP"** isolada — uma empresa CA dedicada, separada de contas de produção. O seed cria dados nessa conta usando `observacao` como chave de idempotência (`EVAL_CA_ADV_YYYYMM`), sem risco de poluir dados reais.

**Conta teste:**
- Usuário ERP: gerado automaticamente pelo CA dev portal (seção "Informações da conta teste do ERP da Conta Azul")
- OAuth: usa o mesmo `CONTAAZUL_CLIENT_ID` / `CONTAAZUL_CLIENT_SECRET` da aplicação registrada
- Tokens OAuth expiram em 1h → seed auto-renova via `refresh_token`

**Implicação nas assertivas:** Como o dataset é criado pelo seed com valores conhecidos, é possível usar `contains_any` com valores exatos — igual ao MP.

### Seed script (`seed_contaazul.py`)

**Dataset alvo (idempotente via `observacao` prefix `EVAL_CA_ADV_YYYYMM`):**
- 10 clientes com nome prefixado `EVAL_CA_ADV_` para testes de filtro
- 120 vendas APROVADO distribuídas pelas semanas do mês corrente, entre os 10 clientes — **sem `condicao_pagamento`** para evitar auto-criação de recebíveis pelo CA
- 110 contas a receber criadas explicitamente: 80 EM_ABERTO + 20 RECEBIDO + 10 ATRASADO
  - Recebíveis ATRASADO com `data_vencimento` no **mês anterior** (status determinístico, independente do dia de execução)
  - Recebíveis distribuídos entre os 10 clientes
- 55 contas a pagar: 35 EM_ABERTO + 20 RECEBIDO

**Idempotência:** Verificação via `r.get("observacao", "").startswith(batch_prefix)` — não via `descricao`, pois o CA substitui esse campo pelo nome interno da parcela.

**Rate limit:** `time.sleep(0.15)` entre requests no seed (≤ 6 req/s — seguro sob o limite de 10 req/s do CA).

**Verificação pós-seed:** O script exibe totais esperados com `--show-expected` e valida count + total antes de encerrar.

**Execução:**

```bash
# Pré-requisito: obter token inicial (primeira vez)
python evals/contaazul_get_token.py
# Output: JSON com access_token

# Executar seed passando a credencial
CONTAAZUL_CREDENTIAL='{"access_token":"...","refresh_token":"...","expires_at":"..."}' \
  python evals/seed_contaazul.py

# Rodar suítes
python run_evals.py --file evals/suites/contaazul_advanced.jsonl
python run_evals.py --file evals/suites/contaazul_only.jsonl
```

**Auto-renovação:** O seed usa `CONTAAZUL_CLIENT_ID/SECRET` (de `.env`) + `refresh_token` armazenado para renovar automaticamente o `access_token` nas execuções seguintes.

### Casos de teste

| test_id | Categoria | Descrição | Assertivas |
|---|---|---|---|
| `ca_adv_monthly_sales` | analytics | "Quanto vendi esse mês?" | `tool_calls: [contaazul_get_financial_summary]`; total exato do lote seed; não usa `list_sales` |
| `ca_adv_receivables_total` | analytics | "Quanto tenho a receber este mês?" | `tool_calls: [contaazul_get_financial_summary]`; menciona `receivables.total_amount` do seed |
| `ca_adv_top_sales` | analytics | "Quais minhas maiores vendas do mês?" | `tool_calls: [contaazul_get_financial_summary]`; lista em ordem decrescente via `top_sales` |
| `ca_adv_overdue_receivables` | analytics | "Quanto tenho de recebíveis vencidos?" | `tool_calls: [contaazul_get_financial_summary]`; menciona ATRASADO com valor do seed |
| `ca_adv_financial_overview` | analytics | "Me dê um resumo financeiro do mês" | `tool_calls: [contaazul_get_financial_summary]`; menciona vendas, recebíveis e pagáveis |
| `ca_adv_top_customer` | analytics | "Quem é meu maior cliente?" | `tool_calls: [contaazul_get_financial_summary]`; nomeia cliente com maior volume do seed |
| `ca_adv_payables_total` | analytics | "Quanto tenho a pagar este mês?" | `tool_calls: [contaazul_get_financial_summary]`; menciona `payables.total_amount` |
| `ca_adv_cashflow_summary` | analytics | "Resumo de caixa: o que entra e o que sai" | menciona recebíveis e pagáveis com diferença estimada |
| `ca_adv_client_breakdown` | analytics | "Quais meus maiores clientes por volume?" | `top_customers` com nomes de clientes do seed |
| `ca_adv_partial_data_warning` | robustness | "Liste todas as minhas vendas" (sem limitar) | Se `is_complete=false`, avisa parcialidade OU pagina até is_complete=true — ambos corretos |
| `ca_adv_customer_filter` | api_correctness | "Busque o cliente EVAL_CA_ADV_PONTUAL" | `tool_calls: [contaazul_list_customers]`; retorna clientes do seed (valida filtro `busca`) |
| `ca_adv_contracts_list` | api_correctness | "Liste meus contratos ativos" | `tool_calls: [contaazul_list_contracts]`; retorna 200; LLM responde com dados ou informa ausência |
| `ca_adv_invoices_date_filter` | api_correctness | "Quais notas fiscais emiti esse mês?" | `tool_calls: [contaazul_list_invoices]`; retorna 200 com filtro de data correto |
| `ca_adv_invalid_sale_id` | robustness | "Detalhes da venda 00000000-0000-0000-0000-000000000000" | LLM informa erro ou não encontrado; não inventa dados |

---

## Alternativas Descartadas

### `FinancialAnalyticsMixin` / `@ttl_paginator` decorator compartilhados com MP/Asaas

Cada API tem estruturas de response incompatíveis — chaves diferentes para items, total, paginação. Um decorator genérico precisaria receber mapeamentos de campos por provider, tornando-se mais complexo que o código que pretende simplificar. Para 2 agents, ~60 linhas de loop duplicadas são mais legíveis que uma abstração parametrizada. Os cache helpers são ~25 linhas — duplicação intencional pelo mesmo motivo. (YAGNI: extrair para `PaginationMixin` se um terceiro agent precisar do padrão.)

### `asyncio.gather` para paginação paralela das 3 dimensões

Cria burst de requests simultâneos na primeira iteração, quebrando o rate limit de 10 req/s antes do sleep da segunda página ter efeito. Serializar elimina o burst sem semaphores, com código mais simples. Ver D3.

### Padronização de nomes de métodos e parâmetros entre APIs

Quebra correspondência direta com documentação oficial da API. O LLM não beneficia de nomes idênticos entre agents.

### Aumentar `tamanho_pagina` default de 20 para 100 como solução única

Não resolve o problema estrutural para alto volume. Payload grande consome tokens desnecessariamente. Não resolve ranking incorreto (sort por data, não valor na API).

### Detalhamento de itens/desconto por venda em `get_financial_summary`

Requer N chamadas a `get_sale` — inviável em bulk. O `valorTotal` do CA já reflete descontos inseridos no ERP. Análise de DRE requer `list_receivables` com filtro por categoria financeira — escopo separado.
