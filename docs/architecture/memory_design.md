# Design Document: Arquitetura de Memória do Assistente

**Autor:** Claude
**Data:** 2026-02-28 (atualizado: 2026-03-17)
**Status:** Short-term implementado (Fev 2026), fetch centralizado (Mar 2026), histórico como transcrição (Mar 2026); Long-term em roadmap
**Revisores:** StackPilot Contributors

---

## 1. Contexto

"Memória" do assistente pode significar coisas distintas dependendo do horizonte temporal:

| Camada | Escopo | Duração | Status |
|--------|--------|---------|--------|
| **Short-term** | Histórico da conversa passado ao LLM em cada request | Minutos a dias | Implementado (Fev 2026) |
| **Long-term** | Fatos duráveis escritos em disco, recuperados entre sessões | Indefinido | Roadmap (ver §3) |

Este documento registra as decisões de design de ambas as camadas.

---

## 2. Short-Term Memory: Histórico de Conversa

### 2.1 Problema Encontrado (Fev 2026)

O assistente dizia não ter acesso a mensagens de sessões anteriores. O diagnóstico revelou dois problemas:

**Problema 1 — Limite mínimo hardcoded**
Em `chat.py`, `chat_stream.py` e `conversation_manager.py`, a query ao banco busca apenas as últimas 10 mensagens:

```python
# Em chat.py:122 e chat_stream.py:427
.order_by(ChatMessage.created_at.desc()).limit(10).all()
```

Depois ainda descarta 1 (`recent_messages[1:]`), então o LLM recebe no máximo **9 trocas anteriores**.

**Problema 2 — Limite duplicado e espalhado**
O mesmo número `10` aparece em pelo menos 4 lugares diferentes, incluindo um `[-10:]` redundante dentro do próprio `QueryOrchestrator`. Não há uma fonte da verdade.

**Problema 3 — Limite baseado em contagem, não em tokens**
Uma mensagem pode ter 3 palavras ou 3.000. Limitar por contagem de mensagens é arbitrário e pode tanto desperdiçar budget (mensagens curtas) quanto ignorar mensagens relevantes (mensagens longas).

### 2.2 Decisão de Design

Dois parâmetros em `settings` (config.py), dois concerns separados, enforcement em um único ponto.

#### Parâmetros

```python
HISTORY_FETCH_LIMIT: int = 50        # Quantas mensagens buscar no DB (generoso)
HISTORY_MAX_TOKENS: int = 4000       # Budget de tokens para o LLM
HISTORY_MAX_AGE_DAYS: int = 30       # Janela temporal (None = sem limite)
```

#### Camada 1 — DB Query (fetch generoso + filtro de idade)

Centralizado em `app/services/history.py` (ver §2.5). Duas funções, uma por modelo de dados:

- `fetch_chat_history(db, user_id)` — para `ChatMessage` (endpoints REST)
- `fetch_conversation_history(db, conversation_id)` — para `ConversationMessage` (WhatsApp)

Ambas aplicam `WHERE created_at >= cutoff` + `.limit(HISTORY_FETCH_LIMIT)` no SQL e retornam `List[{"role", "content", "created_at"}]` em ordem cronológica.

Responsabilidade desta camada: trazer dados suficientes e recentes. Sem lógica de corte por tamanho.

#### Camada 2 — QueryOrchestrator (trim por token budget)

O método `_build_messages()` aplica `_trim_history()` antes de montar o array de mensagens para o LLM. Remove o `[-10:]` atual.

```python
def _trim_history(self, history: list[dict]) -> list[dict]:
    """Retorna o subconjunto mais recente que cabe no token budget.

    Itera do mais recente ao mais antigo e para quando o budget é esgotado.
    A mensagem mais recente é sempre incluída, mesmo que exceda o budget sozinha.
    """
    budget = settings.HISTORY_MAX_TOKENS * 4  # ~4 chars/token (estimativa)
    result = []
    for msg in reversed(history):
        if budget <= 0:
            break
        budget -= len(msg.get("content", ""))
        result.append(msg)
    return list(reversed(result))
```

Responsabilidade desta camada: garantir que o contexto enviado ao LLM não ultrapasse o budget. A iteração de mais recente para mais antigo naturalmente prioriza mensagens recentes.

#### Separação de concerns

| Concern | Onde é resolvido | Parâmetro |
|---------|-----------------|-----------|
| Relevância temporal (mensagens velhas) | `app/services/history.py` — `WHERE created_at >= cutoff` | `HISTORY_MAX_AGE_DAYS` |
| Tamanho do contexto enviado ao LLM | `QueryOrchestrator._trim_history()` | `HISTORY_MAX_TOKENS` |
| Quanto buscar no banco | `app/services/history.py` — `LIMIT` | `HISTORY_FETCH_LIMIT` |

### 2.3 Estratégia de Testes

