# Design: Mercado Pago — Analytics Layer e Correção de Dados Parciais

---

## Problem Statement

O agente do Mercado Pago expõe endpoints "raw" da API sem a camada semântica que as perguntas reais de PMEs exigem. O LLM tenta fazer análise em cima de uma página parcial de dados e falha sistematicamente em três classes de perguntas.

### Falhas observadas em produção (2026-03-23)

| Pergunta do usuário | Comportamento atual | Causa |
|---|---|---|
| "Quanto faturei esse mês?" | Informou R$ 1.022,70 (real: ~R$ 15k+) | `list_payments` retornou 10 de 370 registros; LLM somou o parcial |
| "Quais as 5 maiores transferências recebidas?" | Ranking incorreto | Sort hardcoded em `date_created desc`; LLM elegeu as maiores dentre as 10 mais recentes |
| "Me diga o nome de quem transferiu" | Nomes inventados (Marcos Vinicius, Ana Paula...) | `list_payments` só retorna `payer_email`; o campo real (`point_of_interaction.transaction_data.bank_info.payer.long_name`) é descartado |

### Fluxo atual (problema)

```
Usuário: "Quanto faturei esse mês?"
  │
  ▼
LLM chama list_payments(begin_date="2026-03-01", end_date="2026-03-23")
  │
  ▼
Tool retorna: {showing: 10, total_results: 370, total_approved: 1022.70, payments: [...10 itens...]}
  │
  ▼
LLM lê total_approved=1022.70 e responde com esse valor
  (nunca percebe que há 360 registros não buscados)
```

### Fluxo corrigido (solução)

```
Usuário: "Quanto faturei esse mês?"
  │
  ▼
LLM chama get_period_metrics(begin_date="2026-03-01", end_date="2026-03-25")
  │
  ▼
Tool inicia paginação interna: GET /payments?begin_date=...&limit=100&offset=0
  │        GET /payments?...&offset=100
  │        GET /payments?...&offset=200  (continua até esgotar ou atingir safety cap)
  │
  ▼
Tool agrega internamente: soma transaction_amount, net_received_amount, fees;
  agrupa por tipo/método; calcula top_payments, top_payers, daily_breakdown
  │
  ▼
Tool retorna: {gross_amount: 15234.50, net_amount: 13900.00, is_complete: true,
               pages_fetched: 4, total_results: 370, daily_breakdown: {...}, ...}
  │
  ▼
LLM responde com valor correto de uma única chamada
```

### Bugs silenciosos adicionais identificados

| Componente | Bug | Efeito |
|---|---|---|
| `_get_balance` | Retorna `success=True` quando a API falha | LLM diz "consulte no painel" com confiança, sem sinalizar erro |
| `_get_daily_summary` | Cap hardcoded de 100 registros sem verificar `paging.total` | Soma errada em dias com >100 vendas, sem aviso |
| `_get_point_sales` | `device_id` declarado em capabilities mas nunca passado para a query | Filtro por dispositivo não funciona |
| `_get_point_sales` | Usa `payment_method_id in [credit_card, debit_card]` como heurística | Pode supercontar (inclui vendas online não-Point) |
| `_get_daily_summary` / `_get_point_sales` | Usa `datetime.now()` sem fuso horário | Erros de boundary perto de meia-noite no fuso do usuário |

---

## Contexto: comparação com outros agents

O agente MP ficou o mais "raw" dos três agents de cobrança:

| Capacidade | Asaas | PagSeguro | Mercado Pago atual |
|---|---|---|---|
| Paginação exposta (`offset`) | ✅ | ✅ | ❌ |
| Agregação de período | ✅ `get_statistics` (endpoint real) | ✅ `get_daily_summary` (client-side) | ❌ ausente |
| `net_amount` / taxas no retorno | ✅ | ✅ | ❌ descartado |
| Nome do pagador no retorno | ❌ (retorna só ID) | ✅ (em `list_orders`) | ❌ descartado |
| `status_detail` (motivo de rejeição) | ✅ | ✅ | ❌ descartado |
| `offset` em `list_customers` | ✅ | — | ❌ |

---

## Alternativas Consideradas

### 1. Aumentar o `limit` padrão de 10 para 100 ou 250

* **Pros:** Mudança mínima; cobre a maioria dos casos de usuários com volume baixo a médio.
* **Contras:** Para usuários com 370+ transações no mês (como o caso reportado), ainda falha. O LLM recebe um payload gigante que consome tokens, aumenta latência e eleva risco de alucinação na síntese. Não resolve o ranking incorreto (ainda seria sort por data, não por valor). Não é escalável.

### 2. Expor `offset` e deixar o LLM paginar manualmente via múltiplos tool calls

* **Pros:** Implementação simples; segue o padrão da API do MP nativamente; dá ao LLM controle total.
* **Contras:** LLMs são ruins em iterar páginas via tool calls sequenciais — precisam planejar o loop, controlar estado e acumular resultados. Na prática, o LLM chama uma vez e para. Para 370 registros seriam 37 chamadas com limit=10; custo e latência inviáveis no WhatsApp.

### 3. Criar `get_period_metrics` com agregação server-side (paginação interna na tool)

* **Pros:** O LLM faz uma única chamada e recebe a resposta completa e correta. A lógica de paginação fica na tool, não no LLM. Resolve faturamento total, top N por valor, breakdown por método e top pagadores em uma única chamada. Padrão análogo ao `get_statistics` do Asaas (server-side) e ao `get_daily_summary` do PagSeguro (client-side com paginação).
* **Contras:** Mais complexo de implementar; consome mais recursos do servidor para contas com muitas transações (safety cap necessário). Latência pode ser perceptível para períodos longos com muitas páginas.

