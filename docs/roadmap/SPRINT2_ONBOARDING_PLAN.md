# Sprint 2 — WOW Owner Onboarding Redesign

**Branch:** `sprint-2/owner-onboarding-redesign`
**Data:** Fevereiro 2026
**Status:** 📋 Planejamento

---

## 1. Diagnóstico — O que está errado hoje

### 1.1 Bug Crítico: Credenciais do usuário errado

O `ConversationManager` foi projetado para o canal B2B (atendimento ao cliente do cliente). Sua resolução de usuário usa:

```python
workspace_user = self._get_workspace_user(channel.workspace_id)
```

Para o **canal do dono** (Channel ID 4, `workspace_id` = workspace do StackPilot admin):
- `_get_workspace_user(admin_workspace_id)` retorna o **admin do StackPilot**, não o SME owner
- O `QueryOrchestrator` busca credenciais por `user.id` — logo, encontra credenciais do admin, não do empresário
- **Resultado:** qualquer consulta pós-onboarding falha silenciosamente ou retorna dados errados

### 1.2 Confusão Conceitual

| Conceito | Canal B2B (correto ✅) | Canal Owner (incorreto ❌) |
|----------|----------------------|--------------------------|
| `channel.workspace_id` | Workspace do cliente | Workspace do StackPilot (admin) |
| `_get_workspace_user()` | Owner do cliente (com credenciais dele) | Admin do StackPilot (sem credenciais do empresário) |
| `Contact` | Cliente do cliente | Empresário (confundido com "cliente") |
| Integrações | Restringidas às do workspace | Deveriam ser todas as 9 |

### 1.3 Onboarding sem WOW

O fluxo atual termina com:
> _"Me avise quando concluir! 😊"_

O usuário conecta via web, volta pro WhatsApp, manda "ok" — e o bot pergunta de novo "token já enviado?". Não há recompensa imediata pela ação.

---

## 2. Arquitetura Proposta

### 2.1 Separação via `is_owner_channel`

Adicionar um flag `is_owner_channel: bool` ao modelo `Channel`. Isso permite roteamento explícito no webhook sem lógica ambígua.

```
Webhook chega em /webhooks/channel/{channel_id}
           │
           ▼
  channel.is_owner_channel?
     │               │
    SIM             NÃO
     │               │
     ▼               ▼
OwnerBotHandler  ConversationManager
(novo módulo)    (B2B — inalterado)
```

### 2.2 Novo `app/channels/owner/owner_handler.py`

Responsabilidades:
1. **Onboarding**: guiar o SME owner pelo cadastro (delegar ao `OnboardingService`)
2. **Resolução correta de usuário**: usar `contact.user_id` (não `channel.workspace_id`) para buscar credenciais
3. **Todas as integrações**: sem restrição de workspace B2B
4. **Typing indicator + emoji reaction**: mesma experiência do ConversationManager

### 2.3 ConversationManager (B2B) — inalterado

O `ConversationManager` continua como está. Nenhuma lógica B2B é tocada. A separação é cirúrgica.

---

## 3. WOW Onboarding Flow

### 3.1 Mensagens Redesenhadas

**ANTES** (atual):
```
"👋 Olá! Sou o StackPilot, seu assistente financeiro via WhatsApp.
Para começar, preciso configurar sua conta.
Qual o seu nome completo?"
```

**DEPOIS** (proposto):
```
"👋 Olá! Sou o *StackPilot*, seu copiloto de negócios.

Consulte financeiro, agenda e CRM direto aqui no WhatsApp —
sem abrir nenhum app, sem dashboard.

Como posso te chamar?"
```

### 3.2 Menu com Botões Interativos

Ao invés de "Responda com 1, 2 ou 3", usar `ChannelResponse.buttons` (suporte já existe no MetaCloudAPIAdapter):

```
[Asaas]  [MercadoPago]  [Google]
```

Com texto adicional para integrações extras (PagSeguro, RD Station, Slack, etc.).

### 3.3 WOW Moment — Notificação Proativa

Hoje o fluxo é:
```
User conecta via web → volta pro WhatsApp → manda "ok" → bot detecta
```

