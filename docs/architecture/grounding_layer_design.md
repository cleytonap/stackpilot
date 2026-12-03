# Design Document: Camada de Grounding para Respostas do Assistente

**Autor:** Claude
**Data:** 2026-04-09 (rev. 2026-04-18)
**Status:** Proposta Rejeitada (rev. 5 — achados A1/A2 documentados; recomendação: incorporar ao orchestrator refactoring)
**Revisores:** StackPilot Contributors

---

## 1. Contexto e Problema

### 1.1 Situação Atual

O StackPilot é um assistente de negócios que responde a perguntas sobre dados reais do usuário — saldos, faturamento, pagamentos, etc. **Dados operacionais mutáveis** são recuperados exclusivamente via tool calls a APIs externas (Mercado Pago, Asaas, ContaAzul, Google Calendar) durante o ciclo do `AgenticLoop`.

O LLM também recebe dados estáticos via `knowledge_context` e data/hora atual — fontes legítimas que não passam por tool calls. **O problema de grounding aplica-se apenas a dados operacionais mutáveis.**

### 1.2 Problema

**O LLM alucina dados de negócio — apresenta fatos como verdadeiros sem que estejam grounded no retorno de uma tool call do turno corrente.**

#### Origens da alucinação

| # | Origem | Descrição |
|---|--------|-----------|
| 1 | Memória de treinamento | LLM usa conhecimento geral para "completar" a resposta quando não tem dado real |
| 2 | Contaminação do histórico | LLM reutiliza valores do **texto de respostas anteriores** como proxy. Tool results não são persistidos entre turnos — o que contamina é o texto salvo no banco que retorna como `<conversation_history>` |
| 3 | Tool não chamada | LLM responde sem invocar a tool, por erro de roteamento ou por julgar que "já sabe" |
| 4 | Tool falhou | Tool retornou erro (4xx, 5xx, timeout). LLM preenche a lacuna com valor de outra fonte |
| 5 | Tool OK, valor ignorado | Tool retornou dados corretos, mas LLM usa valor diferente (de outra tool, do histórico, ou da memória) |

#### Exemplo observado em produção

```
Turno 1:
  tool: mercadopago_get_period_metrics → { líquido: 126190.40, bruto: 138532.67 }
  resposta: "Faturamento bruto de março foi R$ 138.532,67. Líquido: R$ 126.190,40."

Turno 2:
  tool: mercadopago_get_balance → HTTP 403
  resposta: "Seu saldo atual é R$ 126.190,40"  ← líquido do turno 1, não é saldo

Turno 3:
  tool: mercadopago_get_balance → HTTP 403
  resposta: "Seu saldo no Mercado Pago é R$ 126.190,40"  ← mesma alucinação persistida
```

O valor `126190.40` é o **líquido de faturamento de março**, não o saldo. O LLM o reutilizou porque era o valor mais recente no contexto e semanticamente próximo de "dinheiro".

#### Por que instruções no prompt sozinhas não resolvem

- O comportamento é **probabilístico** — o LLM obedece na maioria dos casos, mas não em todos
- A instrução compete com o viés de **ser útil e produzir resposta completa**
- Em situações de ambiguidade (tool falhou + valor relacionado no histórico), o modelo tende a preencher a lacuna

---

## 2. Alternativas Analisadas

### 2.1 Para Contaminação do Histórico (Origem 2)

| Alt. | Descrição | Avaliação |
|------|-----------|-----------|
| H-A | Instruções no prompt ("não reutilize valores do histórico") | Probabilístico, sem garantia. Descartada isoladamente |
| H-B | Substituir valores antes de persistir no banco | Altera dado original, prejudica auditoria. Descartada |
| **H-C** | **Sanitização na leitura do histórico** | **Escolhida.** Determinístico, zero latência, testável, dado original intacto |
| H-D | Remover respostas do assistente do histórico | Impacto na qualidade da conversa. Descartada |

### 2.2 Para Tool Não Chamada / Valor Sem Grounding (Origens 3, 4, 5)

| Alt. | Descrição | Avaliação |
|------|-----------|-----------|
| T-A | Instruções no prompt (apenas) | Probabilístico. Descartada isoladamente |
| T-B | Structured Output + Validator determinístico | Impacto na qualidade do texto, complexidade alta. Descartada |
| T-C | Critic Agent (LLM secundário) | Latência, custo, não-determinístico. Descartada |
| T-D | Comparação numérica contra payload da API | Frágil (IDs e timestamps se misturam com valores). Descartada |
| T-E | Verificação binária: R$ na resposta + nenhuma tool OK → suspeito | Simples, mas não cobre Origem 5 |
| **T-F** | **Citação inline `[tool_name]` + guardrail de citações** | **Recomendada para fase futura.** Cobre origens 3-5 com boa precisão |

