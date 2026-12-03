---
title: "StackPilot — Plano de Execução Wave 1"
subtitle: "Consultor Financeiro no WhatsApp para PMEs"
date: "Fevereiro 2026"
geometry: margin=2.5cm
fontsize: 11pt
colorlinks: true
linkcolor: blue
toc: true
toc-depth: 3
header-includes:
  - \usepackage{fancyhdr}
  - \pagestyle{fancy}
  - \fancyhead[L]{StackPilot — Wave 1}
  - \fancyhead[R]{\thepage}
  - \fancyfoot[C]{}
  - \usepackage{xcolor}
  - \definecolor{green}{HTML}{22C55E}
  - \definecolor{yellow}{HTML}{EAB308}
  - \definecolor{red}{HTML}{EF4444}
---

\newpage

# Contexto Estrategico

## O problema

Donos de PMEs brasileiras usam dezenas de ferramentas no dia a dia (gateways de pagamento, CRM, agenda, e-mail) mas nenhuma conversa entre si. O empresario perde tempo alternando entre dashboards, consolidando dados manualmente, e sem visibilidade em tempo real do que acontece no negocio.

## A oportunidade

O StackPilot ja possui integracoes funcionais com **Asaas, MercadoPago, PagSeguro, RD Station, Google Calendar, Email e Slack**. O motor de AI (Claude/GPT-4) ja sabe interpretar perguntas em portugues e chamar essas APIs. O que falta e **colocar na mao do empresario de um jeito que ele use todo dia**.

## Por que WhatsApp como canal principal

- **Zero friccao**: O empresario ja esta no WhatsApp o dia inteiro. Nao precisa baixar app, criar conta em nova plataforma, nem aprender interface nova.
- **Alta frequencia de uso**: Se ele consegue consultar pelo WhatsApp, usa varias vezes ao dia. Uso diario cria habito. Habito cria retencao.
- **Diferenciacao**: Concorrentes oferecem dashboards web. Nos oferecemos respostas onde o empresario ja esta.

## Por que "Consultor Financeiro" como primeira feature

Analisamos todas as integracoes ja construidas e o perfil do publico-alvo. A consulta financeira vence por tres motivos:

1. **Dor diaria e universal** -- Todo dono de PME checa "quanto entrou hoje?", "quem nao pagou?", "qual meu saldo?" varias vezes por dia. E a pergunta mais frequente e mais urgente.
2. **Codigo 80% pronto** -- Os agents do Asaas, MercadoPago e PagSeguro ja executam essas consultas. O canal WhatsApp esta parcialmente construido. E questao de conectar as pecas.
3. **Valor tangivel imediato** -- Em vez de abrir o app do gateway, logar, navegar... o empresario manda "quanto recebi hoje?" e recebe a resposta em segundos. O "wow moment" e instantaneo.

## Por que NAO lancar o bot de atendimento (B2B2C) agora

Nas entrevistas, muitos pediram um bot de WhatsApp para atender os clientes deles. Esse e um produto poderoso e provavelmente sera o maior produto do StackPilot. Porem, lancar ele primeiro traz riscos que podem matar a validacao:

| Aspecto | Bot pro dono (B2B) | Bot pro cliente do dono (B2B2C) |
|---------|--------------------|---------------------------------|
| **Risco de erro do AI** | Baixo (erro interno, so o dono ve) | Alto (erro publico, cliente ve) |
| **Tempo pra entregar** | 2-3 semanas | 6-8 semanas |
| **Infra necessaria** | 1 numero nosso | Numero Business do empresario (setup, custo, aprovacao Meta) |
| **Complexidade tecnica** | READ-only, agents ja funcionam | Identificar cliente, permissoes, acoes seguras |
| **Posicionamento** | Claro: "consulte suas financas" | Confuso: "e um assistente pra voce ou pro seu cliente?" |

**A recomendacao e sequenciar**: lancar o bot pro dono primeiro (Wave 1), validar a qualidade do AI com baixo risco, e depois oferecer o bot de atendimento como upgrade natural (Wave 2). O dono que ja confia no StackPilot para consultar seus dados vai aceitar facilmente que seus clientes tambem usem.

## Estrategia de lancamento em ondas

A ideia central e: **lancar pequeno, medir, ajustar, expandir**.