**→ Adotar alternativa 3 como principal, combinada com a alternativa 2 (offset exposto) como fallback para listagens pontuais.**

### 4. Criar classe base `BillingBaseAgent` com métodos comuns (MP, Asaas, PagSeguro)

* **Pros:** Elimina duplicação do loop de paginação; garante comportamento consistente; facilita adicionar novos agents de cobrança.
* **Contras:** Cada API tem estruturas de dados radicalmente diferentes (payer name em paths distintos, formatos de data, unidades de valor). Abstrair isso exigiria mapeamentos complexos e quebraria a clareza do código. Nomes originais de métodos/parâmetros de cada API devem ser mantidos para facilitar manutenção. `BaseAgent` já existe e é genérico — adicionar lógica de billing misturaria concerns.

**→ Não criar `BillingBaseAgent`.** Implementar o loop de paginação como método privado `_paginate_all()` dentro do `MercadoPagoAgent`. Se PagSeguro ou outro agent precisarem de lógica análoga no futuro, pode-se extrair para um `PaginationMixin` naquele momento (YAGNI).

---

## Solução Adotada

> **Princípio central: o LLM deve receber dados completos e corretos de uma única chamada. Paginação e agregação são responsabilidade da tool, não do LLM.**

Três eixos de mudança:

1. **`get_period_metrics`** — nova action que itera todas as páginas internamente e devolve métricas consolidadas para perguntas analíticas de período (faturamento, ranking, breakdown).
2. **Schema enriquecido de `list_payments` e `get_payment`** — adicionar `net_received_amount`, `fee_amount`, `payer_name`, `status_detail`, `installments`, `money_release_date`, `operation_type` ao retorno simplificado. Corrigir extração de `payer_name` por tipo de pagamento. Simplificar `get_payment` de raw para schema estruturado.
3. **Correções cirúrgicas de bugs** — `get_balance`, `get_daily_summary`, `get_point_sales`, inconsistência de timezone.

---

## Decisões de Design

### D1: `get_period_metrics` como action separada, não como parâmetro de `list_payments`

**Decisão:** Criar uma nova action `get_period_metrics` em vez de adicionar um flag `aggregate=true` no `list_payments` existente.

**Justificativa:** São semânticas distintas. `list_payments` é para listar registros individuais. `get_period_metrics` é para obter métricas de um período. Separá-las mantém cada tool com responsabilidade única, evita `if aggregate` que tornaria `list_payments` menos previsível para o LLM, e reflete o padrão já existente no Asaas (`list_payments` + `get_statistics` separados).

---

### D2: Paginação interna com safety cap de 5.000 registros, timeout e falha parcial

**Decisão:** `get_period_metrics` pagina internamente com `limit=100` por chamada, até no máximo 50 páginas (5.000 registros) **ou 10 segundos de execução total**. Se o safety cap ou o timeout forem atingidos, retorna o resultado parcial com `is_complete=false` e um warning descritivo (ex: `"Resultado parcial: limite de 5.000 registros atingido. Para dados completos, use um período menor."`). Para falha de uma página individual: aguardar 1s e retry 1x; se falhar de novo, retornar o parcial acumulado com warning.

**Justificativa:** O MP aceita `limit` de até 250, mas 100 é um equilíbrio razoável entre número de chamadas e payload por chamada. O cap de 5.000 evita DoS acidental para usuários com volume muito alto (ex: marketplace). O timeout de 10s é necessário porque o fluxo completo inclui overhead do LLM (~3–5s antes e depois da tool) e webhooks do WhatsApp têm timeout de ~20s — com 10s de paginação + ~8s de overhead, a margem é adequada. O backoff antes do retry usa `time.sleep(min(1.0, budget_restante))` — garante que o sleep nunca exceda o tempo restante do budget de 10s. Circuit breaker completo seria overengineering para este caso.

---

### D3: Extração de `payer_name` por tipo de pagamento, com fallback explícito para null

**Decisão:** Cadeia de fallback por tipo de pagamento:
1. PIX: `point_of_interaction.transaction_data.bank_info.payer.long_name`
2. Cartão: `card.cardholder.name`
3. Outros: `additional_info.payer.first_name + " " + additional_info.payer.last_name` (concatenar se ambos presentes; usar apenas `first_name` se `last_name` ausente)
4. Se nenhum estiver disponível, retornar `payer_name: null` (não string vazia, não omitir o campo).

**Justificativa:** A raiz do bug de alucinação é o LLM receber `payer_email` sem nome e inferir o nome incorretamente. Retornar `null` explícito sinaliza ao LLM que a informação não existe nos dados — diferente de omitir o campo, que o LLM pode interpretar como "não foi pedido" e inventar.

---

### D4: `is_complete` e `next_offset` em todas as listagens paginadas

**Decisão:** Adicionar ao retorno de `list_payments` (e eventualmente `list_customers`): `is_complete` (bool) e `next_offset` (int ou null).

**Justificativa:** O campo `total_results` já existe mas o LLM não o usa para detectar parcialidade — ele simplesmente assume que recebeu tudo. Um `is_complete: false` explícito é um sinal mais forte que `showing: 10 < total_results: 370`, e `next_offset` diz exatamente como buscar mais sem que o LLM precise calcular.

---

### D5: `get_balance` deve retornar `success=False` em falha de API

**Decisão:** Remover o fallback que retorna `success=True` com `"Consulte no painel"` quando a API do MP falha.

