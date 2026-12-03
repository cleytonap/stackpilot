# Design: Confirmation V2 — LLM-Driven with Server-Side Guardrail

## Problem Statement

O sistema de confirmação atual (`DESIGN_STATEFUL_CONFIRMATION.md`) resolveu o problema de segurança do `_confirmed` auto-declarado, mas introduziu uma **máquina de estados distribuída** com 7 componentes acoplados que está ficando complexa e difícil de manter.

### Sintomas

| Sintoma | Causa |
|---------|-------|
| Classificação frágil por heurística de nome (`send_message` → CREATE, `cancel_order` → MODIFY) | `get_action_category()` usa verb matching em ~50 linhas com múltiplos verb sets |
| `"sim"` não-relacionado confirma ação pendente | `check_confirmation_response_static()` faz string match sem contexto |
| Múltiplas ações confirmam/cancelam em lote | `PendingConfirmationStore` suporta fila, mas sem granularidade |
| Confirmação prompt genérica ("Posso prosseguir?") para tools sem prompt customizado | `ActionGuard._build_confirmation_prompt()` tem hardcoded para 3 ações, fallback genérico |
| SOUL.md diz "pare e confirme", mas o server JÁ impõe confirmação | Dupla camada confunde a LLM: às vezes tenta confirmar (SOUL) E a tool é bloqueada (guard) |
| Fluxo fora do loop normal | `_handle_pending_confirmation()` intercepta ANTES do LLM, com lifecycle próprio de 160 linhas |
| `Conversation.pending_action` (coluna JSON) é dead code | Resquício do design anterior ao Redis, nunca lido |

### Componentes atuais (7)

```
ActionCategory enum
    ↓
get_action_category() ← heurística por verbo
    ↓
BaseAgent.get_action_category() ← prioriza declaração, fallback heurística
    ↓
ActionGuard ← policy matrix + limites + prompts hardcoded
    ↓
PendingConfirmationStore ← Redis + TTL + hash + dedup + serialização
    ↓
ToolExecutor._check_action_guard() ← guard → Redis → confirmation_required
    ↓
QueryOrchestrator._handle_pending_confirmation() ← intercepta sim/não/ajustar/outro
```

### O que funciona bem e NÃO deve mudar

- `ActionCategory` como enum de 4 valores — é domínio real
- Declaração de `"category"` por action em `get_capabilities()` — já presente em todos os agentes
- `ActionPolicy` (AUTO/CONFIRM/NOTIFY/BLOCKED) — policy válida
- Guardrails duros do `ActionGuard`: BLOCK, limites de valor, `require_customer_match`
- Audit trail via `UsageLogger` no `ToolExecutor`
- Token refresh e credential invalidation

---

## Solution: LLM-Driven Confirmation with Server-Side Guardrail

Mover a **condução da confirmação** para a LLM (diálogo natural) e manter um **guardrail server-side minimalista** que impede execução de ações com side-effect sem confirmação recente.

### Princípio central

> **A LLM conduz o diálogo de confirmação. O server garante que write-tools não executam sem confirmação. Nenhum dos dois é suficiente sozinho.**

- LLM sem guardrail → pode executar sem pedir (falha probabilística)
- Guardrail sem LLM → confirmações genéricas, UX ruim, máquina de estados
- **Ambos juntos → defense in depth**

### Fluxo proposto (happy path — ação única)

```
User: "Cria uma cobrança de R$500 pro João"
  │
  ▼
LLM vê tool description: "[⚠️ SIDE-EFFECT: CREATE] Cria cobrança..."
  → Segue instrução do SOUL.md: pede confirmação
  → Responde (sem chamar tool): "Posso criar cobrança de R$500 para João? SIM / CANCELAR"
  │
  ▼
User: "sim"
  │
  ▼
LLM chama asaas_create_payment(customer="João", value=500)
  │
  ▼
ToolExecutor._check_side_effect_guard():
  1. Lê category=CREATE do agente
  2. Verifica: last_user_message é confirmação? "sim" → ✅
  3. Permite execução
  │
  ▼
API → resultado → LLM → "✅ Cobrança criada!"
```

### Fluxo proposto (happy path — multi-step)