- **Wave 1 (5 semanas)**: 20-50 empresarios que usam Asaas. Feature unica: consulta financeira via WhatsApp. Objetivo: validar se usam, se voltam, se indicam.
- **Wave 2 (apos feedback)**: Implementar o que os usuarios pediram (nao o que a gente acha legal). Expandir para 100-200 usuarios. Comecar a cobrar.
- **Wave 3+**: Escalar com base em dados. Possivelmente incluir o B2B2C, alertas proativos, ou novas integracoes.

**Sem dados da Wave 1, qualquer decisao sobre Wave 2 e aposta.** O documento a seguir detalha exatamente o que precisa ser construido, sprint por sprint, para executar a Wave 1.

\newpage

# 1. Resumo Executivo

## Objetivo

Lançar a primeira versão pública do StackPilot como um **assistente financeiro via WhatsApp** para donos de PMEs brasileiras. O empresário adiciona um número de WhatsApp e pode consultar dados do seu gateway de pagamento (Asaas, MercadoPago, PagSeguro) em linguagem natural.

## Proposta de valor em uma frase

> "Manda um WhatsApp e descobre na hora quanto entrou no seu Asaas hoje."

## Métricas de sucesso

| Métrica | Meta Wave 1 |
|---------|-------------|
| Usuários beta | 20–50 |
| Retenção D7 | > 40% |
| Mensagens/dia por usuário ativo | > 2 |
| NPS | > 30 |
| Queries não respondidas | < 25% |

## Timeline estimada

| Fase | Duração | Entrega | Status |
|------|---------|---------|--------|
| Sprint 1 — Infraestrutura | 1 semana | WhatsApp conectado + autenticação do dono | ✅ Concluído |
| Sprint 2 — Integração | 1 semana | Agents executando via WhatsApp | ✅ Concluído |
| Sprint 3 — Onboarding e polish | 1 semana | Fluxo completo, mensagens de status, erros | 🔧 Em progresso |
| Sprint 4 — Beta fechado | 2 semanas | 20–50 usuários, coleta de feedback | ⏳ Pendente |
| **Total** | **5 semanas** | **MVP WhatsApp validado** | |

\newpage

# 2. Visão Geral da Arquitetura

## Fluxo atual (Web Chat) — Funciona ✅

```
Empresário → Login (JWT) → POST /api/v1/chat/
  → QueryOrchestrator
    → LLM (Claude/GPT-4) decide quais agents chamar
    → Agent (ex: Asaas) executa ação via API
    → LLM formata resposta em português
  → HTTP 200 com resposta
```

## Fluxo alvo (WhatsApp) — Wave 1

```
Empresário → WhatsApp → Meta Cloud API → Webhook → StackPilot
  → Identifica dono (phone → User)
  → Envia "Analisando..." no WhatsApp
  → QueryOrchestrator (MESMO do web chat)
    → LLM decide agents
    → Agent executa
    → LLM formata
  → Envia resposta no WhatsApp
```

## Provider: Meta Cloud API ✅

Para o WhatsApp, utilizamos a **Meta Cloud API** (API oficial do WhatsApp Business):

| Vantagem | Detalhe |
|----------|---------|
| Custo | R$ 0 — mensagens de serviço (customer-initiated) são gratuitas |
| Risco de ban | Zero — API oficial |
| Infra adicional | Nenhuma — Meta hospeda a API |
| Setup | Token permanente via System User + webhook configurado |

> A decisão original de usar Evolution API (self-hosted, não-oficial) foi descartada por risco de bloqueio e custo de infra. Detalhes completos do setup em `docs/WHATSAPP_SETUP_GUIDE.md`.

## O que pode ser 100% reutilizado

| Componente | Arquivo | Status |
|------------|---------|--------|
| QueryOrchestrator | `orchestrator/query_orchestrator.py` | ✅ Funciona |
| Todos os 9 Agents | `agents/*.py` (Asaas, MercadoPago, etc.) | ✅ Funciona |
| LLM Providers | `llm/claude_provider.py`, `openai_provider.py` | ✅ Funciona |
| Agent Registry | `agents/registry.py` | ✅ Funciona |
| Encryption Service | `core/encryption.py` | ✅ Funciona |
| System Prompt (PT-BR) | `orchestrator/query_orchestrator.py` | ✅ Funciona |
| Modelo APICredential | `models/api_credential.py` | ✅ Funciona |
| Meta Cloud API Adapter | `channels/whatsapp/meta_cloud.py` | ✅ Funciona |