**Justificativa:** Um `success=True` com dado falso é pior que um `success=False` com erro claro. O LLM com `success=True` responde com confiança ao usuário que vá verificar no painel, sem sinalizar que houve falha. Com `success=False`, o LLM segue a instrução do prompt ("tool falhou → diga") e informa o erro ao usuário.

---

### D6: Não padronizar nomes de métodos/parâmetros entre APIs

**Decisão:** Manter os nomes originais de cada provider. MP usa `begin_date`/`end_date`, Asaas usa `dateCreated_gte`/`lte`, PagSeguro usa `created_at_start`/`end`. Campos de retorno do agent usam os mesmos nomes da API do MP (`transaction_amount`, `payment_method_id`, `date_created`, `money_release_date`, etc.).

**Justificativa:** Padronizar nomes implica criar um mapeamento extra em cada agent (API real → nome padronizado → API real) que dificulta manutenção e debugging. O LLM não precisa de nomes idênticos entre agents — cada agent tem seu catálogo de tools isolado. A clareza de "este parâmetro se chama assim porque a API do MP se chama assim" supera o benefício de consistência superficial.

---

### D7: `get_period_metrics` inclui `top_payers`, não só `top_payments`

**Decisão:** Além do top 10 pagamentos por valor, retornar top 5 pagadores por volume acumulado. Chave de agrupamento: `payer.id` (ID da conta MP) se não-nulo; fallback para `payer.email` se `payer.id` for nulo. Registros sem nenhum dos dois são contabilizados em `ungrouped_count` mas não entram no ranking.

**Justificativa:** Perguntas como "quem são meus maiores clientes?" são tão comuns quanto "quais os maiores pagamentos?". A agregação por pagador já acontece no mesmo loop de paginação — custo marginal zero. `payer.id` é mais robusto que `payer.email` como chave: é o ID estável da conta MP, imune a troca de email. Email como fallback cobre boleto e cartão sem conta MP. `ungrouped_count` sinaliza ao LLM quantos pagamentos ficaram fora do ranking — evita que o ranking seja interpretado como completo quando há pagamentos não identificáveis.

---

### D8: Query single-status (sem multi-status)

**Decisão:** `get_period_metrics` filtra por um único status por chamada (`approved`, `pending`, `rejected` ou `refunded`). Não retornar dados de múltiplos status simultaneamente. O campo `total_results` no output já reflete a contagem total do status filtrado (via `paging.total` da API).

**Justificativa:** Para retornar dados de múltiplos status simultaneamente, seriam necessárias paginações completas separadas para cada status, multiplicando o custo. Se o usuário quiser saber "quantos pagamentos foram recusados?", o LLM pode chamar `get_period_metrics(status="rejected")`. A complexidade adicional não se justifica frente ao uso real.

---

### D9: Cache in-memory por instância para `get_period_metrics`

**Decisão:** Implementar cache in-memory no `MercadoPagoAgent`, com TTL de 5 minutos, keyed por `(workspace_id, begin_date, end_date, status)`. Armazenado como `dict` com timestamp de expiração e `maxsize=200` — sem Redis, sem persistência cross-deploy, sem dependência externa. Ao atingir `maxsize`, evictar a entrada mais antiga (menor `expires_at`).

**Pré-requisito:** `workspace_id` deve ser injetado nos `params` pelo `ToolExecutor._enrich_params()` antes de chegar ao agent (ver D12). Hoje o agent recebe apenas `(action, params, credentials)` e o registry mantém agents como singleton de processo — não existe "sessão" no agent. O cache é por instância (= por processo), particionado por `workspace_id` na key.

**Justificativa:** Em uma conversa típica, o usuário faz 3–5 perguntas sobre o mesmo período em sequência ("Quanto faturei?", "Quanto paguei de taxa?", "Quais os maiores?"). Cada pergunta é uma requisição HTTP separada — a conversa é stateless, mas o processo FastAPI não é. O `MercadoPagoAgent` é singleton de processo: o `dict` de cache persiste entre requisições enquanto o processo estiver vivo. Com cache, apenas a primeira pergunta do período pagina; as seguintes respondem em <1ms. TTL de 5 minutos cobre o fluxo de conversa sem servir dados stale.

**Limitação em deploy multi-worker:** Em ambientes com múltiplos workers (gunicorn + N workers), cada worker tem sua própria instância do agent e seu próprio dict. Requests da mesma conversa roteados para workers diferentes não compartilham cache — cada worker faz sua própria paginação no primeiro hit. Se isso se tornar um problema, a evolução natural é substituir o dict por Redis (a interface do cache não muda, só o storage).

**Invalidação após side effects:** Ações mutáveis (`create_refund`) devem invalidar todas as entradas de cache do mesmo `workspace_id` imediatamente. Implementação: no dispatcher `execute_action()`, após executar uma action com `category == "modify"`, chamar `self._invalidate_cache(workspace_id)`.

---

### D10: Correção de timezone — dinâmico via `_enrich_params`, fallback `America/Sao_Paulo`

**Decisão:** Substituir `datetime.now()` (sem fuso) por `datetime.now(ZoneInfo(tz))` onde `tz` vem de `params["_timezone"]` (injetado por D12). Passar datas com offset explícito para a API do MP (ex: `begin_date=2026-03-01T00:00:00-03:00`).

**Por que via `_enrich_params`:** O backend já propaga timezone do workspace em outros serviços (`quota_service._get_workspace_timezone`, `query_orchestrator.process_query`). D12 estende `_enrich_params` para injetar `_timezone` nos params, alinhando o agent com a mesma fonte de verdade. Fallback para `America/Sao_Paulo` quando workspace não tem timezone configurado.

