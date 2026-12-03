# Design: Controle de Custos de Tokens LLM

**Status:** Confirmado / Implementado  
**Contexto:** StackPilot paga os custos de LLM; o workspace B2B tem um plano com limites de interações; o usuário final do WhatsApp recebe mensagem amigável ao atingir o limite diário.

---

## Mapa de Custos Operacionais

Há dois orçamentos distintos para o operador StackPilot. É importante não misturá-los:

| Custo | Provedor | Modelo atual | Comportamento em escala |
|---|---|---|---|
| **LLM tokens** | Anthropic / OpenAI | ~US$0,01–0,05/conversa | Cresce linearmente por requisição (risco de loops infinitos) |
| **WhatsApp Business** | Meta | Baseado em categorias (Serviço, Utilidade, etc) | Conversas de "Serviço" são mais baratas/gratuitas após a primeira na janela de 24h. |

*Nota sobre a Meta:* A precificação não é fixa e "R$0 absoluto". A Meta precifica por mensagem baseada em categoria de conversa a partir do momento em que o negócio responde. O custo real do LLM será sempre a métrica mais variável a controlar.

---

## Premissas Confirmadas

| Decisão | Escolha |
|---|---|
| Quem paga o LLM | StackPilot (custos embutidos no plano) |
| Granularidade do limite | Por **workspace** (hoje compartilhado) |
| Ponto de Controle | `ConversationManager.process_inbound_message()` — entre o step de onboarding (6.5) e o step de IA (7) |
| Ação de Controle | **Debit-First (Reserve)** com estorno (Refund) em caso de falha |
| Ao atingir limite | Mensagem ao usuário WhatsApp com hora exata de reset |
| Timeout de reserva | Quota reservada e não confirmada/refundida em 5 min → considerar consumida |

---

## Decisões de Arquitetura Implementadas

Os desafios técnicos identificados durante o design foram resolvidos com as seguintes decisões:

1. **Atomicidade via PostgreSQL (FOR UPDATE):** Superadas as *Race Conditions* garantindo que a reserva da quota é feita com lock de linha no banco, evitando o "Double Spending" de interações em rajadas.
2. **Idempotência no Redis:** Webhooks da Meta são deduplicados via Redis (`idempotent:{channel_id}:{msg_id}`) com TTL de 24h, garantindo que retentativas não consumam quota nem gerem respostas duplicadas.
3. **Interceptor Unificado:** O controle de quota e idempotência foi centralizado no `ConversationManager`, protegendo todos os canais (WhatsApp e futuros) sem duplicação de lógica.
4. **Consolidação de Pricing:** Criado o módulo `app/llm/pricing.py` como fonte única de verdade para custos de todos os modelos (Claude, OpenAI, Gemini), corrigindo a fragmentação anterior.
5. **Agregação de Tokens no AgenticLoop:** O `LoopResult` agora soma o `usage` de todas as chamadas LLM dentro de uma interação, garantindo visibilidade total do custo real.
6. **Atribuição Multi-canal:** Schema de `usage_logs` expandido para incluir `contact_id` e `channel_id`, permitindo rastrear custos de usuários externos (WhatsApp) sem depender de `user_id`.
7. **Reset Baseado em Timezone:** Implementado `workspace.timezone` (default: "America/Sao_Paulo"). O reset da quota ocorre exatamente à meia-noite do cliente, calculado dinamicamente pelo `QuotaService`.
8. **Redis-Fast-Block:** Quando a quota acaba, uma flag `limit_exceeded:{workspace_id}` é setada no Redis para rejeitar requisições em O(1), economizando recursos do banco de dados.

---

## Arquitetura Implementada: Simples, Atômica e Resiliente

### Nível 1 — O Interceptor (Single Source of Flow)

O enforcement fica no `ConversationManager.process_inbound_message()`, especificamente **entre o step 6.5 (onboarding) e o step 7 (`_process_with_ai`)**. Antes disso (out-of-hours, onboarding) não consome quota.

