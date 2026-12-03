# MercadoPago Point (Maquininha)

**Status:** Planejada (2 ações já implementadas) | **Auth:** OAuth 2.0 (reusa MercadoPago) | **Categoria:** POS/Maquininha

## Visão geral

MercadoPago Point é a solução de maquininha do MercadoPago. Permite enviar pagamentos para terminais físicos (Point Smart, Point Pro) via API e consultar vendas presenciais.

## Autenticação

**Reutiliza o token OAuth do MercadoPago existente.** Não precisa de credenciais separadas.

- **Header:** `Authorization: Bearer {access_token}` (mesmo do MercadoPago)
- **Base URL:** `https://api.mercadopago.com`
- **Config adicional:** Nenhuma

## O que já existe

| Action | Tipo | Descrição |
|---|---|---|
| `list_point_devices` | read | Lista maquininhas conectadas |
| `get_point_sales` | read | Vendas via Point (filtra `pos_payment`) |

## O que precisa ser implementado

| Action | Method | Endpoint | Tipo |
|---|---|---|---|
| `create_point_payment` | POST | `/point/integration-api/devices/{deviceId}/payment-intents` | create |
| `get_payment_intent` | GET | `/point/integration-api/payment-intents/{paymentIntentId}` | read |
| `cancel_payment_intent` | DELETE | `/point/integration-api/devices/{deviceId}/payment-intents/{paymentIntentId}` | modify |
| `change_device_mode` | PATCH | `/point/integration-api/devices/{deviceId}` | modify |

## Detalhes dos endpoints

### create_point_payment
Envia cobrança para a maquininha. O terminal exibe o valor e aguarda pagamento.

```json
POST /point/integration-api/devices/{deviceId}/payment-intents
{
  "amount": 1500,
  "description": "Venda #123",
  "external_reference": "order-456",
  "print_on_terminal": true
}
```

**Notas:**
- `amount` em **centavos** (1500 = R$15,00)
- Maquininha precisa estar em modo `PDV` (não `STANDALONE`)
- Sandbox: adicionar header `x-test-scope: sandbox`

### get_payment_intent
Consulta status de uma cobrança enviada.

```
GET /point/integration-api/payment-intents/{paymentIntentId}
```

**Estados:** `OPEN` → `FINISHED` | `CANCELED` | `ERROR`

**Rate limit:** 1 req/segundo. Não usar para polling — preferir webhooks.

### cancel_payment_intent
Cancela cobrança antes de ser processada no terminal.

```
DELETE /point/integration-api/devices/{deviceId}/payment-intents/{paymentIntentId}
```

Só funciona enquanto status = `OPEN`.

### change_device_mode
Altera modo de operação da maquininha.

```json
PATCH /point/integration-api/devices/{deviceId}
{ "operating_mode": "PDV" }
```

Valores: `PDV` (integrado) | `STANDALONE` (independente). Requer restart do dispositivo.

## Webhooks

- **Topic:** `point_integration_wh`
- **Configuração:** No painel MercadoPago (não via API)
- Notifica: pagamento aprovado, falhou, cancelado, expirado, estornado

## Refunds

Usa o mesmo endpoint de refund online: `POST /v1/payments/{id}/refunds` (já implementado no MercadoPago agent).

## Teste em sandbox

Sem maquininha física, usar:
1. Header `x-test-scope: sandbox` nas chamadas
2. Endpoint de simulação para forçar status (approved, failed, etc.)