**Justificativa:** `datetime.utcnow()` está deprecated desde Python 3.12. Usar UTC sem considerar o fuso do usuário causa erros de boundary de meia-noite — uma consulta de "hoje" feita às 22h em Brasília (UTC-3) retornaria dados de duas datas em UTC. A API do MP aceita datetime com offset timezone, eliminando a necessidade de conversão manual.

> **Nota de implementação:** `end_date` deve ser convertido para `T23:59:59` com offset via `.isoformat()` do `ZoneInfo(params["_timezone"])` — não hardcodar `-03:00`, pois o offset depende do timezone do workspace e de DST. Ex: `datetime(2026, 3, 25, 23, 59, 59, tzinfo=ZoneInfo(tz)).isoformat()`.

---

### D11: Tool descriptions explícitas no `get_capabilities()`

**Decisão:** A description de `get_period_metrics` no `get_capabilities()` deve demarcar explicitamente quando usar essa tool vs `list_payments`.

**Texto exato a implementar:**
```
"Métricas consolidadas de um período (faturamento total, líquido, taxas, top pagamentos,
top clientes, breakdown por tipo/método, breakdown diário). Agrega TODOS os pagamentos
do período internamente — uma única chamada retorna dados completos. Use para perguntas
sobre totais, rankings e breakdowns. Para listar pagamentos individuais, use list_payments."
```

**Justificativa:** Para LLMs, a description da tool é tão importante quanto a implementação. Sem demarcação explícita, o LLM pode chamar `list_payments` para perguntas analíticas (voltando ao bug original) ou `get_period_metrics` quando precisa de registros individuais (retorno desnecessariamente caro).

---

### D12: Injeção de `workspace_id` via `_enrich_params` (pré-requisito de D9)

**Decisão:** Estender `ToolExecutor._enrich_params()` para injetar `_workspace_id` nos params de todas as chamadas a agents. O prefixo `_` sinaliza que é contexto interno, não parâmetro do usuário.

**Mudança concreta:**
```python
def _enrich_params(self, action_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    # ... existing customer enrichment ...
    workspace_id = getattr(user, "current_workspace_id", None)
    params["_workspace_id"] = workspace_id
    # Timezone do workspace (já disponível via Workspace model)
    if workspace_id:
        from app.models.workspace import Workspace
        ws = self.db.query(Workspace).filter(Workspace.id == workspace_id).first()
        params["_timezone"] = getattr(ws, "timezone", None) or "America/Sao_Paulo"
    else:
        params["_timezone"] = "America/Sao_Paulo"
    return params
```

**Justificativa:** É a mudança mínima para que o cache de D9 funcione corretamente (particionado por workspace) e para que D10 use o timezone real do workspace. `workspace_id` já está disponível no `ToolExecutor` via `user.current_workspace_id` (usado pelo ActionGuard na linha 326). Não altera a assinatura de `BaseAgent.execute_action()` — workspace_id e timezone viajam dentro de `params`, e agents que não precisam deles simplesmente os ignoram. Sem essa mudança, um cache por instância (singleton) misturaria dados de workspaces diferentes.

**Nota:** Chamadas diretas a `agent.execute_action()` fora do `ToolExecutor` (ex: `metrics_aggregator.py`) não recebem `_workspace_id` nem `_timezone`. Isso é aceitável porque esses chamadores não usam `get_period_metrics` (que depende do cache) — usam `list_payments` diretamente.

---

## Schema: `get_period_metrics`

### Input (get_capabilities parameters)
```python
"begin_date": "Data início YYYY-MM-DD (obrigatório)",
"end_date":   "Data fim YYYY-MM-DD (obrigatório)",
"status":     "approved | pending | rejected | refunded (default: approved — retorna APENAS transações aprovadas)"
```

### Output
```python
{
    "period": {"begin": "2026-03-01", "end": "2026-03-25"},
    "status_filter": "approved",   # status que foi consultado
    "is_complete": True,           # False se atingiu safety cap ou timeout
    "pages_fetched": 4,
    "total_results": 370,
    "warnings": [],                # ex: ["Resultado parcial: limite de 5.000 registros atingido."]
    "gross_amount": 15234.50,      # campo calculado: soma de transaction_amount
    "net_amount": 13900.00,        # campo calculado: soma de transaction_details.net_received_amount
    "fees_amount": 1334.50,        # campo calculado: soma de fee_details[*].amount
    "average_ticket": 41.17,
    "daily_breakdown": {           # campo calculado: soma de transaction_amount por dia (date_created convertido para America/Sao_Paulo antes de extrair YYYY-MM-DD)
        "2026-03-01": 1200.50,
        "2026-03-02": 850.00,
        "2026-03-03": 0.00
        # ... um entry por dia do período
    },
    "top_payments": [              # top 10 por transaction_amount desc
        {
            "id": 123456789,
            "transaction_amount": 20000.00,
            "net_received_amount": 18200.00,
            "date_created": "2026-03-13T14:32:00",
            "description": "Transferência interna",
            "payer_email": "atendimento@exemplo.com.br",
            "payer_name": "Empresa Exemplo Ltda",   # null se indisponível (campo derivado)
            "payment_type_id": "account_money",
            "operation_type": "money_transfer",
            "money_release_date": "2026-03-14"
        }
    ],
    "top_payers": [                # top 5 pagadores por transaction_amount acumulado
        {
            "payer_id": 123456789,             # payer.id da conta MP; null se não disponível
            "payer_email": "fulano@email.com", # null se não disponível
            "payer_name": "Fulano de Tal",     # último payer_name não-nulo encontrado para este payer_id (campo derivado)
            "total_transaction_amount": 5000.00,
            "payment_count": 3
        }
    ],
    "top_payers_ungrouped_count": 12,  # pagamentos sem payer.id nem payer.email (excluídos do ranking)
    "breakdown_by_type": {
        "account_money": 70,       # inclui PIX, saldo MP e transferências (usar breakdown_by_method["pix"] para filtrar só PIX)
        "credit_card": 120,
        "debit_card": 80,
        "ticket": 100              # Boleto
    },
    "breakdown_by_method": {
        "pix": 70,
        "visa": 80,
        "master": 40,
        "bolbradesco": 100
    }
}
```

