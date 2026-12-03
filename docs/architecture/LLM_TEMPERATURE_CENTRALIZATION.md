# Design Doc: Centralização da Temperatura do LLM

**Status**: Implementado
**Autor**: Claude (revisado com input do time)
**Data**: 2026-03-07

---

## Problema

A temperatura do LLM controla o nível de aleatoriedade nas respostas. Um valor alto (ex: `0.7`) aumenta a "criatividade" — o que é útil para copywriting, mas nocivo para um agente operacional que executa ações reais (cobranças, calendário, etc.), pois amplifica alucinações.

`0.7` estava hardcoded em **9 lugares diferentes** no codebase, sem fonte única de verdade. Além disso, `AIConfig.temperature` existia no banco de dados (por workspace) mas **nunca era lida nem usada** no fluxo real — infraestrutura construída e nunca conectada.

### Sintoma observado
O LLM descreveu textualmente a execução de uma tool inexistente (`asaas_sandbox_delete_payment`), inventou um JSON de resposta e confirmou ao usuário que a cobrança havia sido deletada. Temperatura alta é um fator contribuinte — não a causa exclusiva, mas reduz o limiar de confiança ilusória do modelo.

---

## Goals

- **G1**: ✅ Existir exatamente uma fonte de verdade para o valor padrão de temperatura
- **G2**: ✅ O valor padrão ser adequado para um agente operacional (baixa criatividade)
- **G3**: ✅ Override por workspace via `AIConfig.temperature` funcionar end-to-end (canal WhatsApp)
- **G4**: ✅ Código morto e redundâncias removidos

## Non-Goals

- Não contempla outros parâmetros de sampling (top_p, top_k, frequency_penalty)
- Não resolve a alucinação em si — apenas reduz sua probabilidade como uma camada de mitigação
- Não implementa temperatura diferente por tipo de query (ferramenta vs. resposta conversacional são o mesmo agente no fluxo atual)

---

## Estado Anterior (pré-implementação)

### Mapa de ocorrências

| Arquivo | Linha | Valor | Tipo |
|---------|-------|-------|------|
| `app/llm/base.py` | 61 | `0.7` | default de método (abstrato) |
| `app/llm/claude_provider.py` | 24 | `0.7` | default de método |
| `app/llm/openai_provider.py` | 24 | `0.7` | default de método |
| `app/llm/gemini_provider.py` | 34 | `0.7` | hardcode no `__init__` (código morto) |
| `app/llm/gemini_provider.py` | 87 | `0.7` | default de método |
| `app/llm/factory.py` | 241 | `0.7` | default em `LLMWithFallback.generate()` |
| `app/orchestrator/agentic_loop.py` | 76 | `0.7` | default em `LoopConfig` dataclass |
| `app/api/v1/endpoints/chat_stream.py` | 214 | `0.7` | hardcode — bypassa o LoopConfig |
| `app/api/v1/endpoints/chat_stream.py` | 361 | `0.7` | hardcode — bypassa o LoopConfig |
| `app/models/ai_config.py` | 108 | `0.7` | default de coluna DB |

### Fluxo problemático

```
QueryOrchestrator
  → LoopConfig(temperature=0.7)        ← hardcoded no dataclass
    → agentic_loop → llm.generate(temperature=0.7)

chat_stream.py → process_with_tracking()
  → orchestrator.llm.generate(temperature=0.7)  ← bypassa LoopConfig completamente

AIConfig.temperature (DB)              ← nunca lido, nunca usado
```

---

## Decisões de Design

### D1: Fonte de verdade em `app/core/config.py`

O projeto já usa `pydantic_settings.BaseSettings` com singleton `settings` para todas as configurações de ambiente (`LLM_PROVIDER`, `LLM_MODEL`, chaves de API, etc.). Adicionar `DEFAULT_LLM_TEMPERATURE` segue o padrão existente e permite sobrescrita via `.env` sem alterar código.

**Alternativa rejeitada**: constante em arquivo `constants.py` separado — cria um segundo padrão sem necessidade, o `settings` já resolve.

### D2: `None` como sentinela nas assinaturas de método

Default de argumento em Python é avaliado em tempo de importação do módulo. Usar `temperature: float = settings.DEFAULT_LLM_TEMPERATURE` diretamente travaria o valor no momento do import — problemático em testes que mockam `settings` após o import. A solução padrão em Python é usar `None` como sentinela e resolver no corpo:

```python
def generate(self, ..., temperature: Optional[float] = None, ...):
    temp = temperature if temperature is not None else settings.DEFAULT_LLM_TEMPERATURE
```

Isso garante avaliação em runtime sem overhead. Validado por `test_claude_provider_runtime_patch` e `test_loop_config_respects_patched_settings`.

### D3: Temperatura escolhida: `0.2`

| Faixa | Característica | Caso de uso |
|-------|---------------|-------------|
| 0.0 | Determinístico | Avaliação/judge (já usado no `llm_judge.py`) |
| 0.1–0.3 | Focado, consistente | **Agentes operacionais** ← aqui |
| 0.5–0.7 | Balanceado | Chatbots genéricos |
| 0.8–1.0 | Criativo | Geração de conteúdo |

`0.2` é ajustável via `.env` sem deploy — configuração, não decisão arquitetural permanente.

### D4: `chat_stream.py` lê temperatura do `LoopConfig` do orchestrator

Em vez de hardcodar ou importar settings diretamente, `chat_stream.py` lê a temperatura do `LoopConfig` já configurado no orchestrator. Isso garante herança automática do override por workspace sem acoplamento adicional.

### D5: Migration Alembic inclui UPDATE para rows existentes