## O que precisa ser construído/adaptado

| Componente | Esforço | Prioridade | Status |
|------------|---------|------------|--------|
| Vinculação Owner ↔ WhatsApp | Médio | Crítico | ✅ Concluído |
| Execução real de actions no canal | Médio | Crítico | ✅ Concluído |
| Filtro de credenciais por workspace/user | Baixo | Crítico | ✅ Concluído |
| Mensagens intermediárias de status | Baixo | Importante | ✅ Concluído |
| Setup Meta Cloud API (infra) | Médio | Crítico | ✅ Concluído |
| **Fluxo de onboarding via WhatsApp** | **Médio** | **Importante** | **🔧 Próximo** |

\newpage

# 3. Gap Técnico Detalhado

## 3.1. Vinculação Owner ↔ WhatsApp — ✅ CONCLUÍDO

### O que foi implementado

**Modelo User** (`backend/app/models/user.py`):
- Campos adicionados: `whatsapp_phone` (unique, indexed), `whatsapp_verified`, `whatsapp_verified_at`

**Modelo Contact** (`backend/app/models/contact.py`):
- Campo adicionado: `user_id` (FK para User, nullable)
- Relationship configurada: `user = relationship("User", ...)` com `backref="linked_contacts"`

**Endpoint de vinculação** (`api/v1/endpoints/users.py`):
- `GET /api/v1/users/me/whatsapp-phone` — consultar número vinculado
- `POST /api/v1/users/me/whatsapp-phone` — vincular número (com validação de formato e unicidade)
- `POST /api/v1/users/me/whatsapp-phone/verify` — marcar como verificado
- `DELETE /api/v1/users/me/whatsapp-phone` — desvincular

**Resolução Contact → User** (`channels/conversation_manager.py`):
- `_get_or_create_contact()` resolve automaticamente o User pelo telefone normalizado
- Auto-verifica o WhatsApp na primeira mensagem recebida

## 3.2. Execução Real de Actions no Canal — ✅ CONCLUÍDO

### O que foi implementado

O método `_execute_action()` no `conversation_manager.py` está **completamente funcional**:
1. Verifica se contact tem user vinculado
2. Parseia provider + action do nome da tool (via `_parse_action_name()`)
3. Busca credencial do user para o provider (filtrada por `user_id`)
4. Descriptografa o token
5. Executa via agent do registry
6. Retorna resultado com tratamento de erros

## 3.3. Filtro de Credenciais por Workspace/User — ✅ CONCLUÍDO

O método `_get_available_tools()` filtra corretamente por `contact.user_id`, retornando lista vazia se não há user vinculado.

## 3.4. Mensagens Intermediárias de Status — ✅ CONCLUÍDO

O `process_webhook_message()` envia "Analisando sua pergunta..." antes de processar a mensagem.

## 3.5. Setup da Infraestrutura WhatsApp — ✅ CONCLUÍDO

Utilizamos **Meta Cloud API** (API oficial). Para detalhes completos do setup, incluindo token permanente, webhook e verificação do negócio, consultar `docs/WHATSAPP_SETUP_GUIDE.md`.

| Item | Valor |
|------|-------|
| Provider | Meta Cloud API (oficial) |
| Número do bot | `+5511999990000` |
| Phone Number ID | `YOUR_PHONE_NUMBER_ID` |
| WABA ID | `YOUR_WABA_ID` |
| Channel ID no StackPilot | 4 |
| Custo mensal | ~R$ 5 (recarga do chip TIM) |

\newpage

## 3.6. Fluxo de Onboarding via WhatsApp — 🔧 PRÓXIMO PASSO

### Objetivo

Quando um número desconhecido manda mensagem para o bot, o sistema guia o usuário por um fluxo conversacional de cadastro — sem precisar de interface web, curl, ou ajuda da equipe.

### Jornada do usuário

