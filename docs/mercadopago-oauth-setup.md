# Guia de Configuração — MercadoPago OAuth

Passo a passo para criar a aplicação no MercadoPago e obter as credenciais OAuth necessárias para a integração StackPilot.

---

## 1. Criar Conta de Desenvolvedor

1. Acesse [mercadopago.com.br/developers](https://www.mercadopago.com.br/developers)
2. Faça login com sua conta MercadoPago (ou crie uma)
3. Aceite os termos de uso do programa de desenvolvedores

---

## 2. Criar Aplicação

1. Acesse o [Painel de Aplicações](https://www.mercadopago.com.br/developers/panel/app)
2. Clique em **"Criar aplicação"**
3. Preencha:
   - **Nome**: `StackPilot`
   - **Modelo de integração**: Selecione **"Marketplace"** ou **"Plataforma de pagamentos"**
   - **Produto**: Marque **"Checkout Pro"** e/ou **"Checkout API"**
   - **Aceite os termos**
4. Clique em **"Criar aplicação"**

---

## 3. Obter Credenciais

Após criar a aplicação, acesse a aba **"Credenciais"**:

### Credenciais de Produção
- **Client ID** (APP_ID) → será o `MERCADOPAGO_CLIENT_ID`
- **Client Secret** → será o `MERCADOPAGO_CLIENT_SECRET`
- **Access Token** (de produção) → usado para testes diretos sem OAuth

### Credenciais de Teste (Sandbox)
- Na mesma página, role até **"Credenciais de teste"**
- **Access Token de teste** → usado no agent `mercadopago_sandbox` para testes

---

## 4. Configurar Redirect URI

1. Ainda na página da aplicação, vá em **"Editar"** (ou na seção de configuração)
2. No campo **"Redirect URI"**, adicione:

| Ambiente | URI |
|----------|-----|
| **Desenvolvimento** | `http://localhost:8000/api/v1/oauth/mercadopago/callback` |
| **Produção** | `https://api.stackpilot-ai.com/api/v1/oauth/mercadopago/callback` |

> **IMPORTANTE:** A Redirect URI configurada no painel do MercadoPago **deve ser exatamente igual** à variável `MERCADOPAGO_REDIRECT_URI` no `.env` da aplicação.

---

## 5. Configurar Variáveis de Ambiente

Adicione as seguintes variáveis ao seu `.env`:

```env
# MercadoPago OAuth
MERCADOPAGO_CLIENT_ID=1234567890123456
MERCADOPAGO_CLIENT_SECRET=YOUR_MERCADOPAGO_CLIENT_SECRET_HERE
MERCADOPAGO_REDIRECT_URI=http://localhost:8000/api/v1/oauth/mercadopago/callback
```

Para **produção**, altere a `REDIRECT_URI`:

```env
MERCADOPAGO_REDIRECT_URI=https://api.stackpilot-ai.com/api/v1/oauth/mercadopago/callback
```

---

## 6. Criar Usuário de Teste (Sandbox)

Para testar o fluxo OAuth sem afetar contas reais:

1. Acesse [Contas de Teste](https://www.mercadopago.com.br/developers/panel/test-users)
2. Clique em **"Criar conta de teste"**
3. Crie dois usuários:
   - **Vendedor** (seller) — simula a conta que será conectada via OAuth
   - **Comprador** (buyer) — para testar pagamentos

> **DICA:** Use o **Access Token do usuário vendedor de teste** como credencial no agent `mercadopago_sandbox` para testes sem OAuth.

---

## 7. Testar o Fluxo OAuth

### Via WhatsApp (onboarding)
1. Inicie conversa no WhatsApp
2. Escolha "Mercado Pago" como integração
3. Clique no link seguro recebido
4. Clique "Autorizar Mercado Pago"
5. Faça login na conta MercadoPago e autorize
6. Será redirecionado de volta ao StackPilot com sucesso

### Via Link Direto (desenvolvimento)
1. Suba a aplicação: `docker compose up -d`
2. Crie um ConnectToken manualmente ou via onboarding
3. Acesse `http://localhost:3000/connect/{token_id}`
4. Clique "Autorizar Mercado Pago"

---

## 8. Checklist de Produção

- [ ] Aplicação criada no painel MercadoPago
- [ ] Client ID e Client Secret configurados no `.env` de produção
- [ ] Redirect URI de produção configurada no painel E no `.env`
- [ ] Domínio verificado (se requerido pelo MercadoPago)
- [ ] Testar fluxo completo com conta real
- [ ] Verificar renovação automática de tokens (refresh_token)