Com o WOW moment:
```
User conecta via web → connect.py dispara notificação async
  → Busca dados reais do provider imediatamente
  → Envia proativamente no WhatsApp:

"✅ *Asaas conectado!*

Vi aqui seus dados de hoje 👇

💰 Saldo disponível: *R$ 12.347,80*
📬 Cobranças vencidas: *3 (R$ 890,00)*
👥 Clientes ativos: *47*

Agora pergunte o que quiser:
• _Quem não pagou esse mês?_
• _Qual meu faturamento da semana?_"
```

**Implementação técnica:**
- `connect.py` → após salvar credencial, dispara `asyncio.create_task(_send_first_win_notification(user_id, provider, db))`
- `_send_first_win_notification` busca o `whatsapp_phone` do user, acha o owner channel, chama o orchestrator com query de resumo, envia via adapter

---

## 4. Plano de Implementação — Arquivos e Mudanças

### Passo 1 — Migration: `is_owner_channel` no Channel

**Arquivo:** `backend/alembic/versions/xxx_add_owner_channel_flag.py`
**Mudança:** Adiciona coluna `is_owner_channel BOOLEAN DEFAULT FALSE` na tabela `channels`
**Data migration:** `UPDATE channels SET is_owner_channel = TRUE WHERE id = 4`

### Passo 2 — Model: `Channel.is_owner_channel`

**Arquivo:** `backend/app/models/channel.py`
**Mudança:** Adicionar `is_owner_channel = Column(Boolean, default=False)` após `is_active`

### Passo 3 — Novo módulo `app/channels/owner/`

**Arquivo:** `backend/app/channels/owner/__init__.py` (vazio)

**Arquivo:** `backend/app/channels/owner/owner_handler.py`
Classe `OwnerBotHandler` com método:
```python
async def process_message(
    self,
    channel: Channel,
    adapter: BaseChannelAdapter,
    message: ChannelMessage
) -> Optional[ChannelResponse]:
```
Responsabilidades:
- Typing indicator + emoji reaction
- Onboarding check → delegar ao `OnboardingService`
- Resolve user via `contact.user_id` (não `channel.workspace_id`)
- Chama `QueryOrchestrator` com o user correto
- Salva histórico

### Passo 4 — Webhook routing

**Arquivo:** `backend/app/api/v1/endpoints/webhooks.py`
**Mudança:** Em `process_webhook_message()`, checar `channel.is_owner_channel`:
```python
if channel.is_owner_channel:
    handler = OwnerBotHandler(db)
    response = await handler.process_message(channel, adapter, message)
else:
    manager = ConversationManager(db)
    response = await manager.process_inbound_message(channel, adapter, message)
```

### Passo 5 — Redesign do OnboardingService

**Arquivo:** `backend/app/channels/onboarding_service.py`
**Mudanças:**
- Reescrever mensagens: mais personalidade, mais engajamento
- Menu com botões WhatsApp interativos (`ChannelResponse.buttons`)
- Expor todas as integrações disponíveis (não só Asaas + Google Calendar)
- Adicionar estado `CHOOSING_INTEGRATION` para fluxo mais rico

### Passo 6 — Proactive First-Win notification

**Arquivo:** `backend/app/api/v1/endpoints/connect.py`
**Mudança:** Após `db.commit()` em `submit_api_key`, disparar tarefa background:
```python
background_tasks.add_task(
    _send_first_win_whatsapp,
    user_id=token.user_id,
    provider=token.provider
)
```

**Nova função** `_send_first_win_whatsapp(user_id, provider)`:
1. Busca `user.whatsapp_phone`
2. Busca Channel com `is_owner_channel=True`
3. Instantia adapter
4. Chama orchestrator: query contextual por provider (ex: "Mostre saldo e resumo financeiro de hoje")
5. Formata resultado + mensagem de boas-vindas
6. `adapter.send_message(to=whatsapp_phone, response=...)`

### Passo 7 — Documentação

**`docs/architecture/backend_flow.md`** — Adicionar seção "Owner Bot Flow" ao lado do B2B flow
**`docs/roadmap/WAVE1_EXECUTION_PLAN.md`** — Atualizar status do Sprint 3
**`CLAUDE.md`** — Atualizar regra de resolução de usuário (owner vs B2B)

