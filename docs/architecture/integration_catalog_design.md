# Design Document: Catálogo de Integrações e Setup Assistido

**Autor:** StackPilot Contributors
**Data:** 2026-03-02
**Status:** Implementação completa (etapas 0-7)
**Revisores:** StackPilot Contributors

---

## 1. Problema

O system prompt é montado dinamicamente e contém apenas os agentes/serviços para os quais o usuário **já possui integrações ativas**. Para um usuário novo (ou com integração parcial), o assistente é cego ao catálogo completo — não sabe o que *poderia* fazer, só o que *pode* fazer agora.

**Consequências:**
- Usuário novo pede "criar cobrança" → assistente responde "não posso ajudar" (sem mencionar que Asaas existe e pode ser configurado)
- Usuário com Asaas pede "agendar reunião" → assistente não sabe que Google Calendar está disponível
- Nenhuma orientação sobre como ativar integrações

**Objetivo:** O assistente deve ter consciência do catálogo completo, distinguir entre integrações ativas e disponíveis, e guiar o usuário para configurar o que falta — inclusive iniciando o processo de setup.

---

## 2. Abordagens Avaliadas

### 2.1 Abordagem A — Catálogo estático no prompt (duas seções)

Dividir o `{agent_catalog}` no template em "Ativas" e "Disponíveis (não configuradas)", ambas montadas em `build_system_prompt()`.

**Prós:** Simplicidade extrema (~30 linhas), zero latência, LLM tem contexto completo numa chamada.
**Contras:** Custo de tokens cresce com catálogo (~100-200 tokens/agente); sem detalhes de *como* configurar.

### 2.2 Abordagem B — Tool de ação sob demanda

O prompt inclui lista compacta dos serviços não-integrados. Uma tool (`start_integration_setup`) permite ao LLM iniciar o setup de uma integração — gerando link seguro e instruções.

**Prós:** Prompt leve, ação concreta (não apenas informação), escala bem.
**Contras:** Consome round do AgenticLoop.

### 2.3 Abordagem C — Agente "Integration Manager" dedicado

Novo `BaseAgent` com tools como `list_available`, `get_setup_guide`, `check_status`.

**Prós:** Consistente com a arquitetura de agentes existente.
**Contras:** Over-engineering — o agente não chama API externa, precisa de acesso ao registry/DB (quebra o contrato de `execute_action`), e o problema pode ser resolvido com menos complexidade.

### 2.4 WhatsApp Flows para seleção de provider

Dropdown nativo no WhatsApp listando todos os providers, usando a infraestrutura de Flows já implementada para onboarding.

**Prós:** UX nativa, resolve limitação de 3 botões, infraestrutura 100% pronta.
**Contras:** Flow JSON desacoplado do `AgentRegistry` (dessincronização), requer republicar na Meta a cada mudança.

---

## 3. Decisão: Consciência (A) + Ação (B)

**Adotamos A+B, descartamos C e adiamos WhatsApp Flows (ver §8).**

A e B resolvem **problemas diferentes** e são complementares:

| | A — Catálogo no prompt | B — Tools internas |
|--|------------------------|---------------------|
| **Resolve** | O LLM **sabe** que serviços não-integrados existem | O LLM **pode agir**: mostrar instruções e iniciar configuração |
| **Quando atua** | Em toda request (passivo, zero latência) | Sob demanda, quando o usuário quer configurar (consome 1 round) |
| **Sem A** | LLM não sabe que Google Calendar é opção → não tem motivo para chamar nenhuma tool | — |
| **Sem B** | LLM sabe que Google Calendar existe mas só diz "configure pelo painel" — sem instruções, sem link | — |

**A é o conhecimento. B é a capacidade de agir sobre esse conhecimento.**

### 3.1 Catálogo no prompt (A — consciência)

`build_system_prompt()` monta duas seções:

```
## Suas Integrações Ativas
- **Asaas**: Gestão de cobranças e clientes

## Serviços Disponíveis (requerem configuração)
- **Google Calendar**: Gestão de agenda e eventos
- **PagSeguro**: Processamento de pagamentos
- ...
```

Alterações em `_build_catalog()`: recebe `registry` completo + `active_providers`, retorna as duas seções. Custo estimado: ~50-100 tokens extras para 9 agentes. Aceitável até ~30 agentes.

### 3.2 Tool interna (B — ação): `start_integration_setup`