```
Empresário manda "Oi" para +5511999990000

Bot: "👋 Olá! Sou o StackPilot, seu assistente financeiro via WhatsApp.
      Para começar, preciso do seu nome completo:"

Empresário: "João Silva"

Bot: "Prazer, João! Preciso do seu e-mail para criar sua conta:"

Empresário: "joao@empresa.com"

Bot: "Perfeito! Sua conta foi criada ✅
      Se quiser, pode informar o nome da sua empresa (ou pule com 'próximo'):"

Empresário: "Empresa XYZ Ltda"

Bot: "Ótimo! Agora escolha o que quer conectar primeiro:
      
      1️⃣ Asaas — Consultar saldo, cobranças, clientes
      2️⃣ Google Calendar — Ver reuniões e agenda
      3️⃣ Configurar depois — Fazer isso mais tarde
      
      Responda com o número:"

Empresário: "1"

Bot: "Para conectar o Asaas, acesse o link abaixo e cole sua API Key:
      🔗 https://stackpilot-ai.com/connect/abc123def
      
      (Link válido por 30 minutos)
      
      📋 Como obter a API Key:
      1. Acesse app.asaas.com
      2. Configurações → Integrações → API
      3. Copie a chave
      4. Cole no link acima
      
      Me avise quando concluir!"

[Empresário acessa o link, cola a key → sistema valida e salva]

Bot: "✅ Asaas conectado! Encontrei sua conta: Empresa XYZ Ltda
      
      Agora você pode me perguntar:
      • Qual meu saldo?
      • Quem não pagou esse mês?
      • Quantos clientes tenho?
      
      Experimente! 🚀"
```

### Por que link seguro para API Key

Colar tokens diretamente no WhatsApp pode:
- Parecer inseguro para o usuário (mensagens ficam no histórico)
- Expor o token se o celular for perdido/acessado por terceiros
- Gerar desconfiança ("vou colar minha chave de API aqui?")

O link temporário resolve isso:
- Token digitado em HTTPS, nunca trafega pelo WhatsApp
- Link expira em 30 minutos, uso único
- Interface visual transmite profissionalismo e segurança

### Estados do onboarding

```
NOVO → AWAITING_NAME → AWAITING_EMAIL → AWAITING_COMPANY (opcional)
  → SHOWING_MENU → AWAITING_INTEGRATION → COMPLETED
```

O estado é persistido em `contact.collected_data` (campo JSON já existente), eliminando necessidade de nova migration.

### Workaround manual (beta)

Para os primeiros testers, enquanto o onboarding automático não está pronto, o fluxo manual via curl continua funcionando:

```bash
# 1. Criar conta do tester (ou via painel admin)
# 2. Vincular número
curl -X POST https://api.stackpilot-ai.com/api/v1/users/me/whatsapp-phone \
  -H "Authorization: Bearer JWT_DO_TESTER" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+55NUMERO_DO_TESTER"}'
# 3. Tester adiciona API Key via /credentials
# 4. Tester manda "oi" → pronto
```

\newpage

# 4. Plano de Sprints

## Sprint 1 — Infraestrutura (Semana 1) — ✅ CONCLUÍDO

| # | Tarefa | Status |
|---|--------|--------|
| 1.1 | Setup Meta Cloud API (token, webhook) | ✅ |
| 1.2 | Registrar número de telefone na API | ✅ |
| 1.3 | Configurar webhook Meta → StackPilot | ✅ |
| 1.4 | Migration: `whatsapp_phone` no User | ✅ |
| 1.5 | Migration: `user_id` no Contact | ✅ |
| 1.6 | Endpoint `POST /users/me/whatsapp-phone` | ✅ |
| 1.7 | Resolver Contact → User no ConversationManager | ✅ |
| 1.8 | Testar recebimento de webhook end-to-end | ✅ |

---

## Sprint 2 — Integração dos Agents (Semana 2) — ✅ CONCLUÍDO

| # | Tarefa | Status |
|---|--------|--------|
| 2.1 | Implementar `_execute_action()` real | ✅ |
| 2.2 | Implementar `_parse_action_name()` | ✅ |
| 2.3 | Corrigir `_get_available_tools()` com filtro por user | ✅ |
| 2.4 | Adicionar mensagem intermediária "Analisando..." | ✅ |
| 2.5 | Testar consultas reais via WhatsApp | ⏳ Depende do número sair de "Pending" |