```
User: "Cria o cliente João e faz uma cobrança de R$500"
  │
  ▼
LLM: "Entendi! Vou precisar:
  1. Criar o cliente João
  2. Criar cobrança de R$500
  Posso prosseguir? SIM / CANCELAR"
  │
  ▼
User: "sim"
  │
  ▼
LLM chama asaas_create_customer(name="João")
  → ToolExecutor: category=CREATE, last_user_msg="sim" → ✅ executa
  → Resultado: {id: "cus_abc"}
  │
  ▼
LLM chama asaas_create_payment(customer="cus_abc", value=500)
  → ToolExecutor: category=CREATE
  → Dentro do MESMO AgenticLoop.run(): last_user_msg ainda é "sim" → ✅ executa
  │
  ▼
LLM: "✅ Cliente criado e cobrança de R$500 gerada!"
```

**Dentro de um mesmo `AgenticLoop.run()`**, o user message não muda — todas as tool calls compartilham o mesmo contexto de confirmação. O user confirmou o plano inteiro antes do loop iniciar.

### Fluxo de desvio: LLM esquece de pedir confirmação (self-healing)

```
User: "Cria cobrança de R$500 pro João"
  │
  ▼
LLM erra e chama asaas_create_payment diretamente (sem pedir confirmação)
  │
  ▼
ToolExecutor._check_side_effect_guard():
  category=CREATE, last_user_msg="Cria cobrança de R$500 pro João"
  → NÃO é confirmation token → BLOQUEIA
  → Retorna: {"status": "confirmation_required", "message": "..."}
  │
  ▼
LLM recebe bloqueio como tool_result → entende que precisa pedir
  → "Posso criar a cobrança de R$500 pro João? SIM / CANCELAR"
  │
  ▼
User: "sim"
  │
  ▼
[Novo turno → processo_query_verified novamente]
LLM chama asaas_create_payment
  → ToolExecutor: last_user_msg="sim" → ✅ executa
```

Custo: 1 round extra + 1 turno extra. Raro na prática (prompt reforça a regra), mas segurança é garantida.

### Fluxo de desvio: auth failure durante execução

```
User: "sim" (confirma agendamento no Google Calendar)
  │
  ▼
LLM chama google_calendar_create_event(...)
  → ToolExecutor: executa → 401 + refresh falha
  → credential.is_active = False
  → Retorna erro ao LLM
  │
  ▼
LLM (no mesmo loop, com tools habilitadas):
  → Tools do Google Calendar não estão mais disponíveis
  → Chama start_integration_setup("google_calendar") → gera link OAuth
  → "❌ Reunião não agendada. Para reconectar: [link OAuth]"
```

Este fluxo é **idêntico ao V1** — token refresh e credential invalidation não mudam.

### Diagrama de sequência

```
User            LLM              ToolExecutor         Agent
  │               │                    │                │
  │ "Cria cobrança│                    │                │
  │  R$500 João"  │                    │                │
  │──────────────>│                    │                │
  │               │ (vê [SIDE-EFFECT:  │                │
  │               │  CREATE] na tool)  │                │
  │               │                    │                │
  │ "Posso criar  │                    │                │
  │  cobrança...? │                    │                │
  │  SIM/CANCELAR"│                    │                │
  │<──────────────│                    │                │
  │               │                    │                │
  │ "sim"         │                    │                │
  │──────────────>│                    │                │
  │               │ create_payment(..) │                │
  │               │───────────────────>│                │
  │               │                    │ category=CREATE│
  │               │                    │ last_msg="sim" │
  │               │                    │ → ✅ allow      │
  │               │                    │ POST /payments │
  │               │                    │───────────────>│
  │               │                    │ {id: "pay_xx"} │
  │               │                    │<───────────────│
  │               │ result: success    │                │
  │               │<───────────────────│                │
  │ "✅ Cobrança   │                    │                │
  │  criada!"     │                    │                │
  │<──────────────│                    │                │
```

---

## Design Decisions

### D1: Category exposta na tool description para a LLM

**Decisão:** Modificar `BaseAgent.to_tools()` para injetar `[⚠️ SIDE-EFFECT: {CATEGORY}]` na description de tools com `category ≠ read`.