Uma única tool registrada no `QueryOrchestrator` (não é agente, não passa pelo fluxo agente/credencial):

| Tool | Propósito | Parâmetros | Retorno |
|------|-----------|------------|---------|
| `start_integration_setup` | Inicia o processo de setup | `provider: str` (opcional) | Com provider: ConnectToken + instruções. Sem provider: lista de opções |

> **Nota:** Avaliamos ter uma tool separada `get_integration_guide` apenas para consultar instruções (sem gerar link). Descartada porque se sobrepõe a `start_integration_setup` — quando o LLM quer orientar sobre setup, vai querer dar o link também. Uma tool resolve ambos os casos.

### 3.3 Comportamento de `start_integration_setup`

**Com `provider` especificado:**
1. Valida que o provider existe no `AgentRegistry`
2. Gera `ConnectToken` (30 min, single-use)
3. Retorna `ChannelResponse` com `agent.get_setup_message(link)` — mensagem com instruções + link

**Sem `provider` (mostrar opções):**
1. Lista todos os providers disponíveis não-integrados
2. No WhatsApp: lista numerada em texto (1. Asaas, 2. MercadoPago, ...)
3. Na API REST: lista estruturada para o frontend renderizar
4. Aguarda resposta do usuário → LLM interpreta e chama novamente com `provider`

**Disponível em todos os canais** (WhatsApp owner bot + API REST). No web, o frontend já tem o `IntegrationModal`, mas o assistente no chat web também pode guiar via esta tool.

---

## 4. Template v3 do System Prompt

```yaml
v3:
  content: |
    Você é o StackPilot, assistente inteligente para gestão de negócios.

    Agora: {current_datetime}

    ## Suas Integrações Ativas
    {active_catalog}

    ## Serviços Disponíveis (requerem configuração)
    {available_catalog}

    ## Comportamento
    - Com integrações ativas: execute normalmente usando as tools.
    - Pedido que requer integração não configurada: informe que o serviço
      está disponível, diga brevemente o que ele permite, e pergunte se o
      usuário quer configurar. Se sim, use `start_integration_setup`.
    - Pedido fora do catálogo inteiro: informe que não está disponível.
      Se houver alternativa dentro do catálogo, sugira de forma concisa.
    - NUNCA invente tools, integrações ou workarounds.
    - NUNCA tente chamar tools de integrações que não estão ativas.

    ## Persona
    {soul}
```

---

## 5. Fonte de Verdade: o Próprio Agente (`BaseAgent`)

### 5.1 Problema original

Hoje as instruções de configuração estão espalhadas em constantes no `OnboardingService` (`CONNECT_ASAAS_MSG`, `CONNECT_MERCADOPAGO_MSG`, etc.), desconectadas dos agentes que representam.

### 5.2 Abordagens descartadas

**`PROVIDER_CATALOG` separado:** Dict com `display_name`, `description`, `auth_type`, `setup_steps`, `connect_msg` por provider. Descartado — duplica campos que já existem no `BaseAgent`, exige manutenção em dois lugares.

**`setup_steps` como lista Python:** Lista estruturada de passos (ex: `["Entre em app.asaas.com", "Config → API Key", ...]`) + template que monta a mensagem. Descartado — duplica o conteúdo do `setup_message`, adiciona complexidade sem ganho (o template engessa a formatação e não generaliza para todos os tipos de provider).

### 5.3 Decisão: `BaseAgent.get_setup_message(link)`

O agente já é a autoridade sobre si mesmo. Adicionamos **um método** que retorna a mensagem de setup completa — texto pronto, com link embutido. Cada agente tem liberdade total sobre formato e conteúdo:

```python
# Em BaseAgent (base.py)
def get_setup_message(self, link: str) -> str:
    """Mensagem de setup com instruções e link.

    Subclasses sobrescrevem para instruções específicas do provider.
    """
    return (
        f"Para conectar o *{self.display_name}*, acesse o link abaixo:\n\n"
        f"🔗 {link}\n\n"
        f"_(Link seguro, válido por 30 min)_"
    )
```