---

## 3. Solução — Fase 1: Sanitização do Histórico

> **Escopo atual:** resolver a **Origem 2 (contaminação do histórico)**, que é a causa raiz mais frequente e a mais fácil de eliminar deterministicamente.
> As soluções para Origens 3-5 (guardrail de citações — alternativa T-F) ficam documentadas na seção 5 como roadmap.

### 3.1 Como funciona

Substituir valores monetários por `[DADO REMOVIDO]` **somente no momento de formatar o histórico para o LLM** — em `format_history_transcript()`. O dado original no banco permanece intacto.

```
Histórico salvo (banco):
  "Faturamento bruto de março foi R$ 138.532,67. Líquido: R$ 126.190,40."

Histórico enviado ao LLM:
  "Faturamento bruto de março foi [DADO REMOVIDO]. Líquido: [DADO REMOVIDO]."
```

O LLM sabe *sobre o que* se falou (faturamento, líquido), mas não vê os valores exatos — eliminando a possibilidade de reutilizá-los como proxy.

### 3.2 Implementação

**Onde:** `format_history_transcript()` em `history.py`, aplicado apenas em `role == "assistant"`.

**Regex:**

```python
import re

MONETARY_PATTERN = re.compile(
    r'R\$\s*[\d]+(?:[.\s]\d{3})*(?:,\d{1,2})?'
)
MONETARY_REPLACEMENT = "[DADO REMOVIDO]"

def sanitize_monetary_values(text: str) -> str:
    return MONETARY_PATTERN.sub(MONETARY_REPLACEMENT, text)
```

**Exemplos:**

| Input | Output |
|-------|--------|
| `R$ 126.190,40` | `[DADO REMOVIDO]` |
| `R$ 0,50` | `[DADO REMOVIDO]` |
| `R$ 1.234.567,89` | `[DADO REMOVIDO]` |
| `3,5%` | `3,5%` (preservado) |
| `30 dias` | `30 dias` (preservado) |

**Token de substituição:** `[DADO REMOVIDO]` é neutro e não-ambíguo. LLMs reconhecem padrões `[REDACTED]`/`[REMOVED]` como dados indisponíveis, sem incentivo a preencher o valor.

### 3.3 Instruções no prompt

Adicionar ao `agent_system.yaml`:

```
### Formato de Valores Monetários
Sempre apresente valores monetários no formato brasileiro padrão:
R$ 1.234,56 (separador de milhar, vírgula decimal).
NUNCA use formatos alternativos como "1234.56", "R$1234", "mil reais", etc.
```

```
### Histórico Sanitizado
Valores marcados como "[DADO REMOVIDO]" no histórico foram sanitizados.
NUNCA tente reutilizar, estimar ou inferir esses valores.
Se o dado for necessário, consulte a tool correspondente.
```

A instrução de formato monetário garante que o `MONETARY_PATTERN` capture os valores com alta confiabilidade — sem ela, o LLM pode escrever `R$126190.40` (formato de API) ou "cento e vinte mil reais" (extenso), escapando da sanitização.

### 3.4 Feature flag

| Flag | Default | Descrição |
|------|---------|-----------|
| `HISTORY_MONETARY_SANITIZATION_ENABLED` | `true` | Ativa/desativa sanitização. Default on — determinístico, sem risco |

### 3.5 Requisitos

| ID | Requisito | Prioridade |
|----|-----------|------------|
| RF1 | Eliminar valores monetários literais do histórico antes de injetá-lo no LLM | Must |
| RF2 | Preservar o contexto semântico da conversa (LLM sabe *sobre o que* se falou) | Must |
| RF3 | Não alterar mensagens do usuário no histórico | Must |
| RF4 | Funcionar para ambos os canais (REST API e WhatsApp) | Must |
| RF5 | Zero latência adicional em LLM calls | Must |
| RNF1 | Testável sem LLM (código puro) | Must |
| RNF2 | Log estruturado quando sanitização atua | Should |

---

## 4. Testes e Implementação

### 4.1 Testes