**Justificativa:** A `category` já existe como metadata em `get_capabilities()`, mas `to_tools()` nunca a expõe. A LLM está cega — depende do SOUL.md genérico e do nome da tool para inferir side-effects. Nenhum LLM provider suporta campos custom no tool schema; o prefixo na description é o padrão da indústria (Anthropic Computer Use, OpenAI Assistants).

**Exemplo:**
```python
# Antes
{"name": "asaas_create_payment", "description": "Cria uma cobrança no Asaas", ...}

# Depois
{"name": "asaas_create_payment", "description": "[⚠️ SIDE-EFFECT: CREATE] Cria uma cobrança no Asaas", ...}
```

### D2: Category obrigatória em toda tool — eliminar heurística

**Decisão:** Exigir `"category"` em todo action de `get_capabilities()`. Remover `get_action_category()` (heurística por verbo) de `ai_config.py`.

**Justificativa:** A heurística é frágil (`send_message` → CREATE, `cancel_order` → MODIFY, `unknown_action` → CREATE por fallback). Com category declarada pelo desenvolvedor do agente, a classificação é determinística. `BaseAgent.get_action_category()` continua existindo, mas sem fallback — levanta erro se category está ausente.

### D3: ActionGuard repurposado como guardrails duros

**Decisão:** Manter `ActionGuard`, mas **remover** toda a lógica de confirmação (prompts, `ActionDecision.CONFIRM`, o retorno `confirmation_required`). Manter BLOCK, limites, `require_customer_match`.

**Justificativa:** O ActionGuard faz bem várias coisas: bloquear ações proibidas, verificar limites de valor, exigir identificação de cliente. O problema nunca foi o guard ser um guard — era o guard ser um motor de confirmação + pending store. Repurposando-o, mantemos lógica de negócio valiosa (~100 linhas) e removemos complexidade (~200 linhas).

**O que fica:**
- `ActionDecision.BLOCK` → ação explicitamente bloqueada por policy (ex: `default_delete: blocked` em workspaces que queiram impedir exclusões)
- `ActionDecision.LIMIT_EXCEEDED` → limite de valor/diário excedido
- `_check_payment_limits()` → valida teto de valor
- `_requires_customer_match()` → exige identificação

**O que sai:**
- `ActionDecision.CONFIRM` → não mais gerado pelo guard
- `requires_confirmation`, `confirmation_prompt` → campos removidos do `ActionGuardResult`
- `_build_confirmation_prompt()` → removido (LLM gera prompts melhores)
- `_payment_confirmation_prompt()`, `_event_confirmation_prompt()` → removidos
- `check_confirmation_response()`, `check_confirmation_response_static()` → removidos

**Nota sobre DELETE:** DELETE não é mais bloqueado por padrão na category — o padrão muda de `BLOCKED` para `CONFIRM`. DELETE segue o mesmo fluxo de confirmação que CREATE/MODIFY. Um workspace pode ainda configurar explicitamente `"default_delete": "blocked"` na `action_policies` do `AIConfig` para proibir exclusões.

**Justificativa:** Cancelar cobrança, deletar evento, encerrar assinatura são ações legítimas que o usuário precisa realizar. O bloco permanente por category impede casos de uso reais. A proteção vem da confirmação obrigatória (mesma que CREATE/MODIFY), não do bloqueio incondicionado. Para ações genuinamente irreversíveis que o workspace quer proibir, a policy explícita `BLOCKED` continua disponível.

### D4: Guardrail de side-effect no ToolExecutor

**Decisão:** Nova função `_check_side_effect_guard()` no `ToolExecutor` que bloqueia write-tools se o último user message não é confirmação. Substitui `_check_action_guard()` para a parte de confirmação; hard guardrails do ActionGuard são chamados separadamente.

**Justificativa:** A verificação é simples e sem estado: `category ∈ {CREATE, MODIFY} AND last_user_msg ∉ confirmation_tokens → bloqueia`. DELETE permanece bloqueado por policy (via ActionGuard). Sem Redis, sem TTL, sem hash, sem fila.