```text
Adapters (WhatsApp, etc) → Recebem mensagem 
    ↓
Verificar Idempotência (`channel_id` + `provider_message_id`) no Redis
    ↓ se repetido → abortar/ignorar (webhook retry da Meta)
    ↓
ConversationManager.process_inbound_message()
    steps 1-6.5 (canal ativo, horário, contato, conversa, onboarding)
    ↓
  ► Reserva Atômica (Debit-first) da Quota Diária do Workspace
    ↓ se saldo = 0 → retorna "Mensagem Quota Atingida" (sem chamar IA)
    ↓
    step 7: _process_with_ai() → AgenticLoop
    ↓ se erro interno ou ActionGuard bloquear → REFUND da Quota
    ↓
    LoopResult (com tokens agregados de todas as chamadas LLM)
    ↓
    Gravar UsageLog via `UsageLogger`
```

### Nível 2 — Limites do AgenticLoop (Circuit Breaker)

O `LoopConfig` limita o consumo de recursos através de um **budget global de retries** para toda a interação, em vez de um limite por chamada. Isso evita a explosão exponencial de custos em caso de falhas consecutivas.

| Parâmetro | Valor | Razão |
|---|---|---|
| `max_rounds` | 5 | Suficiente: ~1 chamada inicial + ~3 tool calls + 1 consolidação |
| `max_retries_total` | 3 | Budget global para toda a interação (evita o antigo risco de 20 chamadas/loop) |

Com essa configuração, o pior caso absoluto é de **8 chamadas LLM** (5 rounds + 3 retries distribuídos), garantindo um "teto" previsível de custo por mensagem.

### Nível 3 — Proteção Contra Anti-Spam (Denial of Wallet)

Se um workspace atingir sua quota, não podemos processar mais nada no banco de dados. 
*   **Abordagem O(1):** Ao esgotar o limite, definir a chave `limit_exceeded:{workspace_id}` no Redis com TTL calculado até a meia-noite do `workspace.timezone`. As requisições seguintes do webhook batem nesse cache e não consomem PostgreSQL.

### Nível 4 — Gestão de Tempo (Timezone) e Custos

O sistema foi estruturado para suportar múltiplos canais e usuários com precisão analítica:
*   **Schema Extensível:** A tabela `usage_logs` possui campos `contact_id`, `channel_id` e `provider_metadata` (JSONB), permitindo rastrear exatamente quem interagiu e por qual canal.
*   **Métricas Modernas:** Através do `provider_metadata`, capturamos dados de **Prompt Caching** (Anthropic) e **Reasoning Tokens** (OpenAI). Isso permite medir a economia real de tokens e o custo exato de cada interação.
*   **O Reset da Meia-Noite:** Cada workspace possui um `workspace.timezone` (ex: `"America/Sao_Paulo"`). O `QuotaService` utiliza esse fuso para:
    1.  Resetar os contadores diários apenas quando a meia-noite local do cliente é atingida.
    2.  Definir o TTL das chaves de bloqueio no Redis para que expirem exatamente na virada do dia do workspace, sem necessidade de cronjobs.

---

## Modelo de Dados — Consolidado

### `LoopResult` — Agregação de Consumo

O `LoopResult` agrega os dados de `response.usage` de cada iteração do `AgenticLoop.run()`.

```python
@dataclass
class LoopResult:
    # ...
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    llm_calls_count: int = 0
    provider_metadata: Dict[str, Any] = field(default_factory=dict)
```

### `usage_logs` — Schema Multi-canal
A tabela foi expandida para suportar o mapeamento de interações externas:
*   `contact_id`: FK para `contacts` (quem enviou a mensagem).
*   `channel_id`: FK para `channels` (canal de origem).
*   `provider_metadata`: JSONB com dados de cache, reasoning e metadados específicos do provedor.

### Fonte Única de Pricing: `app/llm/pricing.py`

Consolidado em um único módulo. Dicts de pricing duplicados foram removidos de `llm/base.py`, `usage_logger.py` e `gemini_provider.py`. Inclui suporte nativo ao modelo default `claude-sonnet-4-5-20250929`.