**Evals: não aplicáveis.** O comportamento é determinístico — não envolve julgamento do LLM. Evals são reservados para qualidade de resposta do assistente.

**Arquivo:** `app/tests/test_history_memory.py`

| Classe | Tipo | O que verifica |
|--------|------|----------------|
| `TestTrimHistory` | Unit | Budget: lista vazia, todas cabem, descarta antigas, mensagem gigante sempre incluída, ordem cronológica, zera budget exatamente |
| `TestBuildMessages` | Unit | Histórico injetado como 1 transcript (não N msgs nativas); sem histórico → só system + query |
| `TestRelativeTime` | Unit | < 1 min → "agora"; 5 min, 1h, 2h, 1 dia, 3 dias; datetime naive tratado como UTC |
| `TestFormatHistoryTranscript` | Unit | Vazio → ""; tags `<conversation_history>`; user→"Usuário", assistant→"Assistente"; sem created_at omite timestamp; com created_at inclui tempo relativo; `<`/`>` escapados; múltiplas msgs em ordem cronológica; campo created_at ausente aceito |
| `TestAgeFilter` | Integration | Filtro de idade no SQL: exclui antigas, inclui recentes, sem filtro retorna tudo |
| `TestFetchChatHistory` | Integration | Ordem cronológica com `created_at`; exclui fora da janela; `exclude_last=True`; respeita `HISTORY_FETCH_LIMIT` |
| `TestFetchConversationHistory` | Integration | Ordem cronológica; `direction` → `role`; exclui fora da janela |

Os integration tests usam SQLite in-memory via `conftest.py`. Execução: `cd backend && venv/bin/python -m pytest app/tests/test_history_memory.py -v`

### 2.4 Racional das Decisões

**Por que filtrar por idade no banco (e não no orchestrator)?**

Porque é mais eficiente — não traz dados para descartar depois. Além disso, o orchestrator já tem sua própria responsabilidade (trim por tokens).

**Por que `HISTORY_MAX_AGE_DAYS = 30` como default?**
Mensagens com mais de 30 dias raramente fornecem contexto útil para uma conversa em andamento. O usuário provavelmente já mudou de assunto várias vezes. Essa janela pode ser ajustada; valores menores são mais conservadores, valores maiores incluem mais histórico.

_Nota: o endpoint `/chat/history` já tem retenção por plano (Free=7d, Pro=30d, Business=90d, Enterprise=365d). O `HISTORY_MAX_AGE_DAYS` é um parâmetro separado — controla o contexto enviado ao LLM, não o que o usuário pode visualizar. Acoplar os dois valores adicionaria dependência desnecessária com o sistema de subscription._

**Por que estimativa de chars (não tokenizer real)?**
Um tokenizer real (ex: tiktoken) adicionaria uma dependência para um ganho marginal. A estimativa `chars / 4` tem margem de segurança embutida — o context window do Claude é muito maior que 4k tokens. Se a precisão se tornar um problema real no futuro, `len(content.split()) * 1.3` é um passo intermediário sem dependência.

**Os dois mecanismos são complementares, não redundantes:**
- O age cutoff filtra *o que é relevante*.
- O token budget filtra *o quanto cabe*.
- Cenário onde um resolve e o outro não: usuário inativo por 45 dias volta com poucas mensagens curtas → token budget não ajuda (cabe tudo), age cutoff descarta corretamente.

### 2.5 Refatoração: Centralização do Fetch de Histórico (Mar 2026)

**Problema encontrado:** A lógica de fetch (filtro de idade + limit) estava duplicada em 3 callers (`chat.py POST /`, `chat_stream.py`, `conversation_manager.py`) e **ausente** em 2 (`chat.py POST /verified`, `owner_handler.py`). Os dois endpoints inconsistentes usavam `.limit(10)` hardcoded e não aplicavam `HISTORY_MAX_AGE_DAYS`, podendo enviar ao LLM mensagens de 30+ dias atrás sem filtro.

**Solução:** Centralizar em `app/services/history.py` com duas funções:

| Função | Modelo ORM | Callers |
|--------|-----------|---------|
| `fetch_chat_history(db, user_id)` | `ChatMessage` | `chat.py POST /`, `chat.py POST /verified`, `chat_stream.py` |
| `fetch_conversation_history(db, conversation_id)` | `ConversationMessage` | `conversation_manager.py`, `owner_handler.py` |

Ambas:
- Aplicam `WHERE created_at >= cutoff` quando `HISTORY_MAX_AGE_DAYS > 0`
- Aplicam `.limit(settings.HISTORY_FETCH_LIMIT)`
- Retornam `List[{"role", "content", "created_at"}]` em ordem cronológica
- O campo `created_at` é incluído para uso futuro (ex: injeção de timestamps no contexto do LLM)