**Pseudocódigo:**
```python
def _check_side_effect_guard(
    self,
    category: ActionCategory,
    last_user_message: str,
    tool_name: str,
) -> Optional[ToolExecutionResult]:
    """Block write actions unless last user message is a confirmation."""
    if category == ActionCategory.READ:
        return None  # Always allow reads

    # Hard guardrails (BLOCK, limits) — delegate to ActionGuard
    # (called separately, before this function — may return BLOCK or LIMIT_EXCEEDED)

    # CREATE / MODIFY / DELETE → all require confirmation
    if not _is_confirmation(last_user_message):
        logger.warning(
            f"[ToolExecutor] Side-effect tool {tool_name} ({category}) blocked: "
            f"last_user_msg is not confirmation"
        )
        return ToolExecutionResult(
            tool_name=tool_name,
            success=True,
            data={
                "status": "confirmation_required",
                "message": "O usuário precisa confirmar antes de executar esta ação.",
            },
        )
    return None  # User confirmed → allow
```

### D5: `last_user_message` propagado ao ToolExecutor

**Decisão:** O `QueryOrchestrator` já passa o `query` original via `tool_executor.set_user_query()`. Reutilizar esse valor como `last_user_message` no guard.

**Justificativa:** Dentro de um `AgenticLoop.run()`, o user message é fixo (o que o user enviou). Todas as tool calls no mesmo run compartilham o mesmo contexto de confirmação. Isso é correto: se o user confirmou ("sim"), todas as ações daquele plano estão autorizadas. Se o user pediu algo novo ("Cria cobrança de R$500"), nenhuma write-tool executa sem confirmação prévia.

### D6: Regra de confirmação no SOUL.md

**Decisão:** Atualizar a instrução de confirmação no `SOUL.md`, tornando-a vinculada ao sinal `[SIDE-EFFECT]` em vez de depender de inferência semântica de verbos.

**Arquitetura relevante:** `SOUL.md` não é um documento separado do system prompt — é um dos fragmentos que `build_system_prompt()` monta. A hierarquia é:

```
System Prompt (final)
├── SOUL.md          ← identidade, regras de ouro, personalidade
├── agent_catalog    ← tools ativas e disponíveis
├── current_datetime ← contexto temporal
└── tenant overrides ← nome, tom, business_info (AIConfig)
```

**Instrução atual (SOUL.md):**
> *"Leitura é livre; ação é controlada. Se é criar/alterar/enviar/cancelar/estornar/deletar/compartilhar (difícil de desfazer): pare e confirme com resumo + **SIM / AJUSTAR / CANCELAR**."*

**Instrução proposta:**
```markdown
**Leitura é livre; side-effects exigem confirmação.**
Ferramentas marcadas com [⚠️ SIDE-EFFECT] possuem efeitos colaterais.
NUNCA chame essas ferramentas sem antes pedir confirmação explícita ao usuário no turno imediatamente anterior.
Apresente um resumo claro da ação e ofereça: **SIM / AJUSTAR / CANCELAR**.
Ferramentas sem a marcação (leituras/consultas) podem ser chamadas livremente.
```

**O que muda:** Não é o *lugar* (SOUL.md é o lugar correto para regras de comportamento), mas o *gatilho*. A versão atual depende de inferência semântica ("criar/alterar/enviar" → escrita). A nova versão é vinculada a um sinal explícito na tool — o LLM não precisa inferir nada, basta ver `[⚠️ SIDE-EFFECT]`. A instrução atual é **substituída**, não duplicada.

### D7: Remover PendingConfirmationStore e interceptação do Orchestrator

**Decisão:** Remover completamente:
- `app/orchestrator/pending_confirmation.py`
- `QueryOrchestrator._handle_pending_confirmation()`
- Cancel tokens, adjust tokens, string match de confirmação
- `Conversation.pending_action` (coluna + métodos)

**Justificativa:** O fluxo V2 não tem estado entre turnos para confirmação. A LLM conduz a conversa, o server valida no momento da execução. Sem pending store, sem lifecycle especial, sem interceptação pré-LLM.

### D8: Tokens de confirmação simplificados

**Decisão:** A função `_is_confirmation()` é uma lista simples de tokens positivos, usada apenas pelo `ToolExecutor`:

```python
_CONFIRMATION_TOKENS = {
    "sim", "yes", "s", "y", "ok", "confirmo", "confirmar",
    "pode", "pode sim", "vai", "bora", "manda", "faz",
    "👍", "✅", "1",
}

def _is_confirmation(message: str) -> bool:
    return message.strip().lower() in _CONFIRMATION_TOKENS
```