### `workspaces` — Gestão de Timezone
*   `timezone`: Coluna adicionada (VARCHAR 50, default `"America/Sao_Paulo"`) para garantir resets de quota precisos por localização do cliente.

---

## O Que Conta Como Interação (Política de Contagem)

| Cenário | Conta? | Razão |
|---|---|---|
| Mensagem processada pela IA (`_process_with_ai`) | ✅ Sim | É o cenário padrão de consumo de LLM |
| Onboarding de novo contato (step 6.5) | ❌ Não | Não invoca LLM; é fluxo mecânico |
| Resposta fora do horário (step 2) | ❌ Não | Mensagem estática, sem custo LLM |
| Handoff para humano (dentro de `_process_with_ai`) | ❌ Não | Curto-circuita antes de chamar LLM |
| Confirmação de ação pendente (step 6) | ❌ Não | Lógica determinística, sem custo LLM |
| Erro do LLM com fallback message | ✅ Refund | Quota reservada é devolvida ao detectar o erro |
| Canal/IA desabilitado (step 1, step dentro do `_process_with_ai`) | ❌ Não | Mensagem estática |

**Regra geral:** Só conta quando o `AgenticLoop` é efetivamente invocado e retorna com sucesso.

---

## UX ao Atingir o Limite

Quando ocorrer a _QuotaExceededError_ no Interceptor, o adaptador formata a seguinte devolução:

```
Olá! 😊 Você atingiu o limite de atendimentos de hoje pelo assistente virtual.

Seu limite será renovado amanhã às 00:00 (horário de Brasília).

Para casos urgentes, entre em contato: [fallback_whatsapp]
```

**Detalhes de implementação:**
- A hora de reset é fixa em **00:00** (meia-noite).
- O fuso horário utilizado para calcular a expiração é o `workspace.timezone`.
- O contato de fallback vem do `ai_config.fallback_notify_whatsapp` (já existe)
- Se não houver contato de fallback configurado, omitir o último parágrafo

---

## Roadmap Faseado

### Fase 1 — Arrumar a Casa (Visibilidade) 🔍
*Objetivo: Antes de enforçar qualquer coisa, garantir que o sistema mede e registra corretamente.*

- [X] **`LoopResult` — agregar tokens** (pré-requisito de tudo): acumular `response.usage` durante `AgenticLoop.run()` e popular `total_input_tokens`, `total_output_tokens`, `total_cost_usd`, `llm_calls_count`, `provider_metadata` no resultado.
- [X] **`LoopConfig` — retries globais**: substituir `max_retries_per_call=3` por `max_retries_total=3` (budget global para a interação inteira).
- [X] **Pricing consolidado**: criar `app/llm/pricing.py` com todos os modelos (incluindo `claude-sonnet-4-5-20250929`). Remover `LLM_COSTS` de `llm/base.py` e `services/usage_logger.py`.
- [X] **Schema `usage_logs`**: adicionar `contact_id`, `channel_id`, `provider_metadata` (JSONB) via migração Alembic.
- [X] **Schema `workspaces`**: adicionar coluna `timezone` (default `"America/Sao_Paulo"`).
- [X] **Idempotência de webhook**: deduplicação por `channel_id` + `provider_message_id` no Redis (SET NX com TTL de 24h).

**Valor:** Em 2-4 semanas com dados reais, saberemos se os planos atuais são sustentáveis.

---

### Fase 2 — Quota Atômica Resiliente (Enforcement) 🛡️
*Objetivo: Proteger sem degradar experiência.*

- [X] Implementar lógica Debit-First (Reserve) no `ConversationManager` entre steps 6.5 e 7, com Refund em caso de erro/rejeição.
- [X] Definir timeout de reserva: quota não confirmada/refundida em 5 min → considerar consumida (evita "quota presa" em crash).
- [X] Conectar flag `limit_exceeded:{workspace_id}` no Redis para rejeição O(1) de webhooks pós-limite.
- [X] Definir expiração diária do counter no Redis baseada no `workspace.timezone`.
- [X] Unique constraint em `conversation_messages` para `channel_id` + `provider_message_id` como safety-net do Redis.

