# Asaas

**Status:** Ativa | **Auth:** API Key | **Categoria:** Financeiro (gateway de pagamento)

## Visão geral

Asaas é um gateway de pagamento brasileiro focado em cobranças, boletos, Pix e cartão. É a integração mais completa do StackPilot em termos de ações disponíveis.

## Autenticação

- **Tipo:** API Key
- **Header:** `access_token: $API_KEY`
- **Base URL:** `https://api.asaas.com/v3` (produção) / `https://sandbox.asaas.com/api/v3` (sandbox)
- **Obtenção:** Painel Asaas → Configurações → API → Gerar chave

## Configuração no StackPilot

1. Usuário envia mensagem no WhatsApp ou acessa link de conexão
2. Cola a API Key no campo de token
3. Sistema valida chamando `GET /v3/finance/balance`
4. Se válido, salva encriptado e ativa

**Variáveis de ambiente:** Nenhuma necessária (API Key fornecida pelo usuário)

## Capabilities

### Read (13 ações)
| Action | Descrição |
|---|---|
| `list_customers` | Lista clientes com filtro por nome/email/CPF |
| `get_customer` | Detalhes de um cliente por ID |
| `list_payments` | Lista cobranças com filtro por status/data/cliente |
| `get_payment` | Detalhes de uma cobrança por ID |
| `get_payment_pix` | QR Code Pix de uma cobrança |
| `list_subscriptions` | Lista assinaturas recorrentes |
| `get_subscription` | Detalhes de uma assinatura |
| `list_transfers` | Lista transferências realizadas |
| `get_balance` | Saldo da conta (disponível + a receber) |
| `get_financial_summary` | Resumo financeiro por período |
| `list_payment_links` | Lista links de pagamento |
| `list_webhooks` | Lista webhooks configurados |
| `list_notifications` | Lista notificações de cobrança |

### Create (7 ações)
| Action | Descrição |
|---|---|
| `create_customer` | Cria cliente (nome, CPF/CNPJ, email, telefone) |
| `create_payment` | Cria cobrança (boleto, Pix, cartão) |
| `create_subscription` | Cria assinatura recorrente |
| `create_transfer` | Cria transferência bancária |
| `create_payment_link` | Cria link de pagamento |

### Modify (2 ações)
| Action | Descrição |
|---|---|
| `update_payment` | Atualiza cobrança (valor, vencimento) |
| `cancel_payment` | Cancela/estorna cobrança |

## Sandbox

Existe agente `asaas_sandbox` que aponta para `sandbox.asaas.com`. Ativado quando `DEBUG=true` no ambiente.

## Limitações conhecidas

- Rate limit: 100 req/min (documentação Asaas)
- Webhooks: configurados no painel Asaas, não via API de setup