---

## 5. Integrations Menu — Todas as 9

O menu de onboarding deve mostrar todas as integrações disponíveis, não apenas 2:

| # | Integração | Tipo | Método de conexão |
|---|-----------|------|-------------------|
| 1 | Asaas | Gateway de pagamento | API Key (link seguro) |
| 2 | MercadoPago | Gateway de pagamento | API Key (link seguro) |
| 3 | PagSeguro | Gateway de pagamento | API Key (link seguro) |
| 4 | Google Calendar | Agenda | OAuth (link seguro) |
| 5 | RD Station CRM | CRM | API Key (link seguro) |
| 6 | Slack | Comunicação | OAuth (link seguro) |
| 7-9 | Outros | — | Configurar depois |

**UX:** Mostrar os 3 mais relevantes como botões interativos, o resto como opções de texto.

---

## 6. O que NÃO muda

- `ConversationManager` — inalterado (B2B customer service)
- `QueryOrchestrator`, `AgenticLoop`, `ToolExecutor` — inalterados
- Todos os 9 agents — inalterados
- Modelo `Contact`, `Conversation`, `ConversationMessage` — inalterados
- Webhook URL — inalterada (mesmo `/webhooks/channel/{channel_id}`)
- `MetaCloudAPIAdapter` — inalterado

---

## 7. Testes

**Novos testes unitários:**
- `test_owner_handler.py` — testa OwnerBotHandler isolado
- `test_onboarding_service.py` — atualizar para novo fluxo de mensagens

**Testes end-to-end (manuais):**
- Onboarding completo via WhatsApp (número novo)
- Consulta pós-onboarding com Asaas conectado
- Notificação proativa após connect

---

## 8. Escopo desta Sprint

### IN SCOPE ✅
- Arquitetura limpa: owner handler separado do B2B
- Correção do bug de credenciais (usuário errado)
- Redesign das mensagens de onboarding
- Menu com botões interativos
- Todas as integrações no menu
- Notificação proativa pós-connect ("first win")

### OUT OF SCOPE ❌ (Wave 2)
- Alertas proativos periódicos ("Resumo do dia")
- Canal B2B redesign
- Múltiplos números por workspace
- Dashboard web de onboarding

---

## 9. Fluxo Completo — Do "Oi" ao WOW

```
Empresário manda "Oi" → Webhook → OwnerBotHandler

Bot: "👋 Olá! Sou o *StackPilot*, seu copiloto de negócios.
     Consulte financeiro, agenda e CRM direto aqui — sem abrir apps.
     Como posso te chamar?"

Empresário: "João Silva"

Bot: "Prazer, João! 🤝
     Qual seu *e-mail*? Vou criar sua conta agora:"

Empresário: "joao@empresa.com"

Bot: "✅ Conta criada!
     Se quiser, me conta o nome da sua empresa:
     (ou mande *pular*)"

Empresário: "Empresa XYZ Ltda"

Bot: "Ótimo, João! Agora a parte boa. 🚀
     Qual ferramenta você quer conectar primeiro?"
     [Asaas] [MercadoPago] [Google Calendar]
     "Ou envie: _pagseguro_, _rdstation_, _slack_, _depois_"

Empresário: [clica em Asaas]

Bot: "Para conectar o *Asaas*, acesse:
     🔗 https://app.stackpilot-ai.com/connect/abc123def
     _(Link seguro, válido por 30 min)_
     📋 Como pegar sua API Key:
     1. Entre em app.asaas.com
     2. Configurações → Integrações → API Key
     3. Copie e cole no link acima"

[Empresário acessa o link e cola a key]

Bot (imediato, proativo): "✅ *Asaas conectado!*

     Vi seus dados aqui 👇

     💰 Saldo disponível: *R$ 12.347,80*
     📬 Cobranças vencidas: *3 (total R$ 890,00)*
     👥 Clientes ativos: *47*

     Agora é só perguntar:
     • _Quem não pagou esse mês?_
     • _Qual meu faturamento desta semana?_
     • _Me lista as cobranças vencidas_ 🚀"
```

**Esse é o WOW moment.** Dados reais, na hora, sem o usuário pedir.