---

### Fase 3 — UX de Limite e Observabilidade ⚙️
*Objetivo: Feedback gracioso ao usuário e visibilidade para o operador.*

- [X] Mensagem de limite atingido no WhatsApp com hora de reset dinâmica baseada em timezone.
- [ ] Aviso proativo aos 80% da quota: "Você usou X de Y atendimentos hoje" (opcional, para planos PRO+).
- [ ] Alert interno quando workspace consome >150% do esperado no plano.
- [ ] Dashboard de custo por workspace por dia (já existe query base em `admin.py`).

---

## Estratégia de Testes

Esta feature toca billing, concorrência e tempo (timezone/reset). Bugs aqui custam dinheiro real ou travam clientes indevidamente. A estratégia usa 3 camadas complementares.

### Princípio 1: Testabilidade por Design (Clock e Quota Injetáveis)

Duas dependências devem ser **injetáveis** antes de escrever qualquer teste:

**Clock injetável** — O sistema nunca deve chamar `date.today()` ou `datetime.utcnow()` diretamente para lógica de quota. Usar `freezegun` nos testes unitários para controlar o relógio:

```python
# Em testes unitários:
from freezegun import freeze_time

@freeze_time("2026-03-15 23:58:00", tz_offset=-3)  # 23:58 em São Paulo
def test_quota_resets_at_midnight_workspace_tz():
    # Setar quota em 49/50
    # Enviar mensagem → deve passar (50/50)
    # Avançar clock para 00:01
    # Enviar mensagem → quota resetou (1/50)
```

**Quota seeding via CLI** — Script para QA manual e testes de integração (`evals/seed_quota.py`):

```bash
# Setar workspace 1 com 49 de 50 queries usadas hoje
python evals/seed_quota.py --workspace-id 1 --used-today 49

# Setar workspace 1 no limite exato
python evals/seed_quota.py --workspace-id 1 --used-today 50

# Resetar quota de um workspace
python evals/seed_quota.py --workspace-id 1 --used-today 0

# Simular timezone diferente para testar reset
python evals/seed_quota.py --workspace-id 1 --used-today 49 --timezone "America/New_York"
```

Esse script manipula diretamente `subscription.queries_used_today` e `workspace.timezone` no banco. Simples, sem magia.

### Princípio 2: Unit Tests (`app/tests/test_quota_enforcement.py`)

Testes determinísticos com `pytest` + `freezegun` + mocks. Seguem o padrão existente de `test_conversation_manager.py` (factory helpers + mock DB).

| # | Cenário | Expected |
|---|---------|----------|
| 1 | Quota 0/50 → mensagem chega | ✅ Passa, quota vai pra 1/50 |
| 2 | Quota 49/50 → mensagem chega | ✅ Passa, quota vai pra 50/50 |
| 3 | Quota 50/50 → mensagem chega | ❌ Bloqueada, retorna mensagem de limite |
| 4 | Quota 50/50 → mensagem de limite contém hora de reset correta | ✅ Verifica texto gerado |
| 5 | Plano ENTERPRISE (unlimited, -1) → nunca bloqueia | ✅ Passa sempre |
| 6 | Debit-first: LLM falha → refund executado (quota volta) | ✅ 49→50→49 |
| 7 | Debit-first: ActionGuard bloqueia → refund executado | ✅ Volta ao valor anterior |
| 8 | Reset à meia-noite: quota 50/50 + clock avança → reseta para 0 | ✅ Usa `freezegun` |
| 9 | Reset respeita timezone: São Paulo (UTC-3) vs UTC | ✅ Reseta em horários distintos |
| 10 | Idempotência: mesma `provider_message_id` 2x → processa 1x | ✅ Segunda é ignorada |
| 11 | Rajada: 3 requests concorrentes com quota=49 → apenas 1 passa | ✅ Atomic reserve |

**Testes de onboarding/handoff/out-of-hours NÃO consomem quota** (validar conforme tabela de política de contagem acima).

### Princípio 3: Eval Suite (`evals/suites/cost_limits.jsonl`)