**Justificativa:** Migrado de `ActionGuard.check_confirmation_response_static()`, sem mudança funcional. Tokens de cancelamento não são mais necessários (sem pending para cancelar — qualquer mensagem não-confirmatória simplesmente não autoriza write-tools naquele turno).

---

## Impacto nos Componentes

### Arquivos a modificar

**Default de `ActionPolicy` por category (novo):**

| Category | Policy padrão (antes) | Policy padrão (depois) |
|----------|:--------------------:|:---------------------:|
| READ | AUTO | AUTO (sem mudança) |
| CREATE | CONFIRM | CONFIRM (sem mudança) |
| MODIFY | CONFIRM | CONFIRM (sem mudança) |
| DELETE | CONFIRM | CONFIRM (sem mudança) |

O valor `BLOCKED` permanece disponível em `ActionPolicy` e pode ser configurado por workspace via `action_policies`.

### Arquivos a modificar

| Arquivo | Mudança |
|---------|---------|
| `app/agents/base.py` | `to_tools()`: injetar `[⚠️ SIDE-EFFECT: {CATEGORY}]` na description. `get_action_category()`: remover fallback à heurística, levantar erro se category ausente. |
| `app/orchestrator/tool_executor.py` | Criar `_check_side_effect_guard()`. Refatorar `_check_action_guard()` para chamar apenas hard guardrails (BLOCK, limits) + side-effect guard. |
| `app/orchestrator/query_orchestrator.py` | Remover `_handle_pending_confirmation()` (~160 linhas). Remover import de `pending_confirmation`. |
| `app/channels/action_guard.py` | Remover `ActionDecision.CONFIRM`, `requires_confirmation`, `confirmation_prompt`, `_build_confirmation_prompt()`, `check_confirmation_response()`, `check_confirmation_response_static()`. Manter BLOCK, LIMIT_EXCEEDED, `_check_payment_limits()`, `_requires_customer_match()`. |
| `app/models/ai_config.py` | Remover `get_action_category()` (~50 linhas). Alterar default de DELETE de `BLOCKED` para `CONFIRM` em `category_defaults`. |
| `app/models/conversation.py` | Remover `pending_action`, `set_pending_action()`, `clear_pending_action()`, `has_pending_action()`. |
| `app/prompts/SOUL.md` | Substituir instrução genérica por regra vinculada a `[SIDE-EFFECT]`. |

### Arquivos a remover

| Arquivo | Motivo |
|---------|--------|
| `app/orchestrator/pending_confirmation.py` | PendingConfirmationStore inteiro — não mais necessário |

### Agentes a auditar (category obrigatória)

| Agente | Status |
|--------|--------|
| `asaas.py` | ✅ Já declara category em todas as actions |
| `google_calendar.py` | ✅ Já declara category em todas as actions |
| `mercadopago.py` | 🔍 Auditar e completar |
| `pagseguro.py` | 🔍 Auditar e completar |
| `rdstation_crm.py` | 🔍 Auditar e completar |
| `rdstation_marketing.py` | 🔍 Auditar e completar |
| `slack.py` | 🔍 Auditar e completar |
| `email.py` | 🔍 Auditar e completar |

---

## Riscos e Mitigações

| Risco | Prob. | Impacto | Mitigação |
|-------|:-----:|:-------:|-----------|
| LLM executa write-tool sem pedir confirmação | Média | Alto | Guardrail server-side bloqueia; LLM recebe `confirmation_required` e corrige (self-healing). Log de warning para monitoramento. |
| "sim" em contexto não-relacionado autoriza write-tool | Baixa | Médio | Janela é muito menor: "sim" só autoriza se ocorre NO MESMO turno que a tool call. No V1, Redis TTL de 5min permitia "sim" descontextualizado minutos depois. |
| LLM pede confirmação desnecessária para READ | Baixa | Baixo | Category explícita na tool description. `[SIDE-EFFECT]` ausente = pode chamar livremente. |
| Adversarial prompt injection força LLM a chamar write-tool | Baixa | Alto | Guardrail é agnóstico ao prompt — always verifica `last_user_msg`. |
| DELETE permitido vira vetor de exclusão acidental | Baixa | Alto | Requere confirmação como CREATE/MODIFY. Workspaces de alto risco podem configurar `"default_delete": "blocked"` por policy. |
| Multi-step: LLM "esquece" confirmação no step 2 | Média | Médio | Dentro do mesmo `run()`, `last_user_msg` é constante. Se já era confirmação, todas as write-tools no run estão autorizadas. |
| LLM apresenta R$500 mas chama tool com value=1000 (param drift) | Baixa | Alto | **Risco aceito no V2.** Mitigação: `_check_payment_limits()` pega valores excessivos. Para binding de params, ver seção Decisões Descartadas. |
| Agent novo sem `category` declarada | Baixa | Médio | `BaseAgent.get_action_category()` levanta erro se ausente — falha no dev time, não em produção. |
| Redis (para confirmação) era recovery point — sem ele, o que acontece? | N/A | N/A | Confirmação passa a ser stateless (dentro do turno). Sem estado = sem corrupção de estado. Mais resiliente. |