| Tipo | Caso | Verificação |
|------|------|-------------|
| Unitário | Formatos BR válidos | `R$ 0,50`, `R$ 1.234,56`, `R$ 1.234.567,89` → substituídos |
| Unitário | Não-monetários preservados | `3,5%`, `30 dias`, IDs numéricos → intactos |
| Unitário | Somente `role=assistant` | Mensagens do usuário não são sanitizadas |
| Unitário | Feature flag off | Histórico retornado sem alteração |
| Regression | Caso real MP | Histórico do turno 1 sanitizado; LLM no turno 2 não tem o valor para reutilizar |

### 4.2 Arquivos

| Arquivo | Alteração |
|---------|-----------|
| `app/services/history.py` | `sanitize_monetary_values()` + integração em `format_history_transcript()` |
| `app/prompts/templates/agent_system.yaml` | Instrução `[DADO REMOVIDO]` |
| `app/tests/test_history_sanitization.py` | Testes unitários e de regressão |

### 4.3 Limitações conhecidas

| Limitação | Risco |
|-----------|-------|
| Valores negativos (`R$ -100,00`) não capturados | Baixo — raro em UIs financeiras BR |
| Valores por extenso ("cento e vinte mil reais") | Baixo — LLM quase sempre usa formato numérico |
| Não cobre origens 3-5 (tool não chamada / valor sem grounding) | Mitigado por instruções no prompt; solução completa no roadmap |

### 4.4 Achados identificados na revisão de design

#### A1 — Tensão estrutural entre sanitização e fluxo de confirmação (severidade: Médio-Alto)

**Descrição:** `format_history_transcript()` sanitiza mensagens do assistente antes de injetá-las no LLM. No fluxo de confirmação de side-effects (`_check_side_effect_guard`), o LLM precisa do turno anterior para saber quais parâmetros foram confirmados — e esses parâmetros incluem valores monetários que serão sanitizados.

**Cenário crítico:** o valor da ação foi derivado de um tool result (ex: cálculo de impostos), não especificado diretamente pelo usuário. Nesse caso, o valor aparece apenas na mensagem do assistente ("R$ 127,50 com impostos. Confirma?"), que será sanitizada para "[DADO REMOVIDO]" no turno seguinte. O LLM não pode reconstruir o parâmetro nem a partir de mensagens do usuário (RF3 preserva essas mensagens, mas elas nunca contiveram o valor calculado).

**Cenário de risco menor:** o valor foi explicitado pelo usuário ("cria cobrança de R$ 100"). Como mensagens do usuário não são sanitizadas (RF3), o LLM pode reconstruir o valor a partir delas.

**Por que fixes pontuais são insuficientes:**
- Isentar o último turno do assistente da sanitização: frágil se a confirmação envolver múltiplos turnos de negociação
- Adicionar `pending_confirmation` na sessão stateless atual: requer schema, TTL, limpeza, vinculação com `tool_name + args` — essencialmente reimplementar o `ConfirmGate` proposto no orchestrator refactoring sem a arquitetura de suporte
- Qualquer variante cria código casuístico e acoplamento entre `history.py` e a lógica de confirmação do `ToolExecutor`

**Causa raiz:** a confirmação de side-effect depende do histórico textual (`_check_side_effect_guard` é stateless entre requests HTTP). Essa é uma limitação arquitetural do loop atual, não do mecanismo de sanitização em si.

#### A2 — Bump para v6 deixou cobertura de testes desatualizada (severidade: Médio)

**Descrição:** `agent_system.yaml` aponta para `current_version: "v6"` desde 2026-04-18, mas `test_system_prompt_v2.py:100` ainda asserta `prompt_def.current_version == "v5"`. O teste falha assim que o ambiente de testes estiver completo.

**Impacto adicional:** as regras específicas de v6 (instrução de formato monetário obrigatório e comportamento ante `[DADO REMOVIDO]`) não têm cobertura de teste. A instrução de formato monetário é pré-requisito para que o `MONETARY_PATTERN` capture valores com alta confiabilidade (§3.3) — sem teste, uma regressão nessa instrução passa despercebida.

**Correção imediata (isolada desta decisão arquitetural):**
```python
def test_v6_is_current_version(registry):
    prompt_def = registry.get("agent_system")
    assert prompt_def.current_version == "v6"

def test_v6_has_grounding_instructions(registry):
    result = registry.render("agent_system", **_V6_VARS)
    assert "[DADO REMOVIDO]" in result
    assert "Não reutilize nem estime" in result
    assert "R$ 1.234,56" in result
```

