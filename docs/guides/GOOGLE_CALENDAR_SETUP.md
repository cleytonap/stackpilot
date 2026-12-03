# Configuração do Google Calendar OAuth

Este guia explica como configurar a integração do Google Calendar no StackPilot usando OAuth 2.0.

---

## Pré-requisitos

- Uma conta Google (Gmail)
- Acesso ao [Google Cloud Console](https://console.cloud.google.com/)

---

## Passo 1: Criar um Projeto no Google Cloud

1. Acesse [Google Cloud Console](https://console.cloud.google.com/)
2. Clique em **Select a project** (no topo)
3. Clique em **New Project**
4. Preencha:
   - **Project name**: `StackPilot` (ou outro nome)
   - **Organization**: Deixe em branco ou selecione sua organização
5. Clique em **Create**
6. Aguarde a criação e selecione o projeto

---

## Passo 2: Habilitar a Google Calendar API

1. No menu lateral, vá em **APIs & Services** → **Library**
2. Pesquise por `Google Calendar API`
3. Clique no resultado **Google Calendar API**
4. Clique em **Enable**

---

## Passo 3: Configurar a Tela de Consentimento OAuth

1. No menu lateral, vá em **APIs & Services** → **OAuth consent screen**
2. Selecione **External** e clique em **Create**
3. Preencha os campos obrigatórios:
   - **App name**: `StackPilot`
   - **User support email**: Seu e-mail
   - **Developer contact information**: Seu e-mail
4. Clique em **Save and Continue**

### Scopes

5. Na tela de **Scopes**, clique em **Add or Remove Scopes**
6. Pesquise e selecione:
   - `https://www.googleapis.com/auth/calendar`
   - `https://www.googleapis.com/auth/calendar.events`
   - `https://www.googleapis.com/auth/calendar.readonly`
7. Clique em **Update** e depois **Save and Continue**

### Test Users

8. Na tela de **Test users**, clique em **Add Users**
9. Adicione seu e-mail (e outros que precisem testar)
10. Clique em **Save and Continue**

### Resumo

11. Revise as informações e clique em **Back to Dashboard**

---

## Passo 4: Criar Credenciais OAuth

1. No menu lateral, vá em **APIs & Services** → **Credentials**
2. Clique em **+ Create Credentials** → **OAuth client ID**
3. Selecione **Application type**: `Web application`
4. Preencha:
   - **Name**: `StackPilot Web`
   - **Authorized JavaScript origins**: 
     ```
     http://localhost:3000
     https://seu-dominio.com.br
     ```
   - **Authorized redirect URIs** (⚠️ DEVE ser a URL da API, não do frontend):
     ```
     http://localhost:8000/api/v1/oauth/google/callback
     https://api.stackpilot-ai.com/api/v1/oauth/google/callback
     ```
5. Clique em **Create**

### Copiar Credenciais

6. Na janela que aparece, copie:
   - **Client ID**: `xxxxxxx.apps.googleusercontent.com`
   - **Client Secret**: `YOUR_GOOGLE_CLIENT_SECRET_HERE`
7. Guarde essas credenciais em local seguro!

---

## Passo 5: Configurar o StackPilot

### Variáveis de Ambiente

Adicione as credenciais no arquivo `.env` do backend:

```bash
# Google OAuth Configuration
GOOGLE_CLIENT_ID=seu-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=YOUR_GOOGLE_CLIENT_SECRET_HERE
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/oauth/google/callback
```

### Produção

Para produção, atualize a `GOOGLE_REDIRECT_URI`:

```bash
GOOGLE_REDIRECT_URI=https://api.seu-dominio.com.br/api/v1/oauth/google/callback
```

### Docker

No `docker-compose.prod.yml`, adicione as variáveis:

```yaml
backend:
  environment:
    - GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID}
    - GOOGLE_CLIENT_SECRET=${GOOGLE_CLIENT_SECRET}
    - GOOGLE_REDIRECT_URI=${GOOGLE_REDIRECT_URI}
```

---

## Passo 6: Testar a Integração

1. Inicie o StackPilot (backend + frontend)
2. Faça login na aplicação
3. Clique em **+** para adicionar integração
4. Selecione **Google Calendar**
5. Clique em **Conectar com Google**
6. Autorize o acesso na tela do Google
7. Você será redirecionado de volta ao StackPilot

---

## Verificar Conexão

Após conectar, você pode testar no chat:

```
"Quais são meus compromissos de hoje?"
"Agende uma reunião para amanhã às 14h"
"Estou livre na sexta às 10h?"
```

---

## Troubleshooting

### Erro: "redirect_uri_mismatch"

A URI de redirecionamento não está cadastrada no Google Cloud Console.

**Solução**: Verifique se a `GOOGLE_REDIRECT_URI` está **exatamente igual** à cadastrada em **Authorized redirect URIs**.

### Erro: "access_denied"

O usuário não autorizou ou o app não está em modo de produção.

**Solução**: 
- Certifique-se de que o e-mail está na lista de **Test users**
- Ou publique o app em **OAuth consent screen** → **Publish App**

### Erro: "invalid_client"

Client ID ou Client Secret incorretos.

**Solução**: Verifique se as credenciais estão corretas no `.env`.

### Token Expirado

Os tokens OAuth expiram após 1 hora. O StackPilot tenta fazer refresh automaticamente usando o `refresh_token`.

Se o refresh falhar:
1. Vá em Integrações
2. Remova a integração do Google Calendar
3. Conecte novamente

---

## Publicar o App (Produção)

Para uso em produção com usuários externos:

1. Vá em **OAuth consent screen**
2. Clique em **Publish App**
3. Preencha o formulário de verificação
4. Aguarde a aprovação do Google (pode levar dias/semanas)

> **Nota**: Enquanto não for aprovado, apenas usuários na lista de Test users podem usar.

---

## Referências

- [Google Calendar API Documentation](https://developers.google.com/calendar/api/v3/reference)
- [Google OAuth 2.0](https://developers.google.com/identity/protocols/oauth2)
- [Google Cloud Console](https://console.cloud.google.com/)

---

**Última atualização**: 03 Dez 2025
