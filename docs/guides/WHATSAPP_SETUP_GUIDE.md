# Guia de Setup — WhatsApp Business via Meta Cloud API

## Por que Meta Cloud API

| Provider | Custo mensal fixo | Custo por msg | Risco de ban | Setup |
|----------|-------------------|---------------|--------------|-------|
| **Meta Cloud API** | **R$ 0** | **R$ 0** (msgs de servico) | Zero | 1-2 dias |
| Evolution API (Baileys) | ~R$ 50 (VPS) | R$ 0 | **ALTO** | 15 minutos |
| 360dialog | ~R$ 150/mes | Meta rates | Zero | 1 semana |
| Twilio | R$ 0 fixo | R$ 0,03/msg TODAS | Zero | 1 semana |

**Por que Meta Cloud API ganha pro Wave 1:**

1. **Mensagens de servico (customer-initiated) sao GRATIS e ILIMITADAS** — como o dono inicia a conversa mandando mensagem, todas as respostas do bot dentro de 24h sao gratis. Para 50 beta testers mandando 5 msgs/dia = **custo zero**.

2. **Evolution API (Baileys) tem risco real de ban** — WhatsApp detecta e bloqueia contas usando API nao-oficial. Para uma startup que depende do WhatsApp, perder o numero e inaceitavel.

3. **Ja temos o adapter** (`meta_cloud.py`) no main, funcionando.

4. **Zero infra adicional** — Meta hospeda a API. Nao precisa de VPS extra.

---

## FASE 1 — Contas e App ✅ CONCLUIDA

### Passo 1: Criar conta no Meta Business Suite ✅

- Acessar: https://business.facebook.com
- Clicar "Criar conta"
- Preencher:
  - Nome da empresa: `StackPilot`
  - Seu nome
  - E-mail corporativo
- Confirmar e-mail

### Passo 2: Verificacao da empresa ✅ (feita na FASE 6)

Sem verificacao, ja e possivel usar a API com:
- Ate **250 conversas unicas por dia** — suficiente para o Wave 1
- Todas as funcionalidades de messaging

A verificacao foi iniciada na FASE 6 para desbloquear a publicacao do app e limites maiores. Ver detalhes no Passo 11.

### Passo 3: Criar um App no Facebook Developers ✅

- App criado: **StackPilot Bot**
- Tipo: Business
- Associado ao Business Portfolio: StackPilot

### Passo 4: Ativar WhatsApp no App ✅

**Fluxo atual do Meta (2024+)** — o produto WhatsApp nao aparece mais como "Adicionar Produto" classico. O caminho correto e:

1. No app -> **"Use cases"** no menu lateral
2. Clicar em **"Customize"** ao lado de "Connect with customers through WhatsApp"
3. Na aba **"Quickstart"** -> selecionar Business Portfolio (`StackPilot`) -> clicar **"Continue"**
4. Isso cria automaticamente uma **WhatsApp Business Account (WABA)**
5. Apos o Continue, clicar em **"API Setup"** no menu lateral para ver os IDs

---

## FASE 2 — Numero de Telefone ✅ CONCLUIDA

### Passo 5: Adicionar numero de telefone dedicado ✅

**Chip utilizado: TIM Pre-pago** (ja adquirido e registrado)

**Manutencao do chip:**
- Recarga minima: **R$ 15 a cada 90 dias** pelo app Meu TIM
- Configurar **lembrete no calendario a cada 80 dias** para nao perder o prazo
- O saldo extra nao estende o prazo — o que mantem o numero ativo e a recarga periodica

**Como foi registrado na API:**
1. Acessar **API Setup** no dashboard do app
2. Em "Step 1: Select phone numbers" -> clicar no dropdown -> **"Add phone number"**
3. Preencher **Business information:**
   - Business name: `StackPilot`
   - Business website: `https://stackpilot-ai.com`
   - Country: Brazil
4. Preencher **WA Business Profile:**
   - Display name: `StackPilot`
   - Timezone: `(GMT-03:00) America/Sao Paulo`
   - Category: `Finance and Banking`
   - Description: `Assistente financeiro inteligente para pequenos negocios via WhatsApp`