O `QueryOrchestrator._trim_history()` continua inalterado — recebe o resultado do helper e aplica apenas o corte por token budget. O campo extra `created_at` no dict é ignorado (o orchestrator só lê `role` e `content`).

**Testes adicionados:** `TestFetchChatHistory` e `TestFetchConversationHistory` em `app/tests/test_history_memory.py`.

### 2.6 Formato do Histórico: Transcrição com Timestamps (Mar 2026)

#### Problema: viés de ownership do LLM

O histórico era injetado no array de mensagens como roles nativas (`user`/`assistant`). Isso faz o LLM tratar respostas históricas como se fossem suas próprias respostas recentes — quando perguntado sobre o saldo, respondia com o valor que apareceu antes no chat em vez de chamar a tool. O template v4 já tem a seção "Dados em Tempo Real — SEMPRE consulte as tools" (anti-staleness), mas com roles nativas essa instrução compete contra o viés estrutural de ownership — a instrução textual perde.

#### Alternativas consideradas

| Abordagem | Problema |
|-----------|---------|
| Roles nativas (`user`/`assistant`) — status quo | LLM trata respostas históricas como próprias; instrução textual não é suficiente |
| NATIVE_PAIRS: few-shot nativo para N trocas mais recentes | Reintroduz ownership para mensagens recentes, que podem ter horas ou dias de idade |
| Transcrição completa com timestamps relativos | Elimina ownership; timestamps comunicam staleness imediatamente |

#### Decisão: todo histórico como transcrição

O histórico é convertido para uma transcrição textual com timestamps relativos ("há 5 min", "há 2h", "há 3 dias") e injetado como um único `user` message com tags `<conversation_history>`. O LLM recebe o contexto como "observação do que aconteceu", não como "o que eu disse antes".

```
<conversation_history>
Usuário (há 2h): qual meu saldo?
Assistente (há 2h): Seu saldo é R$ 1.500,00.
Usuário (há 5 min): e agora?
</conversation_history>
```

**Implementação:** `format_history_transcript()` e `_relative_time()` em `app/services/history.py`. O `QueryOrchestrator._build_messages()` chama o formatter após `_trim_history()`.

**Sanitização:** `<` e `>` no conteúdo são escapados para `&lt;`/`&gt;` para evitar quebra dos delimitadores XML. Não é uma defesa contra prompt injection via texto puro — esse vetor já existe com roles nativas e é mitigado pelo system prompt (v4).

**Sem mudança no template v4:** a instrução anti-staleness já existe e continua como reforço textual. A mudança estrutural (transcrição) é o componente que faltava.

**Overhead de tokens:** o formato `"Usuário (há Xh): ..."` adiciona ~20 chars/mensagem. Para 20 mensagens, ~450 chars extras (~3% do budget). `_trim_history()` usa `budget * 0.95` para compensar esse overhead antes da formatação.

#### Limitação conhecida: memória WhatsApp efetiva é por sessão

`fetch_conversation_history()` filtra por `conversation_id`. Após 24h de inatividade, `_get_or_create_conversation()` cria nova `Conversation` — o histórico da anterior não aparece. `HISTORY_MAX_AGE_DAYS=30` é ineficaz após quebra de sessão.

| Canal | Filtro | Memória efetiva |
|-------|--------|-----------------|
| REST API | `user_id` | Até 30 dias (`HISTORY_MAX_AGE_DAYS`) |
| WhatsApp | `conversation_id` | Duração da sessão (max 24h de inatividade) |

Essa limitação é intencional: short-term memory serve continuidade dentro da sessão. Contexto cross-session é responsabilidade da long-term memory (§3).

**Testes adicionados:** `TestRelativeTime`, `TestFormatHistoryTranscript`, `TestBuildMessages` (atualizado) em `app/tests/test_history_memory.py`.

---

## 3. Long-Term Memory: Memória Persistente (Roadmap)

> **Status:** Não implementado. Esta seção documenta a direção planejada baseada no padrão adotado pelo OpenClaw.

### 3.1 Problema que a Short-Term Memory não resolve

A memória de conversa (§2) é **efêmera por natureza**: fatos importantes mencionados em uma conversa ("meu cliente principal é a Empresa X", "prefiro relatórios em PDF") não sobrevivem à janela temporal e de tokens. O usuário precisa repetir contexto a cada nova conversa.

### 3.2 Conceito: Memória como Arquivos Markdown em Disco

O padrão do OpenClaw é elegante: **arquivos Markdown são a fonte da verdade**. O modelo "lembra" apenas o que está escrito em disco.

Duas camadas de arquivo:

| Arquivo | Tipo | Conteúdo | Quando ler |
|---------|------|----------|------------|
| `MEMORY.md` | Curado, permanente | Preferências, decisões duráveis, contexto de negócio do usuário | Sempre (injetado no system prompt) |
| `memory/YYYY-MM-DD.md` | Diário, append-only | Notas do dia, contexto de sessão corrente | Hoje + ontem |

