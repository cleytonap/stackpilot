# Conta Azul

**Status:** Ativa | **Auth:** OAuth 2.0 (Cognito) | **Categoria:** ERP Financeiro

## Visão geral

Conta Azul é um ERP financeiro para PMEs brasileiras. Cobre vendas, contas a pagar/receber, clientes, categorias, notas fiscais e contratos.

## Autenticação

- **Tipo:** OAuth 2.0 (AWS Cognito)
- **Header:** `Authorization: Bearer {access_token}`
- **Base URL:** `https://api-v2.contaazul.com`
- **Auth URL:** `https://auth.contaazul.com/login`
- **Token URL:** `https://auth.contaazul.com/oauth/token`
- **Token expiration:** 1 hora (refresh automático via refresh_token)

### OAuth flow
1. Usuário clica em "Autorizar" na página de conexão
2. Redirecionado para `auth.contaazul.com` → autoriza
3. Callback em `/api/v1/oauth/contaazul/callback` troca code por tokens
4. `access_token` + `refresh_token` salvos encriptados
5. Refresh automático quando token expira

### Particularidades
- Auth code expira em 3 minutos (usar imediatamente)
- Token exchange usa Basic Auth (base64 de client_id:client_secret)
- Pagination começa em `pagina=1` (não 0)
- `tamanho_pagina` aceita: 10, 20, 50, 100, 200, 500, 1000
- **Não enviar `Content-Type: application/json` em GET requests** — causa 500 no gateway

## Configuração no StackPilot

**Variáveis de ambiente:**
```env
CONTAAZUL_CLIENT_ID=         # Client ID do portal de devs
CONTAAZUL_CLIENT_SECRET=     # Client Secret (cuidado com i/l na fonte)
CONTAAZUL_REDIRECT_URI=https://api.stackpilot-ai.com/api/v1/oauth/contaazul/callback
```

**No Portal de Desenvolvedores Conta Azul:**
1. Acessar https://developers-portal.contaazul.com/
2. Criar aplicação
3. Configurar URL de redirecionamento (exata, case-sensitive)
4. Copiar client_id e client_secret (usar botão de copiar — fontes confundem `i` e `l`)

## Capabilities

### Read (10 ações)
| Action | Descrição |
|---|---|
| `list_customers` | Clientes com filtro por nome/email |
| `get_customer` | Detalhes de um cliente |
| `list_sales` | Vendas com filtro (data, status, cliente) |
| `get_sale` | Detalhes de uma venda |
| `get_sale_pdf` | PDF de uma venda |
| `list_receivables` | Contas a receber (data vencimento, status) |
| `list_payables` | Contas a pagar (data vencimento, status) |
| `get_balance` | Contas financeiras e saldos |
| `list_categories` | Categorias financeiras |
| `list_invoices` | Notas fiscais de produto |

### Create (3 ações)
| Action | Descrição |
|---|---|
| `create_customer` | Cria cliente (nome, CPF/CNPJ, email, telefone) |
| `create_sale` | Cria venda com itens |
| `create_receivable` | Cria conta a receber |
| `create_payable` | Cria conta a pagar |

### Mapeamento de status

O LLM pode enviar status em inglês. O agente traduz automaticamente:

**Vendas:** `DONE`/`COMPLETED` → `APPROVED`, `PENDING` → `WAITING_APPROVED`, `CANCELLED` → `CANCELED`

**Contas a pagar/receber:** `PENDING` → `EM_ABERTO`, `PAID` → `RECEBIDO`, `OVERDUE` → `ATRASADO`

## Troubleshooting

| Erro | Causa | Solução |
|---|---|---|
| `redirect_mismatch` | URL no portal ≠ URL no .env | Corrigir URL exata no portal |
| `invalid_client_secret` | Secret copiado errado (i vs l) | Usar botão de copiar no portal |
| 500 HTML em GET | `Content-Type: application/json` no GET | Já corrigido no agente |
| `pagina=0` retorna 500 | API começa em 1 | Já corrigido (default=1) |
| Status inválido | LLM envia `DONE` em vez de `APPROVED` | Mapeamento automático ativo |
