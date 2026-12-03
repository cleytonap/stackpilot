# MercadoPago

**Status:** Ativa | **Auth:** OAuth 2.0 | **Categoria:** Financeiro (gateway de pagamento)

## Visão geral

MercadoPago é o gateway de pagamento do Mercado Livre. Suporta Pix, cartão, boleto, Point (maquininha) e QR Code.

## Autenticação

- **Tipo:** OAuth 2.0 (com fallback para API Key direta)
- **Header:** `Authorization: Bearer {access_token}`
- **Base URL:** `https://api.mercadopago.com`
- **Token expiration:** ~6 horas (refresh automático)
- **Obtenção:** OAuth flow via StackPilot ou API Key do painel MP Developers

### OAuth flow
1. Usuário clica em "Autorizar" na página de conexão
2. Redirecionado para `auth.mercadopago.com` → autoriza
3. Callback em `/api/v1/oauth/mercadopago/callback` troca code por tokens
4. `access_token` + `refresh_token` salvos encriptados
5. Refresh automático quando token expira

## Configuração no StackPilot

**Variáveis de ambiente:**
```env
MERCADOPAGO_CLIENT_ID=       # App ID do painel MP Developers
MERCADOPAGO_CLIENT_SECRET=   # Client Secret
MERCADOPAGO_REDIRECT_URI=https://api.stackpilot-ai.com/api/v1/oauth/mercadopago/callback
```

**No painel MercadoPago Developers:**
1. Criar aplicação em https://www.mercadopago.com.br/developers/panel/app
2. Configurar Redirect URI
3. Ativar scopes: `read`, `offline_access`

## Capabilities

### Read (7 ações)
| Action | Descrição |
|---|---|
| `get_balance` | Saldo disponível e total |
| `list_payments` | Pagamentos com filtro (status, data, limite) |
| `get_payment` | Detalhes de um pagamento por ID |
| `search_payments` | Busca avançada com múltiplos filtros |
| `get_period_metrics` | Métricas agregadas por período (com paginação completa) |
| `list_point_devices` | Lista maquininhas Point conectadas |
| `get_point_sales` | Vendas via Point (filtra pos_payment) |

### Create (1 ação)
| Action | Descrição |
|---|---|
| `create_refund` | Estorna pagamento (total ou parcial) |

## Analytics Layer

O `get_period_metrics` implementa paginação completa com cache Redis:
- Busca todas as páginas (até 1000 registros)
- Agrega: total aprovado, ticket médio, por método de pagamento
- Cache de 5 minutos no Redis

## Sandbox

Existe agente `mercadopago_sandbox` com credenciais de teste. Ativado quando `DEBUG=true`.

## Limitações conhecidas

- API de balance retorna 403 para algumas contas (permissão específica)
- `payer_email` frequentemente `None` em vendas Point
- Nomes de pagadores não disponíveis na API de payments (apenas email)