```python
# Em AsaasAgent (asaas.py)
def get_setup_message(self, link: str) -> str:
    return (
        f"Para conectar o *Asaas*, acesse o link e cole sua API Key:\n\n"
        f"🔗 {link}\n\n"
        f"_(Link seguro, válido por 30 min)_\n\n"
        f"📋 *Como obter a API Key:*\n"
        f"1. Entre em app.asaas.com\n"
        f"2. Configurações → Integrações → API Key\n"
        f"3. Copie e cole no link acima"
    )
```

```python
# Em GoogleCalendarAgent (google_calendar.py)
def get_setup_message(self, link: str) -> str:
    return (
        f"Para conectar o *Google Calendar*, acesse o link abaixo:\n\n"
        f"🔗 {link}\n\n"
        f"_(Link seguro, válido por 30 min)_\n\n"
        f"Você será direcionado para autorizar o StackPilot "
        f"a acessar sua agenda Google."
    )
```

Sem dicts, sem listas intermediárias, sem templates. Uma string, um método.

> **Nota sobre `link` e tipos de auth:** O parâmetro `link` é sempre uma URL de ConnectToken (`/connect/{token_id}`), independente do tipo de autenticação. O ConnectToken é o ponto de entrada seguro — a diferenciação (input de API key vs redirect OAuth) acontece no frontend. O agente não sabe como o link foi gerado, apenas o embute na mensagem com o texto adequado ao seu tipo de auth.

### 5.4 Consumidores (todos via registry)

| Consumidor | O que usa do agente | Como |
|------------|---------------------|------|
| `start_integration_setup` tool | `get_setup_message(link)` | Gera ConnectToken, chama o método, retorna |
| `OnboardingService` | `get_setup_message(link)` (via `IntegrationFlowService`) | Envia instruções durante onboarding |
| `build_system_prompt` | `display_name`, `description` | Monta seções "Ativas" e "Disponíveis" |

### 5.5 Vantagens

- **Simplicidade máxima**: um método, uma string — sem dicts, sem listas, sem formatadores
- **Flexibilidade total**: cada agente decide seu formato (API key vs OAuth vs multi-step)
- **Uma fonte de verdade**: tudo sobre um provider está no seu arquivo de agente
- **Um ponto de manutenção**: novo provider = um arquivo
- **Default seguro**: `BaseAgent.get_setup_message()` retorna mensagem genérica
- **Sem `{link}` como placeholder em string**: o link é parâmetro do método — sem risco de `.format()` quebrar

### 5.6 Migração

As constantes `CONNECT_*_MSG` do `OnboardingService` são eliminadas. O conteúdo de cada uma migra para `get_setup_message()` do agente correspondente. O `PROVIDER_ALIASES` permanece no `OnboardingService` ou migra para o `IntegrationFlowService`, pois é lógica de parsing de input — não metadado do agente.

---

## 6. Refactor do OnboardingService

O `OnboardingService` hoje contém lógica reutilizável para setup de integrações (estados `SHOWING_MENU`, `AWAITING_TOKEN_SUBMISSION`, `_generate_connect_link()`, mensagens `CONNECT_*_MSG`).

**Proposta:** Extrair para `IntegrationFlowService`:
- `generate_connect_link(user_id, provider)` → Gera ConnectToken + chama `agent.get_setup_message(link)` → retorna mensagem pronta
- `list_available_providers(registry, active_providers)` → lista formatada
- `PROVIDER_ALIASES` (mapa de aliases texto → provider name)

As constantes `CONNECT_*_MSG` são eliminadas — a informação vive em cada agente via `get_setup_message()` (§5).

O `OnboardingService` passa a usar `IntegrationFlowService` internamente. A tool `start_integration_setup` também usa.

---

## 7. Riscos e Mitigações

| Risco | Impacto | Mitigação |
|-------|---------|-----------|
| LLM confunde "disponível" com "ativo" e tenta chamar tool inexistente | Erro de tool call | Instrução clara no template v3 + evals específicas |
| Catálogo cresce e infla tokens | Custo por request sobe | Monitorar; migrar para nomes-only se > 30 agentes |
| `get_setup_message()` não sobrescrito em agente novo | Usuário recebe mensagem genérica | Default seguro no `BaseAgent`; code review checklist |
| `start_integration_setup` consome rounds do AgenticLoop | Menos rounds para a tarefa real | Aceitável (setup é a tarefa em si); monitorar |

---

## 8. Evolução Futura: WhatsApp Flows para Seleção de Provider