---

## Sprint 3 — Onboarding e Polish (Semana 3) — 🔧 EM PROGRESSO

| # | Tarefa | Complexidade | Status |
|---|--------|-------------|--------|
| 3.1 | Fluxo de onboarding via WhatsApp | Média | 🔧 Próximo |
| 3.2 | Endpoint de link seguro para API tokens | Média | 🔧 Próximo |
| 3.3 | Página web de submissão de token | Baixa | 🔧 Próximo |
| 3.4 | Tratamento de erros amigáveis | Média | ⏳ Pendente |
| 3.5 | Rate limiting por telefone | Baixa | ⏳ Pendente |
| 3.6 | Logging de todas as queries | Baixa | ⏳ Pendente |
| 3.7 | Mensagem "Não entendi" amigável | Baixa | ⏳ Pendente |
| 3.8 | Testes end-to-end | Média | ⏳ Pendente |

---

## Sprint 4 — Beta Fechado (Semanas 4-5)

| # | Tarefa | Complexidade | Detalhes |
|---|--------|-------------|----------|
| 4.1 | Recrutar 20-50 beta testers | — | Comunidades Asaas, indicação direta, LinkedIn |
| 4.2 | Onboarding dos primeiros 10 (via WhatsApp) | — | Fluxo automático + suporte manual |
| 4.3 | Monitorar logs diariamente | — | Verificar erros, queries não respondidas |
| 4.4 | Pesquisa de feedback (D7) | — | Mensagem no WhatsApp: "O que achou?" |
| 4.5 | Calls com top 10 mais ativos (D14) | — | 15min cada, entender dores |
| 4.6 | Compilar relatório de feedback | — | Priorizar próximas features |
| 4.7 | Corrigir bugs encontrados no beta | Variável | Baseado no feedback |

### Critério de aceite

- 20+ usuários usando ativamente
- Retenção D7 > 40%
- Relatório de feedback documentado com prioridades

\newpage

# 5. Mapa de Arquivos

## Arquivos implementados (prontos) ✅

```
backend/
├── app/
│   ├── models/
│   │   ├── user.py                    ✅ whatsapp_phone, whatsapp_verified
│   │   └── contact.py                 ✅ user_id + relationship
│   ├── channels/
│   │   ├── conversation_manager.py    ✅ _execute_action(), _get_available_tools(),
│   │   │                                  resolução Contact→User, _parse_action_name()
│   │   └── whatsapp/
│   │       └── meta_cloud.py          ✅ Adapter Meta Cloud API
│   ├── api/v1/endpoints/
│   │   ├── webhooks.py                ✅ Webhook genérico + Meta verification
│   │   └── users.py                   ✅ Endpoints de vinculação WhatsApp
│   └── alembic/versions/
│       └── xxx_add_whatsapp_fields.py ✅ Migration executada
```

## Arquivos a criar/modificar (Sprint 3)

```
backend/
├── app/
│   ├── channels/
│   │   ├── onboarding_service.py      🔧 NOVO — Fluxo de onboarding conversacional
│   │   └── conversation_manager.py    🔧 EDITAR — Integrar onboarding check
│   └── api/v1/endpoints/
│       └── connect.py                 🔧 NOVO — Endpoint de link seguro para tokens
frontend/
└── src/app/connect/
    └── [token]/page.tsx               🔧 NOVO — Página de submissão de API key
```

## Arquivos que NÃO precisam mudar

```
backend/
├── app/
│   ├── orchestrator/
│   │   └── query_orchestrator.py      ✅ Reutilizar como está
│   ├── agents/                        ✅ Reutilizar como está
│   ├── llm/                           ✅ Reutilizar como está
│   └── core/
│       └── encryption.py              ✅ Reutilizar como está
```

\newpage

# 6. Riscos e Mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|-------|-------------|---------|-----------|
| Número Meta em "Pending" por muito tempo | Baixa | Alto | Acompanhar status; verificação do negócio submetida em 20/02/2026 |
| LLM demora > 10s | Alta | Médio | Mensagem intermediária já implementada; otimizar prompts; cache |
| AI dá resposta errada | Média | Alto | Limitar a READ-only na Wave 1; log tudo; review manual |
| Poucos beta testers | Média | Médio | Começar recrutamento na Semana 1; pedir indicações |
| Dono não configura API key | Alta | Médio | Link seguro simplifica; onboarding guiado via WhatsApp |
| Token colado no WhatsApp inseguro | ~~Alta~~ | ~~Alto~~ | ✅ Eliminado: link seguro via HTTPS |