A distinção entre os dois é de durabilidade, não de volume:
- `MEMORY.md` contém *o que deve durar indefinidamente*
- `memory/YYYY-MM-DD.md` contém *o que aconteceu hoje* (pode ser descartado após N dias)

### 3.3 Como a Memória é Escrita

No OpenClaw, o modelo escreve em memória por três caminhos:

1. **Instrução explícita do usuário** — "lembre que prefiro relatórios semanais" → o assistente escreve em `MEMORY.md`.
2. **Memory flush pré-compactação** — quando a sessão está próxima do limite de context window, um turno silencioso solicita ao modelo que escreva fatos duráveis antes da compactação. O usuário não vê esse turno (resposta `NO_REPLY`).
3. **Notas diárias autônomas** — o modelo pode proativamente registrar em `memory/YYYY-MM-DD.md` durante a conversa.

### 3.4 Recuperação: Busca Semântica

Com volume de memória crescendo, a busca linear é ineficiente. O OpenClaw indexa os arquivos de memória em SQLite com embeddings vetoriais, oferecendo:

- **Busca semântica** (`memory_search`) — encontra trechos relevantes mesmo com wording diferente
- **Busca híbrida BM25 + vetorial** — combina match exato (IDs, símbolos) com match semântico (paráfrases)
- **Temporal decay** — notas recentes recebem score mais alto; notas antigas decaem exponencialmente
- **MMR reranking** — elimina resultados redundantes/duplicados entre notas de dias diferentes

### 3.5 Implicações de Design para o StackPilot

Quando implementado, a memória de longo prazo mudaria o pipeline de construção do system prompt:

```
Antes (atual):
  SOUL.md + agent catalog + knowledge context + ai_config overrides

Depois (com long-term memory):
  SOUL.md + MEMORY.md (usuário) + memory/YYYY-MM-DD.md (hoje/ontem)
  + agent catalog + knowledge context + ai_config overrides
  + memory_search results (top-K snippets relevantes à query)
```

O `MEMORY.md` seria **por workspace** (não por usuário), pois o contexto de negócio relevante é do workspace. Usuários que compartilham um workspace beneficiariam da mesma memória.

### 3.6 O que NÃO mudar

A short-term memory (§2) continua existindo mesmo com long-term memory implementada. As duas camadas são complementares:

- **Short-term**: contexto imediato da conversa (últimas N mensagens / M tokens)
- **Long-term**: fatos duráveis sobre o usuário/negócio (preferências, entidades conhecidas, decisões passadas)

A diferença central é que short-term é **automática e efêmera**; long-term é **intencional e persistente**.

---

## 4. Resumo de Decisões

| Decisão | Escolha | Alternativa Descartada | Motivo |
|---------|---------|----------------------|--------|
| Limite de histórico | Token budget (chars/4) | Contagem de mensagens | Mensagens têm tamanhos muito variados |
| Fonte da verdade | `settings` (config.py) | Constantes hardcoded em cada arquivo | Single source of truth, evita drift |
| Enforcement do token budget | Apenas no `QueryOrchestrator` | Em cada endpoint | Single brain architecture |
| Filtro de idade | `app/services/history.py` (`WHERE created_at >= cutoff`) | Pós-fetch no orchestrator | Eficiência; não trazer dados para descartar |
| Centralização do fetch | Helper em `app/services/history.py` | Lógica duplicada em cada endpoint | Single source of truth; elimina inconsistências |
| Formato do histórico | Transcrição com timestamps em `<conversation_history>` | Roles nativas (user/assistant) | Elimina viés de ownership do LLM; timestamps comunicam staleness |
| Cobertura da transcrição | 100% das mensagens | NATIVE_PAIRS (few-shot para últimas N trocas) | Msgs recentes podem ter horas/dias; NATIVE_PAIRS reintroduz ownership |
| Timestamps | Relativos ("há 2h") | Absolutos ("14:30 15/03") | Comunicam staleness imediatamente sem aritmética de datas |
| Sanitização do conteúdo | Escapar `<`/`>` → `&lt;`/`&gt;` | Sem sanitização | Previne quebra dos delimitadores XML de `<conversation_history>` |
| Formatter | `app/services/history.py` | `QueryOrchestrator._build_messages()` | Separação de concerns: todo histórico num módulo |
| Budget margin para overhead de transcrição | `budget * 0.95` | Sem margem | Prefixos + tags adicionam ~3% de chars; margem absorve sem ajustes dinâmicos |
| Coupling com planos de subscription | Desacoplado | Usar retenção do plano como `MAX_AGE` | Adiciona dependência desnecessária |
| Long-term memory format | Markdown em disco | DB como fonte de verdade | Portabilidade, legibilidade, padrão do OpenClaw |