---

## Estratégia de Testes

### Unit Tests (`test_side_effect_guard.py`)

| Test | Descrição |
|------|-----------|
| `test_read_always_allowed` | category=READ → executa sem checar `last_user_msg` |
| `test_create_blocked_without_confirmation` | category=CREATE + msg="Cria cobrança" → bloqueado |
| `test_create_allowed_with_confirmation` | category=CREATE + msg="sim" → permitido |
| `test_modify_blocked_without_confirmation` | category=MODIFY + msg="Cancela o pagamento" → bloqueado |
| `test_modify_allowed_with_confirmation` | category=MODIFY + msg="ok" → permitido |
| `test_delete_blocked_without_confirmation` | category=DELETE + msg="Deleta o cliente" → bloqueado |
| `test_delete_allowed_with_confirmation` | category=DELETE + msg="sim" → permitido |
| `test_delete_blocked_by_policy` | category=DELETE + AIConfig `default_delete=blocked` → bloqueado independente de confirmação |
| `test_emoji_confirmation` | msg="👍" → confirmação válida |
| `test_confirmation_case_insensitive` | msg="SIM", "Sim", "sim" → todos válidos |
| `test_non_confirmation_message` | msg="sim, gostei do relatório" → NÃO é confirmação (não exact match) |

### Unit Tests (`test_tool_description_category.py`)

| Test | Descrição |
|------|-----------|
| `test_side_effect_prefix_in_create_tools` | Tools com category=create têm `[⚠️ SIDE-EFFECT: CREATE]` na description |
| `test_side_effect_prefix_in_modify_tools` | Idem para modify |
| `test_no_prefix_in_read_tools` | Tools com category=read NÃO têm prefixo |
| `test_all_agents_have_category_declared` | Todo action em todo agente tem `"category"` em get_capabilities() |
| `test_missing_category_raises_error` | `get_action_category()` sem declaração levanta erro |

### Integration Tests (Orchestrator)

| Test | Descrição |
|------|-----------|
| `test_llm_asks_confirmation_for_create` | Query de escrita → LLM responde pedindo confirmação (sem tool call) |
| `test_confirmed_query_executes` | msg="sim" → LLM chama tool → executa com sucesso |
| `test_self_healing_on_llm_skip` | LLM chama write-tool direto → guardrail bloqueia → LLM pede confirmação → segundo round executa |
| `test_multi_step_single_confirmation` | "Cria cliente + cobrança" → confirmação → ambas executam no mesmo loop |
| `test_no_pending_interception` | Sem `_handle_pending_confirmation` — fluxo vai direto ao LLM em todo turno |
| `test_auth_failure_triggers_reconnection` | 401 → credential invalidated → LLM chama `start_integration_setup` |

### Eval Tests (a atualizar)

Rubricas existentes nas suites já esperam confirmação. Precisam ser revisadas para refletir que:
- A confirmação é gerada pela LLM (texto variável, não template fixo)
- A confirmação acontece no turno anterior, não como `confirmation_required` do tool result
- Multi-step: uma confirmação habilita múltiplas ações

---

## Plano de Implementação

### Fase 1: Preparação — zero breaking changes