`Column(Float, default=settings.DEFAULT_LLM_TEMPERATURE)` no SQLAlchemy afeta apenas novas inserções. A migration inclui UPDATE explícito para workspaces já criados. Seguro pois `AIConfig.temperature` nunca foi exposta via UI — nenhum workspace customizou esse valor intencionalmente.

### D6: Override por workspace implementado no canal WhatsApp

`ConversationManager._get_orchestrator()` é o único ponto de instanciação onde `ai_config` estava disponível no contexto. Os demais endpoints (`chat.py`, `chat_stream.py`, `owner_handler.py`) não carregam `ai_config` — usam o default global. Wiring adicional nesses endpoints seria over-engineering neste momento.

---

## Implementação

### Arquivos alterados

| Arquivo | Mudança |
|---------|---------|
| `app/core/config.py` | `DEFAULT_LLM_TEMPERATURE: float = 0.2` adicionado ao bloco LLM |
| `app/orchestrator/agentic_loop.py` | `temperature: float = field(default_factory=lambda: settings.DEFAULT_LLM_TEMPERATURE)` |
| `app/llm/base.py` | Assinatura `temperature: Optional[float] = None` |
| `app/llm/claude_provider.py` | Sentinela `None` + `temp = temperature if temperature is not None else settings.DEFAULT_LLM_TEMPERATURE` |
| `app/llm/openai_provider.py` | Idem |
| `app/llm/gemini_provider.py` | Remove `self.generation_config` do `__init__` (código morto); sentinela `None` |
| `app/llm/factory.py` | Sentinela `None` + resolve antes do loop de fallback |
| `app/api/v1/endpoints/chat_stream.py` | 2 hardcodes → `orchestrator.agentic_loop.config.temperature` |
| `app/models/ai_config.py` | `default=settings.DEFAULT_LLM_TEMPERATURE` (não literal `0.2`) |
| `alembic/versions/20260307_llm_temperature_default.py` | Migration com `ALTER COLUMN` + `UPDATE` para rows existentes |
| `app/channels/conversation_manager.py` | `_get_orchestrator(ai_config=None)` + `LoopConfig(temperature=ai_config.temperature if ai_config else settings.DEFAULT_LLM_TEMPERATURE)` |

### Fluxo após implementação

```
settings.DEFAULT_LLM_TEMPERATURE = 0.2   ← fonte única de verdade (sobrescritível via .env)
        │
        ├── LoopConfig(temperature=...)   ← default_factory lê settings em runtime
        │     └── agentic_loop.generate(temperature=self.config.temperature)
        │
        ├── chat_stream.py               ← lê orchestrator.agentic_loop.config.temperature
        │
        └── providers (generate)         ← sentinela None → settings.DEFAULT_LLM_TEMPERATURE

Override por workspace (canal WhatsApp):
  AIConfig.temperature (DB)
        └── ConversationManager._get_orchestrator(ai_config)
              └── LoopConfig(temperature=ai_config.temperature)
```

### Notas de implementação

- `ai_config.py` usa `default=settings.DEFAULT_LLM_TEMPERATURE` (não literal `0.2`) — mantém coerência com a fonte única de verdade
- Override por workspace **funciona apenas no canal WhatsApp** nesta versão; outros endpoints usam o default global
- `GeminiProvider.__init__` não tem mais `self.generation_config` — `generate()` já criava `GenerationConfig` inline, tornando o atributo código morto

---

## Testes

Arquivo: `app/tests/test_llm_temperature.py` — **14 testes, todos passando**

| Teste | Invariante validada |
|-------|---------------------|
| `test_settings_default_temperature_is_low` | Valor é `0.2` |
| `test_settings_default_temperature_not_0_7` | Regressão: não é o antigo `0.7` |
| `test_loop_config_default_uses_settings` | `LoopConfig()` usa settings |
| `test_loop_config_default_not_hardcoded_0_7` | Regressão: não é `0.7` hardcoded |
| `test_loop_config_respects_patched_settings` | `field(default_factory=...)` avalia em runtime |
| `test_loop_config_explicit_override` | Override explícito funciona |
| `test_claude_provider_uses_default_when_temperature_none` | Sentinela `None` resolve para settings |
| `test_claude_provider_respects_explicit_temperature` | Temperatura explícita tem precedência |
| `test_claude_provider_runtime_patch` | Patch após import é respeitado |
| `test_openai_provider_uses_default_when_temperature_none` | Idem para OpenAI |
| `test_openai_provider_respects_explicit_temperature` | Idem |
| `test_gemini_provider_no_dead_generation_config` | `self.generation_config` removido |
| `test_get_orchestrator_with_ai_config_uses_its_temperature` | Wiring `ai_config.temperature → LoopConfig` |
| `test_get_orchestrator_without_ai_config_uses_settings_default` | Fallback para settings quando sem ai_config |

Suite completa: **191 testes passando**, zero regressões.

---

## Pros e Contras

### Prós

- **Única fonte de verdade**: mudar temperatura em produção é alterar uma variável de ambiente, sem deploy
- **Override por workspace funciona de verdade**: infraestrutura de DB que existia sem uso finalmente conectada (canal WhatsApp)
- **Reduz superfície de alucinação**: `0.2` vs `0.7` é diferença mensurável em consistência de agentes operacionais
- **Remove código morto**: `self.generation_config` do Gemini `__init__` eliminado
- **Testes confiáveis**: sentinela `None` permite mock correto de settings em testes

### Contras / Limitações conhecidas

| Item | Severidade | Observação |
|------|-----------|-----------|
| Override por workspace não cobre `chat.py` e `chat_stream.py` | Baixa | Esses endpoints não carregam `ai_config`; usam default global `0.2` |
| Respostas podem soar "mais mecânicas" com `0.2` | Baixa | Ajustável via `.env`; `0.2` ainda tem variação |