---

## 5. Roadmap — Fases Futuras

As soluções abaixo endereçam as origens 3-5 e podem ser implementadas incrementalmente com base em evidências de produção.

### Fase 2: Instruções de citação e formato no prompt

Instruir o LLM a citar a tool de origem (`[tool_name]`) após cada valor e padronizar formato monetário (`R$ 1.234,56`). Cria estrutura parseable para o guardrail da Fase 3.

### Fase 3: Guardrail heurístico de grounding (T-F)

Verificação determinística pós-resposta em dois níveis:
- **Nível A:** citações `[tool_name]` válidas contra tools com sucesso no turno
- **Nível B:** fallback — valor monetário sem citação + nenhuma tool OK → suspeito

Re-prompt (1x) em caso de falha; fallback determinístico se persistir.

### Fase 4: Extensão do DataProvenance

`SourceType.API_ERROR` + `add_failed_call()` para que o guardrail distinga "tool não chamada" de "tool com erro".

### Fase 5: Expansão de cobertura

Expandir regex para datas, IDs, percentuais. Avaliar `ResponseVerifier.verify()` (LLM secundário) para cobertura semântica de campo.

---

## 6. Conclusão sobre Escopo e Relação com o Orchestrator Refactoring

### 6.1 O padrão recorrente

A revisão dos achados A1 e A2, combinada com as iterações anteriores neste documento, revela um padrão: cada solução proposta para grounding resolve o problema central (Origem 2) mas introduz um caso especial que requer tratamento ad hoc — tornando o código casuístico, difícil de testar e de raciocinar. O achado A1 é o exemplo mais claro: a sanitização é correta para o problema que resolve, mas conflita estruturalmente com o fluxo de confirmação porque ambos dependem do histórico textual como memória cross-turn.

### 6.2 A causa raiz comum

O problema de grounding (Origens 2-5) e o problema de confirmação fragil (P1 em [orchestrator_refactoring_design.md](orchestrator_refactoring_design.md)) têm a mesma causa raiz: **o estado de execução é implícito e distribuído** — espalhado pelo histórico textual, pelo `_current_user_query` setado uma vez, e por flags em memória dentro do loop. Qualquer solução que trate sintomas dentro dessa arquitetura enfrentará esse mesmo atrito.

### 6.3 Onde a solução robusta reside

O [orchestrator_refactoring_design.md](orchestrator_refactoring_design.md) endereça a causa raiz com:

| Problema | Solução no refactoring |
|----------|----------------------|
| Confirmação stateless / frágil (A1, P1) | `ConfirmGate` persiste `PendingConfirmation(tool_name, tool_args)` no DB; `CheckPendingConfirmation` restaura no turno seguinte — a confirmação não depende mais do histórico textual |
| Grounding sem evidência (Origens 3-5) | `GroundingCheck` node é um gate explícito no pipeline, não uma heurística aplicada obliquamente na formatação do histórico |
| Sanitização do histórico (Origem 2) | Pode ser mantida como defesa em profundidade sem conflito — se `PendingConfirmation` persiste os args, o LLM não precisa mais reconstruir valores do histórico para executar a ação confirmada |

### 6.4 Status desta proposta

**Fase 1 (sanitização do histórico) está correta no que propõe** — elimina deterministicamente a Origem 2. Mas implementá-la isoladamente:

1. Não resolve Origens 3-5
2. Cria a tensão A1 que só é resolvível de forma limpa pelo orchestrator refactoring
3. Gera dívida técnica: será necessário revisitar a lógica de sanitização após o refactoring para avaliar se pode ser simplificada ou relaxada

**Recomendação:** não implementar Fase 1 como solução standalone. Incorporar a sanitização do histórico como um componente dentro do orchestrator refactoring, onde o `ConfirmGate` elimina a tensão A1 por design. O achado A2 (test gap para v6) pode ser corrigido independentemente — é baixo custo e não tem dependência arquitetural.

---

## 7. Decisão

- [ ] Aprovado — Implementar Fase 1 (sanitização do histórico)
- [ ] Aprovado com modificações: _______________
- [X] Rejeitado — Motivo: A solução robusta está no orchestrator refactoring

**Assinaturas:**

- Autor: Claude (2026-04-09, rev. 2026-04-18)
- Revisor: StackPilot Contributors (_________)