1. Auditar e completar `"category"` em todos os agentes
2. Modificar `to_tools()` para injetar `[⚠️ SIDE-EFFECT]` na description
3. Reforçar SOUL.md com regra vinculada ao sinal visual
4. Criar testes de `test_tool_description_category.py`
5. Criar eval cases específicos para confirmação LLM-driven

**Rollback:** Nenhum — é apenas metadata e prompt. V1 continua funcionando intacto.

### Fase 2: Guardrail simplificado — feature-flagged

6. Criar `_check_side_effect_guard()` no `ToolExecutor`
7. Feature flag `CONFIRMATION_V2_ENABLED` (default: `false`)
8. Quando ativada, `_check_action_guard()` chama apenas hard guardrails do ActionGuard + `_check_side_effect_guard()`
9. Shadow mode: executar AMBOS V1 e V2 nos logs e comparar decisões
10. Criar `test_side_effect_guard.py`

**Rollback:** Desligar feature flag restaura V1.

### Fase 3: Cutover — remoção do legado

11. Ativar flag para todos os workspaces
12. Remover `PendingConfirmationStore` + `pending_confirmation.py`
13. Remover `_handle_pending_confirmation()` do orchestrator
14. Remover lógica de confirmação do `ActionGuard` (manter hard guardrails)
15. Remover `get_action_category()` heurística de `ai_config.py`
16. Remover `Conversation.pending_action` (coluna + métodos)
17. Rodar eval suites, validar consistência

**Rollback:** Reverter PR — feature flag já estará removida, mas o código V1 está no git.

---

## Decisões Descartadas

### "Manter PendingConfirmationStore para binding de params (hash)"

Proposta: continuar usando Redis para guardar `hash(tool_name, params)` e validar que a ação executada é exatamente a que foi apresentada (impede drift entre preview e execução).

**Descartada porque:**
1. Reintroduz estado entre turnos — exatamente o que queremos eliminar
2. O LLM raramente apresenta um valor e chama com outro (o params vem da mesma instrução do user)
3. `_check_payment_limits()` pega os casos mais perigosos (valores acima do teto)
4. O risco residual (LLM altera params) é aceitável dado o ganho de simplicidade

**Pode ser reintroduzido** como opt-in para workspaces de alto risco financeiro, sem impactar o fluxo padrão.

### "Event-sourced com preview/dry-run por tool"

Proposta: cada agente implementa `_preview()` que retorna um preview canônico antes de executar. O user confirma o preview, e o sistema executa via `commit_intent()`.

**Descartada porque:**
1. Exige implementação per-agent (não escala para 8+ agentes)
2. Duplica API calls (preview + execute)
3. O preview natural da LLM é superior em UX ("Posso criar cobrança de R$500 para João da Padaria Sol?" vs JSON formatado)
4. Overengineered para o estágio atual do produto

### "Remover ActionGuard completamente"

Proposta: como a confirmação vai para a LLM, remover o ActionGuard inteiro.

**Descartada porque:** ActionGuard faz mais que confirmação. Limites de valor, BLOCK por policy, e `require_customer_match` são lógica de negócio legítima que não deve viver no prompt. O guard é repurposado, não removido.

### "Verificar conversation history no guard (NLU do 'sim')"

Proposta: em vez de string match no `last_user_msg`, analisar o histórico da conversa para determinar se houve confirmação com contexto.

**Descartada porque:**
1. Requer passar messages ao ToolExecutor — acoplamento alto
2. Depende de heurística complexa ou de um segundo LLM call
3. O string match exato (token ∈ set) é determinístico e suficiente
4. A janela é pequena (mesmo turno) — risco de "sim" descontextualizado é mínimo

### "Cancel tokens para cancelamento explícito pelo guard"

Proposta: manter `_CANCEL_TOKENS` para que o guard interprete "não" como cancelamento.

**Descartada porque:** Sem pending store, não há nada para cancelar. Se o user diz "não", a LLM processa normalmente. O cancelamento é conversacional, não mecânico.

### "Fila de ações pendentes para multi-step confirmado"

Proposta: quando o user confirma múltiplas ações, enfileirar todas e executar sequencialmente.

**Descartada porque:**
1. Confirma/cancela em lote — sem granularidade
2. O `AgenticLoop` já resolve multi-step naturalmente dentro de um único `run()`
3. Uma confirmação para o "plano" inteiro é mais natural que confirmar cada ação individualmente
