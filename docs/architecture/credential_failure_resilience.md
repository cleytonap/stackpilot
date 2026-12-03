# Design Document: Resiliencia a Falhas de Credencial no Agentic Loop

**Autor:** Claude
**Data:** 2026-03-16
**Status:** Implementado
**Revisores:** StackPilot Contributors

---

## 1. Contexto e Problema

### 1.1 Situacao Atual

Ao usar Gemini Flash como LLM, o assistente alucina que chamou tools quando nao o fez. A causa raiz sao 5 bugs que interagem entre si no pipeline de execucao de tools.

### 1.2 Bugs Identificados

#### Bug A -- Excecoes da API Gemini tornam-se terminacoes silenciosas

- **Local:** `gemini_provider.py`, `agentic_loop.py`
- `except Exception` no `generate()` retorna `LLMResponse(finish_reason="error")` para qualquer excecao — inclusive erros transitorios (timeout, 429, 5xx). Como o loop nao faz retry de `finish_reason="error"`, esses erros nao sao retentados.
- Separado em dois sub-problemas:
  - **A1:** Erros estruturais (INVALID_ARGUMENT) devem virar `finish_reason="error"` e serem tratados como falha permanente.
  - **A2:** Erros transitorios (timeout, rate-limit, 5xx) devem ser re-raised para o mecanismo de retry existente.
- **Resultado:** String de erro da API vira resposta ao usuario, ou o modelo no proximo turno ve historico "fantasma".

#### Bug B -- `role="tool"` nao e valido na API Gemini

- **Local:** `gemini_provider.py`, `agentic_loop.py`
- Gemini API aceita apenas `"user"` e `"model"` como roles. O SDK nao valida client-side, mas o servidor pode rejeitar silenciosamente.
- OpenAI usa `role="tool"` (correto); Claude usa `role="user"` com tool_result blocks; Gemini deve usar `role="user"` com `Part.from_function_response`.
- Adicional: quando `tool_call_id` nao esta no mapa de IDs, o fallback do nome da tool deve ser `"unknown_tool"` — Gemini rejeita nomes com hifens (UUID) com regex `^[a-zA-Z0-9_]+$`.

#### Bug C -- ThinkingConfig silenciado

- **Local:** `gemini_provider.py`
- `except Exception: pass` engole falhas do ThinkingConfig sem log.
- Sem ThinkingConfig, `thought_signature` pode nao ser populado, quebrando round-trip multi-turn e gerando erros que caem no Bug A.

#### Bug D -- Invalidacao de credencial cria historico orfao mid-loop

- **Local:** `tool_executor.py`, `agentic_loop.py`
- `_invalidate_credential()` marca `is_active=False` mas nao sinaliza o loop.
- O loop continua com tools fixas (calculadas antes do loop).
- `{"success": false, "error": "Unauthorized"}` e injetado no historico.
- Na proxima round, LLM sintetiza a partir desse historico corrompido, afirmando que chamou tools quando na verdade recebeu erro.
- Adicional: o abort do loop deve informar ao usuario sobre mutacoes bem-sucedidas que ocorreram no mesmo batch antes da falha.
- Adicional: `_invalidate_credential()` deve retornar `bool` — se o `db.commit()` falhar por infra, o loop nao deve abortar com mensagem de "reconectar" (o problema e o banco, nao a credencial).

---

## 2. Opcoes de Design (Bug D -- Sinalizacao)

### 2.1 Opcao D-1: Campo em ToolExecutionResult (por resultado)

Adicionar `invalidated_provider: Optional[str]` em cada resultado individual.

**Pros:** Granular -- sabe exatamente qual tool causou a invalidacao.
**Contras:** Requer iterar resultados no loop.

### 2.2 Opcao D-2: Campo em ToolExecutionBatchResult (por batch)

Adicionar `invalidated_providers: List[str]` no batch. O executor agrega durante o batch; o loop checa uma vez.

**Pros:** API mais limpa para o loop -- uma checagem. Suporta multiplas invalidacoes.
**Contras:** Perde granularidade de qual tool_call especifica falhou.

### 2.3 Opcao D-3: Excecao customizada

`_invalidate_credential` levanta `CredentialInvalidatedError`.

**Pros:** Interrompe imediatamente.
**Contras:** Abusa de excecoes para controle de fluxo; interrompe processamento de tools de outros providers.

### Decisao: Combinacao D-1 + D-2

Campo `invalidated_provider` no resultado individual (D-1) + campo `invalidated_providers` agregado no batch (D-2). O loop checa o batch uma vez; o trace preserva a granularidade via `to_dict()`.

---

## 3. Decisoes de Design

### D1 -- Bug A: Classificar excecoes em transitorias vs estruturais