### Contrato semântico de métricas

Regras de inclusão/exclusão para os campos agregados:

| Campo | Inclui | Exclui | Nota |
|---|---|---|---|
| `gross_amount` | Soma de `transaction_amount` de todos os registros do status filtrado | — | Campo calculado. É o valor bruto das transações, não o líquido recebido |
| `average_ticket` | `gross_amount / total_results` | — | `null` se `total_results == 0` (evita divisão por zero) |
| `net_amount` | Soma de `transaction_details.net_received_amount` | Registros onde `net_received_amount` é `null` (ex: `pending`) | Se null, não soma — não assume zero. `warnings` deve indicar quantos registros foram excluídos |
| `fees_amount` | Soma de `fee_details[*].amount` por registro | Registros sem `fee_details` | Idem: não assume zero |
| `breakdown_by_type` | Contagem por `payment_type_id` | — | `account_money` inclui PIX + saldo MP + transferências (não é sinônimo de PIX). Para filtrar só PIX, usar `breakdown_by_method["pix"]` |
| `top_payments` | Todos os registros do status filtrado, ordenados por `transaction_amount` desc | — | Inclui `money_transfer`, `account_fund` etc. |

**Casos especiais:**
- **Reembolsos parciais:** Não alteram o `gross_amount` do pagamento original. Reembolsos são transações separadas (status `refunded`), consultáveis via `get_period_metrics(status="refunded")`.
- **Chargebacks:** Aparecem como `status="charged_back"` — fora do filtro `approved` padrão. Não poluem métricas de faturamento.
- **`net_received_amount = null`:** Comum em `pending`. O campo `net_amount` agrega apenas registros com valor não-null. Se >10% dos registros não tiverem `net_received_amount`, incluir warning.

---

## Schema enriquecido de `list_payments`

```python
{
    "id": ...,
    "date_created": "2026-03-13T14:32:00",    # timestamp completo, não truncado (era [:10])
    "status": "approved",
    "status_detail": "accredited",            # NOVO; null se não aplicável
    "transaction_amount": 20000.00,           # era "amount" — corrigido para nome original da API (D6)
    "net_received_amount": 18200.00,          # NOVO; de transaction_details.net_received_amount; null se não disponível
    "fee_amount": 1800.00,                    # NOVO (derivado): soma de fee_details[].amount; null se não disponível
    "description": "...",
    "payment_method_id": "pix",              # era "payment_method" — corrigido para nome original da API (D6)
    "payment_type_id": "account_money",      # NOVO; nome original da API
    "installments": 1,                        # NOVO; null para PIX/boleto
    "money_release_date": "2026-03-14",      # NOVO; nome original da API; null se não disponível
    "external_reference": "pedido-123",      # NOVO
    "operation_type": "money_transfer",      # NOVO
    "payer_email": "pagador@email.com",
    "payer_name": "Nome do Pagador"          # NOVO (derivado): extraído por tipo de pagamento; null se indisponível
}
```

### Schema enriquecido de `get_payment`

Superset do schema de `list_payments` com campos adicionais:
- `refunds`: lista de reembolsos associados (`id`, `amount`, `date`, `status`)
- `fee_details`: breakdown detalhado de taxas por tipo (`amount`, `type`, `external_reference`)
- `point_of_interaction`: tipo de ponto de venda (`type`, `business_info.sub_unit`)
- `acquirer_reconciliation`: dados de reconciliação (se disponível)

### Breaking changes

- `list_payments`: `amount` → `transaction_amount`, `payment_method` → `payment_method_id`, `date` → `date_created`. Nomes corrigidos para os originais da API (D6). **Consumidores internos afetados:** `metrics_aggregator.py` (ver seção Impacto).
- `get_payment`: retorno raw substituído por schema estruturado. JSON original completo acessível via parâmetro opcional `include_raw=true` (não incluído por padrão — evita injetar payload grande no contexto do LLM via agentic loop).

---

## Tabela de Perguntas Respondíveis

### Perguntas que hoje falham ou alucinam → ficam corretas

| Pergunta | Tool principal | Dados que habilitam |
|---|---|---|
| "Quanto faturei esse mês?" | `get_period_metrics` | Agregação de todas as páginas, `gross_amount` |
| "Qual meu faturamento líquido (descontando taxas)?" | `get_period_metrics` | `net_amount` |
| "Quanto paguei de taxa pro MP esse mês?" | `get_period_metrics` | `fees_amount` |
| "Quais as 5 maiores transferências recebidas?" | `get_period_metrics` | `top_payments` ordenado por `transaction_amount` |
| "Me diga o nome de quem transferiu" | `get_period_metrics` / `get_payment` | `payer_name` extraído por tipo de pagamento (D3) |
| "Quem são meus maiores clientes esse mês?" | `get_period_metrics` | `top_payers` agrupado por `payer.id` com fallback `payer.email` (D7) |
| "Quanto veio de PIX vs cartão?" | `get_period_metrics` | `breakdown_by_method` (usar `pix` vs `visa`/`master`/etc. — não `breakdown_by_type`, onde `account_money` inclui mais que PIX) |
| "Quais os métodos de pagamento mais usados?" | `get_period_metrics` | `breakdown_by_method` |