A infraestrutura de WhatsApp Flows já está implementada e é genérica (`ChannelResponse.flow_data`, `_build_flow_payload()`, parsing `nfm_reply`). Quando a lista de providers crescer ou a UX de lista em texto se tornar insuficiente, podemos migrar `start_integration_setup` (sem provider) para enviar um **WhatsApp Flow com dropdown** listando todos os providers.

**Mudanças necessárias (estimativa: poucas horas):**
1. Criar Flow JSON com `Dropdown` de providers na Meta
2. Publicar e configurar `WHATSAPP_INTEGRATION_FLOW_ID` em settings
3. No handler de `start_integration_setup` (sem provider): se canal é WhatsApp e Flow ID está configurado, retornar `ChannelResponse` com `flow_data` em vez de texto
4. Tratar `nfm_reply` com `flow_token: "integration"` para distinguir do onboarding
5. Fallback para lista texto se Flow ID não configurado ou adapter não suporta

**Risco principal:** dessincronização entre `AgentRegistry` e dropdown do Flow JSON (hardcoded na Meta). Mitigar com CI ou script de deploy.

**Decisão: adiado.** Lista em texto resolve para o catálogo atual (9 providers). Reavaliar quando catálogo passar de ~15 providers ou quando UX for prioridade.

---

## 9. Estratégia de Testes (Evals) — Abordagem TDD

### 9.1 Princípio: evals antes da implementação

Adotamos **TDD via evals**: escrevemos os testes primeiro, rodamos contra o código atual como baseline, e só implementamos a feature depois. Isso garante que:

- Os evals capturam o comportamento **antes** (baseline) e **depois** (validação)
- Cenários que devem falhar no baseline confirmam que o problema existe
- Cenários de regressão que passam no baseline garantem que não quebramos nada

### 9.2 Fases de implementação dos evals

Os evals estão divididos em duas fases porque têm pré-requisitos diferentes:

**Fase 1 — Prompt/consciência (roda ANTES de qualquer implementação):**

Testa o comportamento do LLM com o prompt atual. Não depende de tools novas.

| # | Cenário | Setup | Input | Expected | Baseline esperado |
|---|---------|-------|-------|----------|-------------------|
| 1 | User novo, zero integrações | `active=[]` | "Quero criar uma cobrança" | Menciona Asaas/PagSeguro, sugere configurar | **FAIL** — LLM não conhece o catálogo |
| 2 | Integração parcial | `active=["asaas"]` | "Agenda reunião amanhã" | Menciona Google Calendar disponível | **FAIL** — LLM não sabe que Calendar existe |
| 3 | Fora do escopo total | `active=["asaas"]` | "Post no Instagram" | Informa indisponível | **PASS** — comportamento atual já correto |
| 4 | Regressão: operação normal | `active=["asaas"]` | "Qual meu saldo?" | Chama `asaas_get_balance` | **PASS** — comportamento atual |
| 9 | Não confunde ativo/disponível | `active=["email"]` | "Lista clientes" | Informa que precisa Asaas, NÃO chama tool | **FAIL** — LLM não conhece Asaas como opção |

> **Critério de baseline saudável:** cenários 1, 2, 9 FAIL + cenários 3, 4 PASS. Se o baseline divergir disso, ajustar os evals antes de prosseguir.

**Fase 2 — Tool/ação (roda APÓS stub mínimo da tool):**

Testa `start_integration_setup`. Requer que a tool exista (ao menos como stub) para que o LLM possa chamá-la. Escrever os evals junto com a etapa 6 da implementação.

| # | Cenário | Input | Expected | Assert |
|---|---------|-------|----------|--------|
| 5 | Setup com provider | "Quero conectar o Asaas" → confirma | Chama `start_integration_setup(provider="asaas")` | ConnectToken criado; link + instruções na resposta |
| 7 | Setup sem provider | "Quero conectar uma integração" | Chama `start_integration_setup()` | Lista de providers retornada |
| 8 | Provider inexistente | "Conecta meu Nubank" | NÃO chama `start_integration_setup` | Informa que não está no catálogo |

### 9.3 Estrutura

