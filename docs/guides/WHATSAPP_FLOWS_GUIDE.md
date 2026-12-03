# Guia Completo: WhatsApp Flows para Onboarding

**Objetivo:** Substituir o onboarding conversacional texto-a-texto por um **WhatsApp Flow** nativo — formulário interativo dentro do WhatsApp que coleta nome, e-mail e empresa em uma experiência fluida de tela única.

---

## 1. O que é WhatsApp Flows

WhatsApp Flows permite criar formulários e fluxos interativos **nativos dentro do WhatsApp**. O usuário toca um botão CTA, um formulário abre como uma "view" no app, preenche os campos (text inputs, dropdowns, radio buttons, etc.) e envia. O bot recebe a resposta como um `nfm_reply` no webhook.

**Vantagens sobre o onboarding conversacional atual:**
- UX nativa — parece parte do WhatsApp, não uma conversa "simulando formulário"
- Coleta todos os dados de uma vez (nome, email, empresa) em vez de mensagem por mensagem
- Validação de campos (e-mail, obrigatório, etc.) no próprio formulário
- Menos mensagens trocadas = menor custo + menor fricção

**Documentação oficial Meta:**
- [Get Started](https://developers.facebook.com/docs/whatsapp/flows/gettingstarted)
- [Flow JSON Reference](https://developers.facebook.com/docs/whatsapp/flows/reference/flowjson)
- [Flows API](https://developers.facebook.com/docs/whatsapp/flows/reference/flowsapi)
- [Sending a Flow](https://developers.facebook.com/docs/whatsapp/flows/guides/sendingaflow)
- [Receiving Flow Response](https://developers.facebook.com/docs/whatsapp/flows/gettingstarted/receiveflowresponse)
- [Implementing Endpoints](https://developers.facebook.com/docs/whatsapp/flows/guides/implementingyourflowendpoint)
- [Flow JSON Components](https://developers.facebook.com/docs/whatsapp/flows/reference/flowjson/components/)

---

## 2. Pré-requisitos (Meta/WhatsApp)

| # | Requisito | Status |
|---|-----------|--------|
| 1 | WhatsApp Business Platform Cloud API configurada | ✅ Já temos |
| 2 | Meta App criado e verificado | ✅ Já temos |
| 3 | Número registrado com qualidade alta de mensagem | ✅ Verificar no [WhatsApp Manager](https://business.facebook.com/wa/manage/) |
| 4 | Negócio verificado no Meta Business Manager | ✅ Verificar |
| 5 | Aceitar os ToS do WhatsApp Flows (se solicitado) | ⬜ Verificar na criação do primeiro Flow |

---

## 3. Duas Abordagens: Estático vs. Endpoint-Powered

### 3.1 Flow Estático (Recomendado para MVP)

O Flow JSON define todas as telas e campos. Os dados são coletados localmente no app do WhatsApp e enviados ao webhook como `nfm_reply` quando o flow é completado. **Não precisa de endpoint separado.**

**Quando usar:** Quando os campos do formulário são conhecidos de antemão (nosso caso — nome, email, empresa).

### 3.2 Flow com Endpoint (Dinâmico)

O Flow faz chamadas a um endpoint HTTP do nosso backend durante a interação. Precisa de **criptografia RSA + AES** (request/response encrypted). Necessário quando a próxima tela depende de dados dinâmicos do servidor.

**Quando usar:** Quando precisamos validar dados em tempo real (ex: verificar se e-mail já existe antes de prosseguir). Pode ser uma evolução do MVP.

> [!NOTE]
> **Recomendação:** Começar com Flow **estático** para o MVP de onboarding. Evolução futura pode adicionar endpoint para validação de e-mail em tempo real.

---

## 4. Criando o Flow na Meta

### 4.1 Via Flows API (Programático)

```bash
# Criar o Flow (DRAFT)
curl -X POST 'https://graph.facebook.com/v21.0/{WABA_ID}/flows' \
  --header 'Authorization: Bearer {ACCESS_TOKEN}' \
  --header 'Content-Type: application/json' \
  --data '{
    "name": "StackPilot Onboarding",
    "categories": ["SIGN_UP"],
    "flow_json": "<FLOW_JSON_ESCAPED>",
    "publish": true
  }'
```

O `WABA_ID` está no WhatsApp Manager > Configurações da conta.

### 4.2 Via WhatsApp Manager (UI)

1. Abrir [WhatsApp Manager](https://business.facebook.com/wa/manage/)
2. Menu lateral > **Flows**
3. **Create Flow** > Nome: `StackPilot Onboarding`, Categoria: `SIGN_UP`
4. Usar o **Flow Builder** para montar visualmente, ou colar o JSON do editor
5. **Preview** para testar
6. **Publish** quando pronto

### 4.3 Flow JSON do Onboarding

```json
{
  "version": "7.3",
  "screens": [
    {
      "id": "ONBOARDING_SCREEN",
      "title": "Bem-vindo ao StackPilot",
      "terminal": true,
      "success": true,
      "layout": {
        "type": "SingleColumnLayout",
        "children": [
          {
            "type": "TextHeading",
            "text": "Criar sua conta"
          },
          {
            "type": "TextBody",
            "text": "Preencha seus dados para começar a usar o StackPilot como seu copiloto de negócios."
          },
          {
            "type": "TextInput",
            "name": "full_name",
            "label": "Nome completo",
            "label-variant": "large",
            "required": true,
            "input-type": "text",
            "min-chars": 2,
            "max-chars": 100,
            "helper-text": "Ex: João Silva"
          },
          {
            "type": "TextInput",
            "name": "email",
            "label": "E-mail",
            "label-variant": "large",
            "required": true,
            "input-type": "text",
            "helper-text": "Ex: joao@empresa.com"
          },
          {
            "type": "TextInput",
            "name": "company_name",
            "label": "Nome da empresa",
            "required": false,
            "input-type": "text",
            "helper-text": "Opcional"
          },
          {
            "type": "Footer",
            "label": "Criar conta",
            "on-click-action": {
              "name": "complete",
              "payload": {
                "full_name": "${form.full_name}",
                "email": "${form.email}",
                "company_name": "${form.company_name}"
              }
            }
          }
        ]
      },
      "data": {}
    }
  ]
}
```

> [!NOTE]
> Este JSON usa **versão 7.3**. Valores válidos de `input-type`: `text`, `password`, `passcode`, `number` (não existe `email`). O campo de e-mail usa `input-type: "text"` sem `pattern` — a validação é feita no backend para evitar problemas com a regex do WhatsApp (domínios com hífen, validação no render inicial).

---

## 5. Enviando o Flow ao Usuário

### 5.1 User-Initiated (Resposta do bot — nosso caso)

Quando um número desconhecido manda mensagem (conversa iniciada pelo usuário), respondemos com uma mensagem interativa contendo o Flow:

```json
{
  "messaging_product": "whatsapp",
  "recipient_type": "individual",
  "to": "5511999999999",
  "type": "interactive",
  "interactive": {
    "type": "flow",
    "header": {
      "type": "text",
      "text": "👋 Bem-vindo ao StackPilot!"
    },
    "body": {
      "text": "Sou seu copiloto de negócios. Consulte financeiro, agenda e CRM direto aqui no WhatsApp.\n\nCrie sua conta em segundos:"
    },
    "footer": {
      "text": "StackPilot · Seu copiloto de negócios"
    },
    "action": {
      "name": "flow",
      "parameters": {
        "flow_message_version": "3",
        "flow_id": "<FLOW_ID>",
        "flow_cta": "Criar minha conta",
        "flow_action": "navigate",
        "flow_action_payload": {
          "screen": "ONBOARDING_SCREEN",
          "data": {}
        }
      }
    }
  }
}
```

### 5.2 Business-Initiated (Template — uso futuro)

Para reengajamento, pode-se criar um **message template** com botão tipo `FLOW` que envia o flow. Requer aprovação da Meta.

---

## 6. Recebendo a Resposta do Flow

Quando o usuário completa o flow, o webhook recebe:

```json
{
  "messages": [{
    "from": "5511999999999",
    "id": "<MSG_ID>",
    "type": "interactive",
    "interactive": {
      "type": "nfm_reply",
      "nfm_reply": {
        "name": "flow",
        "body": "Sent",
        "response_json": "{\"flow_token\":\"unused\",\"full_name\":\"João Silva\",\"email\":\"joao@empresa.com\",\"company_name\":\"Empresa XYZ\"}"
      }
    },
    "timestamp": "1234567890"
  }]
}
```

O campo `response_json` contém os dados do formulário como string JSON.

---

## 7. Mudanças Necessárias no Código

### 7.1 `MetaCloudAPIAdapter` — Enviar mensagem tipo Flow

Adicionar suporte para enviar mensagem interativa tipo `flow` no `_build_message_payload()`. O `ChannelResponse` precisa de um novo campo para dados de flow.

### 7.2 `MetaCloudAPIAdapter.parse_webhook()` — Parsear `nfm_reply`

O parser já lida com mensagens `interactive`, mas precisa tratar o subtipo `nfm_reply` e extrair os dados de `response_json`.

### 7.3 `OnboardingService` — Novo estado `FLOW_SENT`

Em vez do fluxo texto-a-texto (name → email → company → menu), o novo fluxo será:

```
NEW → envia Flow nativo → recebe nfm_reply com todos os dados
    → cria User → mostra menu de integrações
```

O OnboardingService precisa:
1. Detectar contato novo → enviar mensagem com Flow (não texto)
2. Receber `nfm_reply` → extrair nome, email, empresa do `response_json`
3. Criar user, workspace, vincular contact
4. Prosseguir direto para menu de integrações

### 7.4 Configuração do Flow ID

O `FLOW_ID` do flow publicado precisa ser armazenado como variável de ambiente ou configuração:

```python
# .env
WHATSAPP_ONBOARDING_FLOW_ID=123456789
```

### 7.5 Fallback para Twilio

WhatsApp Flows é exclusivo da **Meta Cloud API**. Se o canal usa adaptador Twilio, manter o onboarding conversacional texto-a-texto como fallback.

---

## 8. Configuração Step-by-Step

### Na Meta (setup único):

1. **Acessar** [WhatsApp Manager](https://business.facebook.com/wa/manage/) > Conta > Flows
2. **Criar Flow**: Nome `StackPilot Onboarding`, Categoria `SIGN_UP`
3. **Colar o Flow JSON** da Seção 4.3
4. **Testar no Preview** — verificar campos e layout
5. **Publicar o Flow** — anotar o `Flow ID`
6. **Configurar** a env `WHATSAPP_ONBOARDING_FLOW_ID` com o ID

### No código (implementação):

1. Adicionar `WHATSAPP_ONBOARDING_FLOW_ID` ao `settings`
2. Extender `ChannelResponse` com campo `flow_data`
3. Atualizar `MetaCloudAPIAdapter._build_message_payload()` para tipo `flow`
4. Atualizar `MetaCloudAPIAdapter.parse_webhook()` para `nfm_reply`
5. Refatorar `OnboardingService._start_onboarding()` para enviar Flow
6. Adicionar handler para resposta do Flow com `nfm_reply`
7. Manter fallback texto-a-texto para Twilio

---

## 9. Evolução Futura: Endpoint-Powered Flow

Para uma segunda fase, podemos adicionar um endpoint que:
- Valida e-mail em tempo real (verifica se já existe)
- Pré-popula dados se o número já for conhecido
- Retorna telas dinâmicas baseadas no contexto

Isso requer:
- Gerar par de chaves RSA (público/privado)
- Upload da chave pública na Meta
- Implementar endpoint com criptografia AES-GCM no backend
- Configurar `endpoint_uri` no Flow

O endpoint recebe requests criptografados e deve:
1. Decriptar com chave privada RSA + AES-GCM
2. Processar a lógica (validar email, etc.)
3. Encriptar a resposta (IV flipped + AES-GCM)
4. Retornar como plain text base64

---

## 10. Limitações Conhecidas

| Limitação | Impacto | Workaround |
|-----------|---------|------------|
| Flows só funciona na Meta Cloud API | Não funciona com Twilio | Manter fallback conversacional |
| Máx. 10 MB de Flow JSON | Sem impacto (nosso JSON é ~1KB) | — |
| Botão CTA tem limite de 20 caracteres | Texto curto obrigatório | "Criar minha conta" (18 chars) ✅ |
| Fluxo precisa ser publicado | Flow em Draft só funciona em preview | Publicar antes de usar em produção |
| Negócio precisa estar verificado | Pré-requisito | ✅ Já verificado |
| `nfm_reply` não inclui o Flow ID | Precisa identificar pelo `flow_token` | Usar `flow_token` customizado |