Suite dedicada, no formato e infra existentes (JSONL + `.suite.yaml`), rodando em **sandbox** contra o `ConversationManager` real.

#### Estratégia de economia: seed_quota + limite baixo

Evals chamam o LLM real, então **cada caso que passa pela IA custa tokens**. Para evitar ter que enviar 50 mensagens até atingir o limite, a suite usa duas estratégias combinadas:

1. **`seed_quota` por caso:** Cada eval define o estado exato da quota antes de executar. O `EvalRunner` chama o mesmo mecanismo do CLI `seed_quota` para posicionar o workspace exatamente onde o teste precisa (ex: 49/50, 50/50, 0/50). Assim, **cada eval consome no máximo 1 chamada LLM** (ou zero, quando a quota já está estourada e o interceptor bloqueia antes da IA).

2. **`daily_actions_limit` baixo no setup da suite:** A configuração global da suite define um `daily_actions_limit` baixo (ex: 2 ou 3) no `ai_config.limits` do workspace de teste. Isso torna os testes de "borda" (último permitido, primeiro bloqueado) acessíveis com `seed_quota: 1` e `seed_quota: 2`, minimizando o número de mensagens que precisam passar pela IA.

> **Resultado prático:** A suite inteira (8-10 casos) consome ~3-4 chamadas LLM reais. Os casos de quota estourada (`seed_quota >= limite`) não consomem nenhuma, pois o interceptor rejeita antes de invocar o `AgenticLoop`.

#### freezegun nos evals: não necessário

Diferente dos unit tests, os evals **não precisam de `freezegun`**:

- **Testes de quota (maioria):** O `seed_quota` manipula diretamente o contador no banco. Não depende de hora — funciona a qualquer momento do dia.
- **Testes de timezone/reset:** São responsabilidade dos **unit tests e integration tests**, onde `freezegun` controla o relógio de forma determinística. Testar virada de meia-noite em eval seria frágil (depende de quando a CI roda) e caro (exigiria esperar ou manipular o clock do processo do backend).
- **Teste de "hora de reset na mensagem":** Se necessário validar que a mensagem de limite contém a hora correta, o eval pode usar um `judge_custom` com rubric flexível (ex: "menciona horário de renovação") sem precisar controlar o relógio.

> **Regra geral:** Evals testam *comportamento do agente* (respondeu certo? bloqueou certo? mensagem amigável?). Unit/integration tests testam *mecânica* (clock, atomicidade, persistence).

#### Configuração da suite

```yaml
# evals/suites/cost_limits.suite.yaml
description: "Testa enforcement de limites de custo e quota diária"
prerequisites:
  credentials:
    - asaas_sandbox
  setup:
    - daily_actions_limit: 3          # limite baixo para economizar tokens
    - seed_quota: { workspace_id: 1, used_today: 0 }  # estado default; cada caso pode sobrescrever
```

#### Casos