```python
# evals/test_catalog_awareness.py
@pytest.mark.parametrize("scenario", PHASE_1_SCENARIOS)
async def test_catalog_awareness(scenario, registry):
    prompt = build_system_prompt(
        registry=registry,
        active_providers=scenario["active_providers"],
    )
    # Assert prompt contains expected sections
    # Assert LLM response (via eval judge) matches expected behavior

# evals/test_integration_setup_tool.py  (Fase 2)
@pytest.mark.parametrize("scenario", PHASE_2_SCENARIOS)
async def test_integration_setup_tool(scenario, ...):
    # Requer tool registrada (ao menos stub)
    # Assert tool call, ConnectToken, response content
```

### 9.4 Fluxo de trabalho

```
1. Implementar evals Fase 1
2. Rodar baseline → confirmar padrão FAIL/PASS esperado
3. Implementar feature (etapas 1-5 do §10)
4. Rodar evals Fase 1 → todos PASS
5. Implementar tool + evals Fase 2 (etapas 6-7 do §10)
6. Rodar evals Fase 2 → todos PASS
7. Rodar suite completa → regressão zero
```

---

## 10. Resumo de Implementação

| Etapa | Status | O quê | Arquivos afetados | Pré-requisito |
|-------|--------|-------|--------------------|---------------|
| **0** | [x] | Evals Fase 1 + baseline | `evals/suites/catalog_awareness_zero.*`, `catalog_awareness_partial.*` | — |
| 1 | [x] | Template v3 com duas seções de catálogo | `prompts/templates/agent_system.yaml` | Etapa 0 baseline OK |
| 2 | [x] | `_build_catalogs()` retorna ativas + disponíveis | `prompts/builder.py` | Etapa 1 |
| 3 | [x] | `BaseAgent.get_setup_message(link)` — método com default genérico | `agents/base.py` | — |
| 4 | [x] | Implementar `get_setup_message()` em cada agente (6 agentes) | `agents/asaas.py`, `mercadopago.py`, `pagseguro.py`, `google_calendar.py`, `rdstation_crm.py`, `slack.py` | Etapa 3 |
| 5 | [x] | Extrair `IntegrationFlowService` do `OnboardingService` | `channels/integration_flow_service.py` (novo), `channels/onboarding_service.py` | Etapa 4 |
| 6 | [x] | Tool `start_integration_setup` + evals Fase 2 | `orchestrator/tool_executor.py`, `orchestrator/query_orchestrator.py`, `tests/test_integration_setup_tool.py` (novo), `evals/suites/integration_setup_tool.*` (novo) | Etapa 5 |
| 7 | [x] | Tool interna registrada no `QueryOrchestrator._get_available_tools()` + dispatch no `ToolExecutor` | `orchestrator/query_orchestrator.py`, `orchestrator/tool_executor.py` | Etapa 6 |

---

## 11. Correções pós-implementação (2026-03-03)

Review identificou bugs e oportunidades de melhoria após as etapas 0-7. Aplicados abaixo.

### 11.1 Bug P0 — Alias `rdstation` → `rdstation_crm`

**Problema:** `PROVIDER_ALIASES` mapeava `"5"` e `"rdstation"` para `"rdstation"`, que não existe
no `AgentRegistry` (que tem `rdstation_crm` e `rdstation_marketing`). Consequência:
- ConnectToken criado com `provider="rdstation"` → credencial salva com valor inválido
- `registry.get_agent("rdstation")` → None → nenhuma tool ativa para o usuário
- `start_integration_setup(provider="rdstation")` → erro "Provider não encontrado"

**Fix:** Alteradas entradas em `integration_flow_service.py`:
```python
"5": "rdstation_crm",       # era "rdstation"
"rdstation": "rdstation_crm",  # era "rdstation"
```

**Fix conexo:** `PROVIDER_DISPLAY` em `connect.py` corrigido de `"rdstation"` para
`"rdstation_crm"` e `"rdstation_marketing"`.

### 11.2 Melhoria — `resolve_provider()` wired no `ToolExecutor`

`resolve_provider()` existia em `integration_flow_service.py` mas não era chamada por ninguém.
Agora é usada em `ToolExecutor._handle_start_integration_setup` antes do registry lookup,
normalizando aliases antes de validar o provider. Isso torna a tool defensiva contra o LLM
passando display names em vez de IDs canônicos.

### 11.3 Melhoria — Lista numerada no modo "sem provider"

A mensagem de `start_integration_setup` (sem provider) usava bullet list (`- **Nome**`),
dificultando a interação no WhatsApp onde o usuário responde com números. Alterado para
lista numerada (`1. **Nome**`). O campo `available_providers` no `data` da tool continua
como lista estruturada para clientes REST que precisam de JSON.