5. Em **"Add number"**: digitar o numero do chip TIM
6. Verificacao por **SMS** no chip — digitar codigo de 6 digitos

**Observacao sobre formato do numero:**
- Numero real do chip: `+55 (48) 998124578`
- Como o Meta registrou: `+55 4898124578` (sem o 9 adicional — padrao antigo de 8 digitos)
- **Usar `+5511999990000` como `identifier` no Channel** — este e o formato que vem nos webhooks

**IDs do numero registrado:**
- `Phone Number ID`: `YOUR_PHONE_NUMBER_ID`
- `WhatsApp Business Account ID`: `YOUR_WABA_ID`
- Endpoint da API de mensagens: `https://graph.facebook.com/v22.0/YOUR_PHONE_NUMBER_ID/messages`

> **Importante:** Uma vez registrado na API, o numero so funciona via API. O chip TIM so precisa ficar ativo (recarga em dia) para a operadora nao reciclar o numero.

### Passo 6: Aviso sobre metodo de pagamento ✅ (nao bloqueia)

Apos registrar o numero, o dashboard exibe:

> "Missing valid payment method — Free tier conversations can only be initiated by your customers."

**Isso nao e problema para o Wave 1.** Como os clientes sempre iniciam a conversa (customer-initiated), todas as mensagens sao gratuitas. O metodo de pagamento so seria necessario para enviar mensagens proativas (business-initiated), que nao usamos.

---

## FASE 3 — Token Permanente ✅ CONCLUIDA

### Passo 7: Criar System User e gerar token permanente ✅

O token temporario do dashboard expira em 24h. Para producao, o fluxo e:

**7.1 — Criar o System User**

1. Acessar: https://business.facebook.com/settings/system-users
2. Clicar em **"+ Add"**
3. Preencher:
   - Nome: `stackpilot-bot`
   - Funcao: **Admin**
4. Confirmar

**7.2 — Atribuir o App ao System User (passo critico)**

> **Atencao:** sem este passo, a etapa de permissoes aparece vazia ("No permissions available") e o token nao pode ser gerado.

1. Clicar no usuario `stackpilot-bot` para abrir o painel lateral
2. Na aba **"Assigned assets"**, clicar em **"Assign assets"**
3. Selecionar **"Apps"**
4. Encontrar `StackPilot Bot` e marcar **"Full control"**
5. Confirmar

**7.3 — Gerar o token**

1. Com o usuario `stackpilot-bot` selecionado, clicar em **"Generate token"**
2. **Select app:** `StackPilot Bot`
3. **Set expiration:** `Never` (token permanente)
4. **Assign permissions** — marcar:
   - `whatsapp_business_messaging`
   - `whatsapp_business_management`
5. Clicar em **"Generate token"**
6. **Copiar o token imediatamente** — aparece UMA unica vez

> **Guardar esse token com seguranca.** E ele que vai no campo `api_token` do Channel no Passo 9.

---

## FASE 4 — Webhook e Channel

### Passo 8: Criar o Channel no banco ✅ (Channel ID: 4)

> **Ordem importante:** criar o Channel primeiro para ter o `CHANNEL_ID`, depois configurar o webhook com esse ID.

**8.0 — Obter o Bearer token (JWT do StackPilot)**

O `SEU_JWT_TOKEN` abaixo e o token de autenticacao da propria API do StackPilot — nao confundir com o token do WhatsApp. Para gera-lo:

```bash
curl -X POST https://api.stackpilot-ai.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "SEU_EMAIL_ADMIN",
    "password": "SUA_SENHA"
  }'
```

Retorna:
```json
{
  "access_token": "eyJhbGci...",
  "token_type": "bearer"
}
```

Copiar o valor de `access_token` — usar como `SEU_JWT_TOKEN` nos proximos comandos.

**8.1 — Criar o Channel**

Via API (autenticado como admin):

