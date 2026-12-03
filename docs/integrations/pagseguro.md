# PagSeguro / PagBank

**Status:** Ativa | **Auth:** OAuth 2.0 ou API Key | **Categoria:** Financeiro

## Visão geral

PagSeguro (PagBank) é um gateway de pagamento brasileiro. Suporta cobranças, boletos, Pix e cartão.

## Autenticação

- **Tipo:** OAuth 2.0 (quando `PAGSEGURO_CLIENT_ID` configurado) ou API Key
- **Header:** `Authorization: Bearer {token}`
- **Base URL:** `https://api.pagseguro.com` (produção) / `https://sandbox.api.pagseguro.com` (sandbox)

### Modo OAuth
Ativado quando `PAGSEGURO_CLIENT_ID` está definido no ambiente. Flow padrão OAuth 2.0.

### Modo API Key
Fallback quando OAuth não configurado. Usuário fornece token direto.

## Configuração no StackPilot

**Variáveis de ambiente (OAuth):**
```env
PAGSEGURO_CLIENT_ID=         # Opcional — se não definido, usa API Key
PAGSEGURO_CLIENT_SECRET=
PAGSEGURO_REDIRECT_URI=https://api.stackpilot-ai.com/api/v1/oauth/pagseguro/callback
PAGSEGURO_SANDBOX=false      # true para ambiente sandbox
```

## Capabilities

### Read
| Action | Descrição |
|---|---|
| `list_transactions` | Transações com filtro por data e status |
| `get_transaction` | Detalhes de uma transação |
| `get_balance` | Saldo da conta |

### Create
| Action | Descrição |
|---|---|
| `create_charge` | Cria cobrança (boleto, Pix, cartão) |

## Aliases

`pagbank` e `pagseguro` são reconhecidos como o mesmo provider no onboarding.