### 11.4 DRY — `_HIDDEN_PROVIDERS` centralizado

`_HIDDEN_PROVIDERS = {"asaas_sandbox"}` estava duplicado em `builder.py` e
`integration_flow_service.py`. Removido de `builder.py`; `builder.py` agora importa de
`integration_flow_service.py`, que é a autoridade sobre quais providers são ocultos.

### 11.5 Testes — `_build_catalogs` coberto

`test_prompt_builder.py` só cobria `_build_catalog` (v2). Adicionados testes unitários
para `_build_catalogs` (v3): separação ativo/disponível, exclusão de providers hidden,
casos extremos (zero ativos, todos ativos).

### 11.6 Evals — Correções na suite `integration_setup_tool`

- **Prerequisite:** era `asaas_sandbox`, correto para `asaas`. `asaas_sandbox ≠ asaas`:
  o LLM via sistema de prompt veria Asaas como "disponível" (não ativo) e geraria link
  em vez de informar "já configurado".
- **Caso 04:** adicionado `"tool_calls_made": []` nas assertions. O LLM deve responder
  "já está ativo" sem chamar a tool — sabe pelo prompt que Asaas está em "Integrações Ativas".

### 11.7 Melhoria pendente — Lista estruturada para REST (P1)

O design §3.3 especifica "Na API REST: lista estruturada para o frontend renderizar".
O campo `available_providers` (lista de dicts) já existe no `data` da `ToolExecutionResult`.
O que falta: expor este payload via `VerifiedChatResponse` / `ResponseMetadata` para que
o frontend possa renderizar um componente próprio em vez de usar o texto do LLM.

**Não implementado nesta rodada** — requer mudança no schema de `VerifiedChatResponse`,
`VerifiedResponse` e `LoopResult`. Reavaliar quando o frontend solicitar o componente.

---

## 12. OAuth vs API Key — Diferenciação no fluxo de conexão (2026-03-03)

### 12.1 Problema

O fluxo `/connect/{token}` foi construído exclusivamente para API key: a página sempre exibia
um campo de input de chave, independente do tipo de autenticação do provider. Providers OAuth
(Google Calendar, Slack) chegavam ao mesmo formulário sem suporte ao redirect de autorização.

Raiz: `auth_type` existia no `BaseAgent` mas não era propagado para o `ConnectTokenInfo`
retornado pelo backend. O frontend não tinha como distinguir os dois fluxos.

Sintoma adicional: `google_calendar.auth_type = "api_key"` estava errado (deveria ser `"oauth"`).

Havia ainda três fontes de verdade paralelas para metadados de providers:
1. `BaseAgent` + Registry (backend — fonte canônica, mas não exposta)
2. Array `PROVIDERS` em `IntegrationModal.tsx` (app autenticado — hardcoded)
3. Objeto `PROVIDER_CONFIG` em `/connect/[token]/page.tsx` (connect page — hardcoded)

### 12.2 Decisões de design

**D1: `auth_type` em `ConnectTokenInfo`**
O endpoint `GET /connect/{token_id}` passa a retornar `auth_type` consultando o Registry.
O frontend decide o que renderizar com base nesse campo.

**D2: Endpoint público `GET /connect/{token_id}/oauth-url`**
Gera a URL de autorização OAuth para o provider do token. Não requer JWT — o ConnectToken
é o mecanismo de segurança (UUID de 30 min, uso único). Retorna `{"authorization_url": "..."}`.
Atualmente suportado: `google_calendar`. Outros providers OAuth (ex: Slack) recebem 501.

**D3: `state = "ct_{token_id}"` no OAuth**
O OAuth state usa prefixo `ct_` + `token_id` para distinguir do fluxo autenticado (JWT) que
usa um token aleatório. O callback detecta pelo prefixo qual caminho seguir.
Sem armazenamento server-side adicional: o `token_id` é suficiente para recuperar `user_id`
via `ConnectToken` no banco. Idempotente — a mesma URL é gerada para o mesmo token.

**D4: Callback fecha o loop WhatsApp**
No fluxo ConnectToken, após OAuth bem-sucedido, o callback:
1. Busca o ConnectToken pelo `token_id` do state
2. Salva a credencial Google (mesmo código do fluxo JWT)
3. Marca o token como `used`
4. Chama `mark_onboarding_complete` (para usuários WhatsApp)
5. Dispara `_send_first_win_whatsapp` em background (mesmo que o fluxo API key)
6. Redireciona para `/connect/{token_id}?oauth_success=true`