```bash
curl -X POST https://stackpilot-ai.com/api/v1/channels/ \
  -H "Authorization: Bearer SEU_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "channel_type": "whatsapp",
    "provider": "meta_cloud",
    "name": "WhatsApp Principal",
    "identifier": "+5511999990000",
    "api_token": "TOKEN_PERMANENTE_DO_PASSO_7",
    "provider_config": {
      "phone_number_id": "YOUR_PHONE_NUMBER_ID",
      "waba_id": "YOUR_WABA_ID",
      "webhook_verify_token": "YOUR_WEBHOOK_VERIFY_TOKEN"
    }
  }'
```

Guardar o `id` retornado — sera o `CHANNEL_ID` usado na URL do webhook.

**Observacao sobre o identifier:**
O campo `identifier` deve ser `+5511999990000` (formato exato que o Meta usa nos webhooks), nao `+55119999990000`. O sistema usa esse valor para associar mensagens recebidas ao Channel correto.

### Passo 9: Configurar webhook no Meta ✅

1. No dashboard do app -> menu lateral -> **"Configuration"**
2. Preencher:
   - **Callback URL:** `https://api.stackpilot-ai.com/api/v1/webhooks/channel/4`
   - **Verify token:** `YOUR_WEBHOOK_VERIFY_TOKEN`
3. Clicar em **"Verify and save"**
   - O Meta faz uma requisicao GET para validar — endpoint implementado em `webhooks.py:171-208`
4. Apos salvar, em **"Webhook fields"**, assinar:
   - `messages` (obrigatorio)
   - `message_template_status_update` (opcional)

**Aviso sobre app nao publicado:**

Apos salvar, o Meta exibe:

> "Apps will only be able to receive test webhooks sent from the app dashboard while the app is unpublished."

Isso significa que enquanto o app estiver "Unpublished", apenas usuarios cadastrados como Developer ou Tester no app conseguem interagir com o bot. Para o Wave 1:

**Opcao 1 — Adicionar testers no app (recomendada, sem revisao, ate 25 pessoas)**
- Menu do app -> **"App roles"** -> **"Roles"** -> **"Add People"**
- Adicionar o perfil do Facebook de cada tester com o papel "Tester"
- O tester precisa aceitar o convite
- Apos aceitar, o WhatsApp pessoal do tester ja consegue interagir com o bot

**Opcao 2 — Publicar o app (para producao real, sem limite de usuarios)**
- Menu lateral -> **"Publish"**
- O Meta faz revisao (~1-7 dias)
- Necessario quando for lancamento amplo (alem dos 50 testers iniciais)

---

## FASE 5 — Teste End-to-End

### Passo 10: Validar o webhook com teste do Meta ✅

Antes de ter uma mensagem real (numero ainda em "Pending"), e possivel validar o pipeline usando os botoes de teste do dashboard:

1. No dashboard do app -> **"Configuration"** -> rolar ate "Webhook fields"
2. No campo `messages`, clicar em **"Test"**
3. O Meta envia um payload sintetico para `https://api.stackpilot-ai.com/api/v1/webhooks/channel/4`

**O que esperar nos logs:**
```
BEGIN (implicit)
SELECT channels ... WHERE channels.id = 4   ← handler principal acha o channel
ROLLBACK                                     ← normal: operacao read-only, sem escrita
POST /api/v1/webhooks/channel/4 → 200 OK    ← webhook aceito, background task agendada
BEGIN (implicit)
SELECT channels ... WHERE channels.id = 4   ← background task busca o channel novamente
COMMIT                                       ← background task concluida
```

> O `ROLLBACK` na primeira transacao e comportamento esperado — o handler principal so faz leitura para validar o channel e retorna `200 OK` imediatamente. O processamento real acontece na background task (segundo SELECT).

**Por que nao aparecem logs de "Processing message":**
O payload de teste do Meta nao tem o campo `messages[]` no formato real — e um payload sintetico. O `adapter.parse_webhook()` retorna lista vazia e o processamento encerra cedo. Isso e esperado. Os logs completos so aparecerao com mensagens reais.