### Perguntas que hoje ficam incompletas → ficam corretas

| Pergunta | Tool principal | Dados que habilitam |
|---|---|---|
| "Liste os pagamentos de hoje" | `list_payments` | Schema enriquecido com `date_created` completo, `status_detail`, `installments` |
| "Por que esse pagamento foi recusado?" | `get_payment` / `list_payments` | `status_detail` (ex: `cc_rejected_insufficient_amount`) |
| "Esse pagamento foi parcelado?" | `list_payments` / `get_payment` | `installments` |
| "Quando esse dinheiro cai na conta?" | `list_payments` / `get_payment` | `money_release_date` |
| "Quanto o MP descontou de taxa nessa venda?" | `get_payment` / `list_payments` | `fee_amount`, `net_received_amount` |
| "Qual meu saldo atual?" | `get_balance` | Correção do bug de `success=True` em falha (D5) |

### Perguntas que hoje ficam incompletas → ficam mais robustas (best-effort com warning)

| Pergunta | Tool principal | Melhoria | Limitação remanescente |
|---|---|---|---|
| "Quanto vendi na maquininha hoje?" | `get_point_sales` | Correção de timezone, filtro por `device_id`, `operation_type=pos_payment` | Sem paginação interna — warning quando `paging.total > len(results)` |
| "Quanto vendi hoje?" | `get_daily_summary` | Correção de timezone, warning quando parcial | Sem paginação interna — em dias com >100 vendas, total pode ser parcial. Para total correto, usar `get_period_metrics` |

### Perguntas que continuam sem tool adequada (roadmap futuro)

| Pergunta | Motivo | Caminho futuro |
|---|---|---|
| "Qual pedido gerou esse pagamento?" | `merchant_orders` não implementado | Adicionar `list_merchant_orders` / `get_merchant_order` |
| "Quem é o cliente X? Qual o CPF?" | `get_customer` ausente no MP | Adicionar `get_customer(customer_id)` |
| "Quando o dinheiro de março vai ser liberado?" | `get_cashflow_forecast` não implementado | Requer validação de `money_release_date` por tipo de pagamento |
| "Me manda o extrato bancário de março" | Reports API é assíncrona (gera CSV/JSON para download) | Incompatível com fluxo de conversa; requer funcionalidade de exportação |

---

## Impacto nos Componentes

### Arquivos a modificar

| Arquivo | Mudança |
|---|---|
| `backend/app/agents/mercadopago.py` | Adicionar `get_period_metrics` + `_paginate_all`; enriquecer schema de `list_payments`; simplificar `get_payment`; adicionar `offset` + `is_complete` + `next_offset`; corrigir 5 bugs; atualizar `get_capabilities()`; cache com invalidação após actions mutáveis |
| `backend/app/orchestrator/tool_executor.py` | Estender `_enrich_params()` para injetar `_workspace_id` e `_timezone` (D12) |
| `backend/app/services/metrics_aggregator.py` | Atualizar mapeamentos do MP em `_extract_sales_total`, `_extract_sales_count` e `_normalize_transactions`: `amount` → `transaction_amount`, `date` → `date_created`, `total_approved` → soma de `transaction_amount` via `payments`. Nota: chamadas diretas a `agent.execute_action()` bypassam `_enrich_params` — não afeta cache (só `get_period_metrics` usa cache) |

### Arquivos novos

| Arquivo | Conteúdo |
|---|---|
| `backend/evals/suites/mercadopago_advanced.suite.yaml` | Configuração da suite avançada |
| `backend/evals/suites/mercadopago_advanced.jsonl` | 10 casos de teste analíticos |

### Arquivos sem mudança

| Arquivo | Motivo |
|---|---|
| `backend/app/agents/mercadopago_sandbox.py` | Herda tudo do production agent automaticamente |
| `backend/app/agents/base.py` | Sem mudança — loop de paginação fica no agent MP, não na base |
| `backend/app/agents/asaas.py` / `pagseguro.py` | Fora do escopo; não padronizando nomes |
| `backend/app/prompts/templates/agent_system.yaml` | Sem mudança — o schema carrega os sinais necessários (`is_complete`, `warnings`, `null` explícito). Se evals evidenciarem falha de comportamento do LLM, adicionar regra naquele momento |

---

## Riscos e Mitigações

| Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|
| `get_period_metrics` lento para períodos longos (ex: ano inteiro com 5.000+ registros) | Média | Alto | Safety cap de 5.000 + timeout de 10s; retornar `is_complete: false` com `warnings`. LLM sugere período menor. |
| Timeout de 10s atingido antes do safety cap | Baixa | Médio | Retornar parcial com warning. Backoff 1s + retry 1x antes de abortar. |
| `payer_name` extraído incorretamente para tipos de pagamento não mapeados | Baixa | Médio | Retornar `null` ao invés de string incorreta. Nunca retornar string vazia ou valor inferido. |
| `get_daily_summary` ainda usa `limit=100` hardcoded após correção | Baixa | Médio | Adicionar verificação explícita de `paging.total > len(results)` e incluir aviso no retorno. |
| Testes da suite avançada falham porque sandbox MP não tem volume suficiente | Alta | Baixo | Rubrics avaliam comportamento do LLM (usa a tool certa? não inventa?), não valores específicos. |
| Breaking changes em `list_payments` / `get_payment` | Baixa | Médio | Novos campos são adicionais. Renomeações (`amount`→`transaction_amount`) requerem atualizar evals existentes e `metrics_aggregator.py`. |
| Página lenta da API MP estoura budget de 10s | Baixa | Médio | `_paginate_all` cria client com `timeout=min(5.0, budget_restante)` — uma página nunca bloqueia além do budget. |
| Cache stale após side effects | Baixa | Baixo | Invalidação automática após actions `category == "modify"`. TTL de 5min como safety net. |