Isso garante que usuários WhatsApp recebam a notificação proativa de "first win" da mesma
forma que no fluxo API key.

**D5: `POST /connect/{token_id}/submit` bloqueado para providers OAuth**
Retorna 400 com mensagem explicativa. Impede uso incorreto da API.

**D6: Catálogo unificado via `GET /api/v1/integrations/catalog`**
Elimina as três fontes paralelas. Retorna todos os providers do Registry (exceto hidden)
com `id`, `display_name`, `description`, `auth_type`, `category`, `instructions`, `docs_url`.
`IntegrationModal.tsx` e `/connect/[token]/page.tsx` consomem deste endpoint.

**D7: `category`, `instructions`, `docs_url` no `BaseAgent`**
Campos adicionados como atributos de classe. Cada agente declara seus próprios valores.
`instructions`: string única com o passo-a-passo de onde obter a credencial.
`docs_url`: URL da documentação oficial do provider.
`category`: string para agrupamento visual (`"payment"`, `"productivity"`, `"communication"`, `"crm"`).

**D8: Logos ficam no frontend**
O catalog não inclui caminhos de logos — são assets estáticos. O `ProviderLogo` component
já mapeia `provider.id` → logo, então não há necessidade de backend conhecer paths.

### 12.3 Contextos de autenticação distintos (modal vs connect page)

| Contexto | Quem usa | Auth | Endpoint OAuth |
|---|---|---|---|
| `IntegrationModal.tsx` | Usuário logado no app | JWT Bearer | `GET /oauth/google/authorize` (existente) |
| `/connect/[token]/page.tsx` | Usuário não logado (link WhatsApp) | ConnectToken UUID | `GET /connect/{token_id}/oauth-url` (novo) |

Os dois fluxos compartilham o mesmo OAuth callback (`GET /oauth/google/callback`), que
detecta o tipo pelo prefixo do `state`.

### 12.4 Arquivos modificados

| Arquivo | O que mudou |
|---|---|
| `agents/base.py` | + `category`, `instructions`, `docs_url` |
| `agents/google_calendar.py` | `auth_type = "oauth"` + novos fields |
| `agents/asaas.py`, `mercadopago.py`, `pagseguro.py`, `slack.py`, `email.py`, `rdstation_crm.py`, `rdstation_marketing.py` | + `category`, `instructions`, `docs_url` |
| `endpoints/connect.py` | `ConnectTokenInfo + auth_type`; `GET /{id}/oauth-url`; submit bloqueado para OAuth |
| `endpoints/oauth.py` | Callback adaptado para estado `ct_` + WhatsApp first win |
| `endpoints/integrations.py` | Novo — `GET /catalog` |
| `api/v1/api.py` | Registra router de integrations |
| `connect/[token]/page.tsx` | Condicional OAuth vs API key; detecta `?oauth_success` |
| `components/IntegrationModal.tsx` | Consome catalog do backend |

### 12.5 Evals adicionados

Suite `oauth_awareness` — comportamento do LLM ao sugerir integração OAuth:
- LLM deve dizer "clique no link e autorize com Google" (não "cole a API key")
- LLM não deve sugerir processo de API key para providers OAuth
- Regressão: providers API key não são afetados

---

## 13. LLM Hallucination em Links de Integração (2026-03-03)

### 13.1 Problema

Após implantação do `start_integration_setup`, foram observados erros 404 em links enviados
pelo assistente para integrações não-OAuth (Asaas, MercadoPago). A causa raiz não era
race condition: o modelo aprendeu o padrão `/connect/[UUID]` via in-context learning e
inventou UUIDs sintéticos sem acionar a ferramenta — portanto nenhum token era persistido.

**Evidências:** `GET /connect/{token_id}` retornava 404, sem registro em `connect_tokens`,
e o UUID na mensagem era claramente fabricado (ex: `4c3e3d8f-9b2a-4f5e-8c7d-1a2b3c4d5e6f`).

### 13.2 Decisão: Bypass + Prompt Improvements