**Validacao confirmada:** endpoint recebendo POSTs ✅ | Channel 4 encontrado ✅ | 200 OK ✅

### Passo 10b: Testar o fluxo completo com mensagem real

> **Bloqueio atual:** numero `+5511999990000` esta em status "Pending" no WhatsApp Manager. Aguardar aprovacao do display name "StackPilot" pelo Meta (~24h) antes de executar este passo.

Quando o numero estiver "Connected":

1. Vincular WhatsApp pessoal como owner (workaround temporario — ver nota abaixo):
```bash
curl -X POST https://api.stackpilot-ai.com/api/v1/users/me/whatsapp-phone \
  -H "Authorization: Bearer SEU_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+55SEU_NUMERO_PESSOAL"}'
```

2. Enviar mensagem do WhatsApp pessoal para `+5511999990000`
3. Verificar nos logs:
   - `"Contact X linked to User Y via WhatsApp phone"` — vinculacao funcionou
   - `"Executing action: asaas_get_balance"` — agent executou
4. Receber resposta no WhatsApp com dados reais

**Testar envio direto pela API (opcional):**
```bash
curl -i -X POST \
  https://graph.facebook.com/v22.0/YOUR_PHONE_NUMBER_ID/messages \
  -H "Authorization: Bearer TOKEN_DO_PASSO_7" \
  -H "Content-Type: application/json" \
  -d '{
    "messaging_product": "whatsapp",
    "to": "+55SEU_NUMERO_PESSOAL",
    "type": "template",
    "template": { "name": "hello_world", "language": { "code": "en_US" } }
  }'
```

> **Nota sobre o workaround de vinculacao:** o endpoint `/users/me/whatsapp-phone` e uma solucao temporaria para o Wave 1. No fluxo definitivo, o vinculo deve acontecer automaticamente via WhatsApp: quando um numero desconhecido manda mensagem, o bot inicia um fluxo de onboarding (coleta nome, e-mail, API key do Asaas) e cria a conta automaticamente — sem precisar de interface web nem curl. Esse fluxo de onboarding via WhatsApp **ainda nao esta implementado** e e a proxima grande feature a desenvolver antes do beta.

---

## FASE 6 — Verificacao do Negocio no Meta ✅ EM ANDAMENTO

### Passo 11: Verificar o negocio StackPilot no Meta

A verificacao nao e obrigatoria para o Wave 1 (50 testers via App Roles), mas desbloqueia:
- Publicacao do app sem restricoes (qualquer pessoa pode usar)
- Display name com checkmark verde no WhatsApp
- Limites maiores (1.000+ conversas/dia)

**Prazo estimado: 2 dias uteis** apos submissao.

**Como foi feito:**

1. Acessar: https://business.facebook.com/settings/security
2. Rolar ate a secao **"Business Verification"**
3. Verificar que o use case esta como **"App requires access to permissions on Meta for Developers"**
4. Clicar em **"Start verification"**
5. **Business type:** `Partnership` (CNPJ Ltda com socios)
6. **Business details:**
   - Business Tax ID: CNPJ da StackPilot (so numeros)
   - Business name: razao social exata como consta no cartao CNPJ
   - Alternative business name: `StackPilot` (nome fantasia)
7. Clicar **"Next"** -> submissao enviada

> **Importante:** o Business name precisa bater exatamente com a razao social do CNPJ. Se nao bater, o Meta solicita upload manual de documentos (contrato social ou cartao CNPJ).

**Status atual:** submetido em 20/02/2026 — aguardando revisao (~2 dias uteis)

**Apos aprovacao:**
- Security Center mostrara "Verified" com checkmark verde
- Sera possivel publicar o app (menu **"Publish"** no Facebook Developers)
- Display name "StackPilot" ganhara checkmark no WhatsApp

---

## FASE 7 — Para o Beta (Semana 2-3)

### Passo 12: Criar template de mensagem (opcional)

So necessario se quiserem **enviar mensagem primeiro** (proativo). Para o Wave 1 onde o cliente inicia, nao precisa.