Novo metodo `_is_transient_error(exc)` em `GeminiProvider` classifica excecoes:
- **Transitorias** (re-raise para o retry do loop): `TimeoutError`, `ConnectionError`, HTTP 429/500/502/503/504, `RESOURCE_EXHAUSTED`, `DEADLINE_EXCEEDED`, `UNAVAILABLE`.
- **Estruturais** (retornam `finish_reason="error"`): `INVALID_ARGUMENT`, `PERMISSION_DENIED`, e qualquer outra.

Em `_call_llm_with_retry()`, `finish_reason="error"` levanta `LLMCallFailedError` imediatamente (sem retry). `LLMCallFailedError` e re-raised antes do `except Exception` no loop de retry para nao ser tratado como erro transitorio.

### D2 -- Bug B: Separar branches OpenAI e Gemini em `_append_tool_results`

- **OpenAI:** mantém `role="tool"` (correto para a API)
- **Gemini:** delega para `llm.format_tool_result()` que retorna `role="user"` com `tool_call_id`
- **Claude:** sem mudanca (branch existente com tool_result blocks)

No `GeminiProvider.generate()`, o handler de `msg.role == "user"` discrimina via `msg.tool_call_id is not None`: se presente, monta `Part.from_function_response` com fallback de nome `"unknown_tool"`; senao, monta `Part.from_text`.

O bloco `msg.role == "tool"` foi removido: codigo morto num provider Gemini-especifico nao deve ter fallback de compatibilidade com padroes OpenAI.

### D3 -- Bug C: Logar warning

Substituir `except Exception: pass` por `logger.warning(...)`. Mantém degradacao graciosa.

### D4 -- Bug D: Abort loop on credential_invalidated

`_invalidate_credential()` retorna `bool`. Callers condicionam `credential_invalidated` ao retorno — se o commit falhar por infra, o flag nao e setado e o loop continua normalmente.

Apos `tool_executor.execute()`, checar `execution_result.invalidated_providers`. Se nao vazio:
- Setar `terminated_reason = "credential_invalidated"` (nao `is_failed=True` — estado esperado, nao falha tecnica).
- Montar mensagem mencionando o provider.
- Listar tools bem-sucedidas do mesmo batch (se houver) para o usuario nao perder o contexto de mutacoes ja realizadas.
- `break`.

---

## 4. Implementacao

### 4.1 Arquivos Modificados

| Arquivo | Mudanca |
|---------|---------|
| `app/llm/gemini_provider.py` | Bug A: `_is_transient_error()`, re-raise transitorios; Bug B: `format_tool_result` role="user", `generate()` discrimina user vs tool_call_id, fallback `"unknown_tool"`; Bug C: `logger.warning` |
| `app/orchestrator/agentic_loop.py` | Bug A: `finish_reason="error"` -> `LLMCallFailedError` com re-raise; Bug B: branch Gemini separado; Bug D: abort com lista de successes |
| `app/orchestrator/tool_executor.py` | Bug D: `invalidated_provider` em `ToolExecutionResult` e `to_dict()`, `invalidated_providers` em `ToolExecutionBatchResult`, `_invalidate_credential()` retorna `bool` |

### 4.2 Arquivos Criados

| Arquivo | Descricao |
|---------|-----------|
| `app/tests/test_agentic_loop_error_handling.py` | 12 testes: Bug A (4), Bug B (2), Bug D (6) |
| `app/tests/test_gemini_provider.py` | 17 testes: Bug A (11), Bug B (5), Bug C (2) |

---

## 5. Estrategia de Testes

29 testes unitarios cobrindo todos os bugs:

| Bug | Testes | Validacao |
|-----|--------|-----------|
| A | `test_error_finish_reason_*` (4), `TestIsTransientError` (8), `TestTransientErrorReRaise` (2) | LLMCallFailedError levantado sem retry; transitorios re-raised; estruturais viram finish_reason="error" |
| B | `test_gemini_uses_format_tool_result`, `test_openai_branch_uses_role_tool`, `test_format_tool_result_*`, `test_generate_*`, `test_unresolved_tool_call_id_uses_unknown_tool` (7) | Gemini usa role="user", OpenAI mantem role="tool", discriminacao user vs tool_call_id, fallback seguro |
| C | `test_thinking_config_*` (2) | Warning logado, sem excecao propagada |
| D | `test_loop_aborts_*`, `test_loop_content_*`, `test_loop_does_not_call_llm_*`, `test_no_invalidation_*`, `test_abort_message_*` (6) | Loop aborta, mensagem menciona provider, LLM nao chamado apos abort, fluxo normal nao afetado, batch misto lista successes |

Suite completa: **338 testes passando** (incluindo os 29 novos).

---

## 6. Decisao

- [x] Aprovado - Implementar conforme descrito

**Assinaturas:**

- Autor: Claude (2026-03-16)
- Revisor: StackPilot Contributors (2026-03-16)