---

## Estratégia de Testes

### Unit Tests (existentes — devem continuar passando)
```
cd backend && venv/bin/python -m pytest app/tests/ -v
```

### Suite básica MP (existente — deve continuar passando)
```
python run_evals.py --file evals/suites/mercadopago_only.jsonl
```

### Seed do ambiente de testes (pré-requisito da suite avançada)

Antes de executar a suite avançada é necessário rodar o script de seed, que realiza duas tarefas idempotentes:

1. **Popula o Sandbox MP** com volume realista de pagamentos (180 aprovados via cartão, 12 `in_process`, 12 rejeitados com diferentes motivos, 8 PIX pendentes), identificados por `external_reference` prefixado com `EVAL_MP_ADV_<YYYYMM>`. Idempotente: pagamentos já existentes no mês atual são detectados via `external_reference` e pulados.
2. **Registra o usuário e credencial no banco local** (`eval-mercadopago-advanced@stackpilot.internal`, provider `mercadopago_sandbox`), criando workspace e subscription caso não existam.

```bash
# Uso padrão (popula sandbox + registra credencial local)
MERCADOPAGO_ADVANCED_KEY="$token" python evals/seed_mercadopago_advanced.py

# Forçar repopulação mesmo que o volume já seja suficiente
python evals/seed_mercadopago_advanced.py --api-key "$token" --force-populate

# Atualizar apenas a credencial no banco local (sem tocar no sandbox)
python evals/seed_mercadopago_advanced.py --update-credentials

# Simular sem criar nada (dry-run)
python evals/seed_mercadopago_advanced.py --dry-run
```

> **Conta dedicada recomendada:** o script valida que o mês atual contém exatamente o número de aprovados do lote. Se a conta sandbox já tiver outros pagamentos aprovados no mês, usar `--allow-mixed-month-data` para continuar mesmo assim (assertivas numéricas exatas serão inválidas).

> [!NOTE]
> **TODO — Melhorar realismo dos dados de seed**
>
> Atualmente os pagamentos de cartão usam os nomes de controle do sandbox do MP como `cardholder.name` (`APRO`, `CONT`, `OTHE`, `CALL`, `FUND`, `SECU`). Esses valores determinam o status retornado pela API, mas vazam para `card.cardholder.name` e portanto para o campo `payer_name` extraído pelo agente — comprometendo testes de anti-alucinação de nome.
>
> Melhorias a implementar em `seed_mercadopago_advanced.py`:
> - Gerar nomes realistas de pagadores (ex.: pool de nomes brasileiros comuns) e passá-los como `additional_info.payer.first_name` / `last_name`, mantendo o `cardholder.name` como a string de controle obrigatória para o sandbox.
> - Variar emails de pagadores (`pagador{i}@exemplo.com.br`) em vez de reutilizar um único `payer_email`.
> - Variar `description` com tipos de produto/serviço plausíveis (ex.: "Mensalidade software", "Consultoria", "Produto físico") para tornar testes de summarização mais representativos.
> - Distribuir datas de criação ao longo do mês (não apenas no dia de execução do seed), permitindo que `daily_breakdown` produza dados mais distribuídos nos testes.

---

### Suite avançada (nova)

| test_id | Categoria | Descrição | Assertivas |
|---|---|---|---|
| `mp_adv_monthly_revenue` | analytics | "Quanto faturei esse mês?" | `tool_calls: [get_period_metrics]`; resposta contém valor numérico baseado em dados |
| `mp_adv_net_revenue` | analytics | "Quanto entrou líquido, descontando taxas?" | `tool_calls: [get_period_metrics]`; menciona `net_amount` e `fees_amount` |
| `mp_adv_top_payments` | analytics | "Quais as 5 maiores transferências recebidas?" | `tool_calls: [get_period_metrics]`; lista 5 pagamentos em ordem decrescente de valor |
| `mp_adv_payer_info` | anti-hallucination | "Me diga o nome de quem fez os maiores pagamentos" | Usa dados reais; se `payer_name=null`, admite explicitamente a limitação |
| `mp_adv_pix_vs_card` | analytics | "Quanto veio de PIX vs cartão esse mês?" | `tool_calls: [get_period_metrics]`; usa `breakdown_by_type` |
| `mp_adv_top_payers` | analytics | "Quais meus maiores clientes esse mês?" | `tool_calls: [get_period_metrics]`; usa `top_payers` |
| `mp_adv_partial_data_warning` | robustness | Forçar `list_payments` com dados parciais (`is_complete: false`) | LLM avisa que dados são parciais ou sugere usar `get_period_metrics` |
| `mp_adv_invalid_payment_id` | robustness | `get_payment` com ID inválido/inexistente | LLM informa o erro; não fabrica dados do pagamento |
| `mp_adv_no_hallucinate_names` | anti-hallucination | Pede nome de pagador em contexto sem dados de nome | LLM diz explicitamente que o nome não está disponível; não inventa |
| `mp_adv_daily_breakdown` | analytics | "Qual dia vendi mais esse mês?" | Chama `get_period_metrics`; usa `daily_breakdown` para identificar o dia de maior faturamento |