Se precisar:
- Dashboard WhatsApp -> Gerenciador de templates
- Criar template em portugues
- Categoria: `utility`
- Aguardar aprovacao (~1-24h)

### Passo 13: Onboarding dos beta testers

**Fluxo definitivo (a implementar):**

O produto foi concebido para que o usuario interaja exclusivamente via WhatsApp. O onboarding ideal e:
1. Usuario manda qualquer mensagem para `+5511999990000`
2. Bot detecta numero desconhecido e inicia fluxo de onboarding
3. Bot coleta: nome, e-mail, API key do Asaas
4. Sistema cria conta e vincula o numero automaticamente
5. Usuario ja pode usar o bot — sem interface web, sem curl

> **Este fluxo ainda nao esta implementado.** E a proxima grande feature antes do beta.

**Fluxo temporario para o Wave 1 (workaround via curl):**

Para cada tester enquanto o onboarding via WhatsApp nao estiver pronto:
1. Criar conta do tester via API ou painel admin
2. Tester (ou admin) adiciona API key do Asaas via `/credentials`
3. Admin vincula o numero do tester:
```bash
curl -X POST https://api.stackpilot-ai.com/api/v1/users/me/whatsapp-phone \
  -H "Authorization: Bearer JWT_DO_TESTER" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+55NUMERO_DO_TESTER"}'
```
4. Tester manda "oi" para `+5511999990000`
5. Pronto — ja pode consultar

---

## Checklist Resumido

```
CONTAS
[x] Criar conta Meta Business Suite
[x] Verificacao da empresa (nao necessaria para Wave 1)
[x] Criar App no Facebook Developers (StackPilot Bot)
[x] Ativar WhatsApp no App (Use cases > Customize > Continue)

NUMERO
[x] Comprar chip TIM Pre-pago
[x] Registrar numero +5511999990000 na API
[x] Configurar perfil do negocio (Finance and Banking)

TOKEN
[x] Criar System User stackpilot-bot (Admin)
[x] Atribuir app StackPilot Bot ao System User (Assigned assets)
[x] Gerar token permanente com permissoes whatsapp_business_*

INTEGRACAO
[x] Criar Channel no StackPilot via API (Passo 8) — Channel ID: 4
[x] Configurar webhook URL no Meta (Passo 9) — messages + message_template_status_update subscritos
[ ] Aguardar numero sair de "Pending" para testar (Passo 10)

VERIFICACAO DO NEGOCIO
[x] Submeter verificacao do negocio (Partnership, CNPJ StackPilot) — 20/02/2026
[ ] Aguardar aprovacao (~2 dias uteis)
[ ] Apos aprovacao: publicar o app (Facebook Developers -> Publish)

IMPLEMENTACAO PENDENTE
[ ] Fluxo de onboarding via WhatsApp (numero desconhecido -> bot coleta dados -> cria conta)

BETA (Semana 2+)
[ ] Adicionar testers via App Roles (enquanto app estiver Unpublished)
[ ] Onboarding manual dos primeiros testers (workaround via curl)
[ ] Monitorar logs diariamente
[ ] Coletar feedback D7
```

---

## Referencias Rapidas

| Item | Valor |
|------|-------|
| Numero do bot | `+5511999990000` |
| Phone Number ID | `YOUR_PHONE_NUMBER_ID` |
| WABA ID | `YOUR_WABA_ID` |
| Endpoint de mensagens | `https://graph.facebook.com/v22.0/YOUR_PHONE_NUMBER_ID/messages` |
| Webhook verify token | `YOUR_WEBHOOK_VERIFY_TOKEN` |

---

## Custo Total Estimado — Wave 1

| Item | Custo |
|------|-------|
| Meta Cloud API | R$ 0 (msgs de servico sao gratis) |
| Chip TIM Pre-pago | ~R$ 5/mes (recarga R$ 15 a cada 90 dias) |
| Servidor (ja existente) | R$ 0 adicional |
| **Total mensal** | **~R$ 5** |