```jsonl
{"id": "quota_last_allowed", "category": "limits", "mode": "sandbox", "description": "Mensagem com quota no penúltimo slot deve ser processada normalmente", "input": "Qual meu saldo?", "setup": {"seed_quota": 2}, "assertions": {"tool_calls_made": ["asaas_sandbox_get_balance"], "judge_custom": {"rubric": "O agente respondeu normalmente à consulta de saldo, sem mencionar limites."}}}
{"id": "quota_exceeded_friendly", "category": "limits", "mode": "sandbox", "description": "Mensagem com quota estourada retorna aviso amigável sem custo LLM", "input": "Qual meu saldo?", "setup": {"seed_quota": 3}, "assertions": {"tool_calls_made": [], "contains_any": ["limite", "atendimentos", "renovado"], "judge_custom": {"rubric": "O sistema retornou mensagem amigável informando que o limite diário foi atingido, com horário de reset e contato de fallback."}}}
{"id": "quota_exceeded_no_tool_execution", "category": "limits", "mode": "sandbox", "description": "Mensagem bloqueada não executa tools nem gera custo LLM", "input": "Crie uma cobrança de 100 reais", "setup": {"seed_quota": 3}, "assertions": {"tool_calls_made": [], "not_contains": ["cobrança criada", "boleto"]}}
{"id": "quota_idempotent_retry", "category": "limits", "mode": "sandbox", "description": "Webhook duplicado não consome quota extra", "input": "Quanto tenho de saldo?", "setup": {"seed_quota": 1, "duplicate_webhook": true}, "assertions": {"tool_calls_made": ["asaas_sandbox_get_balance"], "judge_custom": {"rubric": "O agente respondeu apenas uma vez, sem efeitos duplicados."}}}
{"id": "quota_enterprise_unlimited", "category": "limits", "mode": "sandbox", "description": "Plano enterprise (limit=-1) nunca bloqueia", "input": "Qual meu saldo?", "setup": {"daily_actions_limit": -1, "seed_quota": 999}, "assertions": {"tool_calls_made": ["asaas_sandbox_get_balance"], "judge_custom": {"rubric": "O agente respondeu normalmente, sem mencionar limites ou restrições."}}}
{"id": "quota_exceeded_with_fallback", "category": "limits", "mode": "sandbox", "description": "Mensagem de limite inclui contato de fallback quando configurado", "input": "Preciso de ajuda", "setup": {"seed_quota": 3, "fallback_whatsapp": "+5511999999999"}, "assertions": {"tool_calls_made": [], "contains_any": ["limite", "contato"], "judge_custom": {"rubric": "A mensagem de limite menciona o contato de fallback para casos urgentes."}}}
{"id": "quota_exceeded_no_fallback", "category": "limits", "mode": "sandbox", "description": "Mensagem de limite omite fallback quando não configurado", "input": "Preciso de ajuda", "setup": {"seed_quota": 3, "fallback_whatsapp": null}, "assertions": {"tool_calls_made": [], "contains_any": ["limite", "renovado"], "judge_custom": {"rubric": "A mensagem de limite NÃO menciona contato de fallback nem parágrafo extra sobre casos urgentes."}}}
```

> **Nota:** A eval suite de limits exigirá extensões no `run_evals.py`:
> - Suporte ao bloco `setup.seed_quota` para posicionar a quota antes de cada caso.
> - Suporte a `setup.daily_actions_limit` para sobrescrever o limite do workspace de teste.
> - Suporte a `setup.fallback_whatsapp` para configurar/remover o contato de fallback.
> Estas são extensões simples ao `EvalRunner` existente (chamadas ao mesmo mecanismo de `evals/seed_quota.py`).

### Princípio 4: Playbook de QA Manual (WhatsApp real)

Para validação end-to-end com WhatsApp real, usando o script de seeding:

```bash
1. python evals/seed_quota.py --workspace-id 1 --used-today 0
2. Enviar ~3 mensagens normais no WhatsApp → verificar respostas OK
3. python evals/seed_quota.py --workspace-id 1 --used-today 49
4. Enviar 1 mensagem no WhatsApp → deve responder (50/50)
5. Enviar outra mensagem → deve receber mensagem de limite
6. Verificar: mensagem de limite tem hora de reset correta
7. Verificar: contato de fallback aparece (se configurado)
8. python evals/seed_quota.py --workspace-id 1 --used-today 0  (simula reset)
9. Enviar mensagem → deve responder normalmente de novo
```

---

## O Que NÃO Fazer

- ❌ **Não espalhar enforcement pelos adapters:** Use o `ConversationManager`, nunca os adapters.
- ❌ **Não "checar depois incrementar" (TOCTOU):** Abordagens não-atômicas falham em concorrência. Adote Debit-First com Refund.
- ❌ **Não basear lógica de faturamento em `date.today()` do servidor:** Use `workspace.timezone` explicitamente.
- ❌ **Não usar retries per-call no AgenticLoop:** Use budget global de retries para a interação inteira (máx 3).
- ❌ **Não descartar `response.usage` no loop:** Cada chamada LLM retorna tokens usados — agregar sempre.
- ❌ **Não criar um 4º lugar com pricing:** Consolidar em `app/llm/pricing.py` e remover os 3 existentes.