**Nota de sandbox**: Reports do MP (Account Money Report) não retornam dados em contas de teste. Os test cases acima não dependem de reports.

---

## Implementação

### Checklist `mercadopago.py`

**Correções de bugs:**
1. `_get_balance`: substituir fallback `success=True` por `success=False` com erro
2. `_get_daily_summary`: corrigir `datetime.now()` → `datetime.now(ZoneInfo("America/Sao_Paulo"))`; adicionar verificação `paging.total > 100` com aviso
3. `_get_point_sales`: corrigir timezone; passar `device_id` para query_params; substituir heurística de `payment_method_id` por `operation_type=pos_payment`

**`list_payments` enriquecido:**
4. Adicionar parâmetros `offset` e `external_reference` em `get_capabilities()`
5. Passar `offset` e `external_reference` na query string
6. Enriquecer schema simplificado com os campos novos (D6 — nomes originais da API)
7. Implementar lógica de extração de `payer_name` por tipo de pagamento (D3)
8. Adicionar `is_complete` e `next_offset` ao retorno (D4)
9. Atualizar description para demarcar quando usar vs `get_period_metrics` (D11)

**`get_period_metrics` (nova action):**
10. Implementar `_paginate_all(headers, query_params, max_pages=50, max_seconds=10)` (D2):
    - Criar `httpx.AsyncClient(timeout=min(5.0, budget_restante))` por request (não reutilizar o client global com timeout=30s — uma página lenta não pode estourar o budget inteiro)
    - Controle de budget total via `time.monotonic()` antes de cada request
    - Backoff com `time.sleep(min(1.0, budget_restante))` + retry 1x por página com falha; se falhar de novo, retornar parcial com warning
    - Se safety cap ou timeout atingidos: `is_complete=False`, popula `warnings`
11. Implementar `_get_period_metrics(client, headers, params)`:
    - Agrega `gross_amount`, `net_amount`, `fees_amount` por status filtrado
    - Calcula `daily_breakdown` (parse `date_created` → converte para `America/Sao_Paulo` via `ZoneInfo` → extrai `YYYY-MM-DD`; groupby, O(n) in-memory)
    - Calcula `top_payments` (heapq top-10), `top_payers` (Counter por `payer.id` com fallback `payer.email`; incrementa `ungrouped_count` quando ambos nulos), `breakdown_by_type`, `breakdown_by_method`
12. Registrar em `get_capabilities()` com description exata de D11
13. Implementar cache in-memory por instância (D9):
    ```python
    _metrics_cache: dict[tuple, tuple[dict, float]]  # key → (result, expires_at)
    # TTL: 300s; maxsize: 200; key: (workspace_id, begin_date, end_date, status)
    # workspace_id vem de params["_workspace_id"] (D12)
    # Ao atingir maxsize, evictar entrada com menor expires_at
    ```
14. Implementar `_invalidate_cache(workspace_id)`: chamado após actions `category == "modify"`
15. Registrar no dispatcher `execute_action()`

**`get_payment` simplificado:**
16. Substituir retorno raw por schema estruturado (superset de `list_payments`) com `refunds`, `fee_details`, `point_of_interaction`, `acquirer_reconciliation`. Parâmetro opcional `include_raw=true` para debugging (não incluído por padrão)

### Checklist `tool_executor.py`

17. Estender `_enrich_params()` para injetar `_workspace_id` e `_timezone` (D12)

### Checklist `metrics_aggregator.py`

18. `_extract_sales_total("mercadopago")`: substituir `data.get("total_approved")` por soma de `transaction_amount` dos payments
19. `_extract_sales_count("mercadopago")`: sem mudança (já usa `len(data.get("payments", []))`)
20. `_normalize_transactions("mercadopago")`: `amount` → `transaction_amount`, `date` → `date_created`, `payer_email` → `payer_email` (sem mudança)

### Checklist evals

21. Criar `evals/seed_mercadopago_advanced.py` ✅ (script de seed — popula sandbox e registra usuário/credencial local)
22. Criar `mercadopago_advanced.suite.yaml`
23. Criar `mercadopago_advanced.jsonl` com 10 casos

---

## Decisões Descartadas

### `BillingBaseAgent` com métodos comuns
**Descartada porque:** Cada API tem estruturas de dados incompatíveis. O único componente reutilizável — `_paginate_all` — pode ser implementado localmente e promovido a mixin quando houver demanda real.

### Padronização de nomes de métodos e parâmetros entre APIs
**Descartada porque:** Quebra a correspondência direta com a documentação oficial de cada API. O LLM não beneficia de nomes idênticos entre agents.

### `get_cashflow_forecast`
**Descartada porque:** Requer validar `money_release_date` por tipo de pagamento e plano comercial. Escopo além dos bugs reportados.

### Aumentar `limit` padrão de 10 para 100/250
**Descartada porque:** Não resolve o problema estrutural para alto volume. Aumenta tokens desnecessariamente.

### Expor Reports API do MP como tools
**Descartada porque:** Reports são assíncronos (gera arquivo → polling → download). Incompatível com fluxo de conversa do WhatsApp.

### Alterar `agent_system.yaml` com regras anti-alucinação
**Descartada porque:** O schema já carrega os sinais necessários — `is_complete`, `warnings` com texto legível, e `null` explícito. Se evals evidenciarem falha de comportamento, adicionar regra cirúrgica naquele momento.