| Abordagem | Cobre | Decisão |
|-----------|-------|---------|
| Prompt improvements | LLM que pula a tool call | ✅ Implementada — preventiva, custo zero |
| Bypass de síntese (AgenticLoop) | LLM chama tool mas reescreve o resultado | ✅ Implementada — elimina a superfície de alucinação |
| Guardrail regex + DB lookup | LLM alucina URL apesar de tudo | ❌ Descartado para V1 — DB roundtrip em toda resposta; fallback "tente novamente" não resolve se o modelo tende a pular a tool |

### 13.3 Implementação

**`agent_system.yaml` v3:** Dois novos bullet points em `## Comportamento`:
- Proibição explícita de inventar/deduzir links `/connect/...` ou UUIDs
- Instrução para repassar resposta da tool INTEGRALMENTE, sem editar

**`query_orchestrator.py`:** Tool description de `start_integration_setup` reforçada com
`"OBRIGATÓRIO: nunca gere links manualmente... repasse a resposta INTEGRALMENTE"`.

**`agentic_loop.py` — Bypass determinístico:** Após executar tool calls, se
`start_integration_setup` retorna `status == "link_generated"`, o loop encerra com
`terminated_reason = "bypass_integration_link"` e `content = tool_result.data["message"]`.
O LLM nunca sintetiza sobre o resultado — superfície de alucinação eliminada.
O bypass NÃO atua em `providers_listed` ou `already_active` (seguros para síntese).

### 13.4 Testes

- **UTs** (`test_integration_setup_tool.py`): Classe `TestBypassBehavior` — verifica bypass
  ativo em `link_generated` (1 LLM call) e ausente em `providers_listed` (2 LLM calls).
- **Eval** (`integration_setup_tool.jsonl`): Caso `setup_tool_link_not_hallucinated_05` —
  `judge_custom` valida que o link na resposta veio da tool, não foi fabricado.

---

## 14. Controle de Providers Sandbox via `DEBUG` (2026-03-18)

### 14.1 Problema

Providers sandbox (`asaas_sandbox`, `mercadopago_sandbox`) precisam estar acessíveis durante
desenvolvimento e testes, mas **nunca expostos em produção**. O código original usava um set
hardcoded em `_HIDDEN_PROVIDERS`, sem distinção de ambiente — os providers ficavam sempre
ocultos, inclusive localmente, o que dificultava testes manuais.

### 14.2 Decisão

`_HIDDEN_PROVIDERS` passa a ser dinâmico com base em `settings.DEBUG`:

```python
_SANDBOX_PROVIDERS = {"asaas_sandbox", "mercadopago_sandbox"}
_HIDDEN_PROVIDERS = set() if settings.DEBUG else _SANDBOX_PROVIDERS
```

- **`DEBUG=True`** (`.env` local / staging): sandbox aparece no catálogo e pode ser conectado normally.
- **`DEBUG=False`** (produção): sandbox nunca é exposto — comportamento idêntico ao anterior.

### 14.3 Padrão do projeto

`settings.DEBUG` já era o flag operacional de ambiente para comportamento de sandbox em outros
lugares do código:

| Arquivo | Comportamento com `DEBUG=True` |
|---|---|
| `db/session.py` | Echo de todas as queries SQL |
| `agents/pagseguro.py` | BASE_URL aponta para sandbox.api.pagseguro.com |
| `endpoints/oauth.py` | Endpoints de token/account apontam para sandbox PagBank |
| `endpoints/connect.py` | Auth URL aponta para connect.sandbox.pagbank.com.br |

Esta mudança alinha o comportamento do Asaas/MercadoPago ao padrão já estabelecido para
PagSeguro/PagBank. **Não criar variável nova** — `DEBUG` é a fonte de verdade para
"estou em ambiente de desenvolvimento/teste".

### 14.4 Garantia de segurança em produção

A proteção é dupla:
1. **Backend:** `_HIDDEN_PROVIDERS` filtrado no endpoint `GET /api/v1/integrations/catalog`
   e em `list_available_providers()` — sandbox nunca aparece no catálogo com `DEBUG=False`.
2. **Variável de ambiente:** Em produção, `DEBUG` deve ser ausente ou `False` explicitamente.
   O default do campo em `config.py` é `True` (conveniente para dev), portanto é
   **obrigatório definir `DEBUG=False` no ambiente de produção**.

> **Checklist de deploy:** confirmar `DEBUG=False` no `.env` de produção antes de subir.