\newpage

# 7. Estratégia de Feedback

## Métricas automáticas (logar desde o dia 1)

| Métrica | Como medir |
|---------|-----------|
| Mensagens/dia por usuário | COUNT de ConversationMessage por contact por dia |
| Queries não respondidas | Respostas com "não consigo" ou sem tool_call + feedback negativo |
| Latência média | Tempo entre webhook recebido e mensagem enviada |
| Taxa de erro | Respostas com `success: false` dos agents |
| Retenção D1/D7/D14 | Último dia de atividade por contact |
| Providers mais usados | COUNT de tool_calls por provider |
| Queries mais frequentes | Clustering das mensagens recebidas |

## Feedback qualitativo

| Momento | Canal | Ação |
|---------|-------|------|
| D7 | WhatsApp | Mensagem automática: "Estamos melhorando o StackPilot! O que gostou? O que faltou?" |
| D14 | Videocall | 15min com os 10 mais ativos. Ofertar R$20 iFood como agradecimento |
| D21 | WhatsApp | "Se pudesse pedir UMA coisa nova, o que seria?" |
| Contínuo | Log | Análise semanal de queries não respondidas |

## Decisão para Wave 2

Ao fim da Wave 1, compilar relatório respondendo:

1. **Os usuários voltam?** (retenção > 40% D7?)
2. **O que mais perguntam?** (top 10 queries)
3. **O que querem e não têm?** (top 5 pedidos)
4. **Pagariam?** (validar em call: "Se custasse R$29/mês, você pagaria?")
5. **Indicariam?** (NPS > 30?)

\newpage

# 8. Wave 2 — Próximos Passos (após feedback)

Com base nas entrevistas que já fizeram, os caminhos prováveis são:

## Cenário A: "Quero mais gateways"
- Habilitar MercadoPago + PagSeguro (já construídos)
- Visão consolidada: "Quanto recebi somando TODOS os gateways?"
- Público: Mesmo perfil, maior valor

## Cenário B: "Quero que meus clientes usem"
- Ativar o módulo B2B2C (bot de atendimento)
- Usar a mesma infraestrutura WhatsApp
- Número diferente: o do empresário (não o do StackPilot)
- Público: Mesmo perfil, novo use case

## Cenário C: "Quero alertas"
- Notificações proativas: "Você recebeu R$500 do João"
- Resumo matinal: "Bom dia! Ontem: R$X recebido, Y pendente"
- Público: Mesmo perfil, maior engajamento

## Cenário D: "Quero ver minha agenda/CRM"
- Habilitar Google Calendar + RD Station (já construídos)
- "Quais reuniões tenho hoje?" + "Quantos leads novos?"
- Público: Mesmo perfil, mais completo

**A Wave 1 define qual cenário priorizar. Sem dados, qualquer escolha é aposta.**

\newpage

# 9. Checklist Final

## Antes do beta

- [x] Setup Meta Cloud API (token permanente, webhook, verificação)
- [x] Número de telefone registrado e configurado
- [x] Channel criado no StackPilot (ID: 4)
- [x] Vinculação Owner ↔ WhatsApp funcionando
- [x] Agents executando via WhatsApp (Asaas)
- [x] Mensagem intermediária "Analisando..."
- [ ] Número sair de "Pending" no Meta
- [ ] Fluxo de onboarding via WhatsApp implementado
- [ ] Página de link seguro para tokens
- [ ] Todos os testes end-to-end passando
- [ ] Mensagens de erro amigáveis em todos os cenários
- [ ] Logging completo de todas as queries

## Antes de decidir a Wave 2

- [ ] Relatório de feedback compilado
- [ ] Métricas de retenção calculadas
- [ ] Top 10 queries e top 5 pedidos documentados
- [ ] Decisão de monetização (quando começar a cobrar)
- [ ] Priorização da Wave 2 baseada em dados, não em achismo
