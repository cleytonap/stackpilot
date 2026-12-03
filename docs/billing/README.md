# Billing — Gestão de Assinaturas

> Documentação técnica do sistema de billing do StackPilot (V1).

---

## Visão Geral

O billing controla planos de assinatura, upgrades, downgrades e cancelamentos.
É **desacoplado do provider de pagamento** — a troca de MercadoPago para Stripe
(ou outro) exige apenas implementar a interface `BillingProvider` e mudar uma
env var.

### Fluxo de Upgrade (V1)

```
Usuário clica "Upgrade" na página /dashboard/billing
        │
        ▼
Frontend → POST /api/v1/billing/checkout { plan: "pro" }
        │
        ▼
BillingService → MercadoPagoBilling.create_checkout()
        │   Cria preferência de checkout no MercadoPago
        │   Retorna URL de pagamento
        ▼
Frontend redireciona usuário para URL do MercadoPago
        │
        ▼
Usuário paga no MercadoPago (externo)
        │
        ▼
MercadoPago envia webhook IPN → POST /api/v1/billing/webhook/mercadopago
        │
        ▼
BillingService.process_webhook()
        │   Valida pagamento via API do MP
        │   Atualiza Subscription.plan_type
        │   Log em billing_events
        ▼
Plano atualizado ✅
```

---

## Arquitetura

```
┌─────────────────────────────────────────────────┐
│                   Frontend                       │
│  /dashboard/billing                              │
│  → Plano atual, barras de uso                    │
│  → Cards de planos (Upgrade / Downgrade)         │
│  → Modal de cancelamento                         │
│  → Histórico de billing                          │
└─────────────────┬───────────────────────────────┘
                  │
┌─────────────────▼───────────────────────────────┐
│              API Endpoints                       │
│  GET  /billing/current    → Info + planos + hist │
│  POST /billing/checkout   → Gera link pagamento  │
│  POST /billing/webhook/:p → Recebe IPN           │
│  POST /billing/cancel     → Agenda cancelamento   │
│  POST /billing/downgrade  → Agenda downgrade      │
└─────────────────┬───────────────────────────────┘
                  │
┌─────────────────▼───────────────────────────────┐
│            BillingService                        │
│  Orquestra checkout, webhook, cancel, downgrade  │
│  Nunca importa código do provider diretamente    │
│  Usa get_billing_provider() → factory            │
└─────────────────┬───────────────────────────────┘
                  │
┌─────────────────▼───────────────────────────────┐
│       BillingProvider (interface ABC)             │
│                                                   │
│  ├── MercadoPagoBilling (V1 — ativo)              │
│  │   Checkout Preferences + IPN webhooks          │
│  │                                                │
│  ├── StripeBilling (futuro)                       │
│  └── PagSeguroBilling (futuro)                    │
└───────────────────────────────────────────────────┘
```

---

## Configuração

### Variáveis de Ambiente

```env
# Provider de pagamento ativo
BILLING_PROVIDER=mercadopago

# Access token da conta do StackPilot no MercadoPago
# ATENÇÃO: Este é o token para RECEBER pagamentos (conta StackPilot),
# NÃO confundir com MERCADOPAGO_CLIENT_ID que é para OAuth dos usuários.
BILLING_MERCADOPAGO_ACCESS_TOKEN=APP_USR-xxxxx

# Secret para validar webhooks (futuro)
BILLING_WEBHOOK_SECRET=
```

### Planos e Preços

| Plano      | Preço/mês | Queries/dia | Queries/mês | Integrações |
|------------|-----------|-------------|-------------|-------------|
| Free       | R$0       | 20          | 50          | 2           | ✅ |
| Pro        | R$49      | 50          | 500         | 5           | ✅ |
| Business   | R$149     | 200         | 2.000       | Ilimitadas  | ❌ Em breve |
| Enterprise | R$499     | Ilimitadas  | Ilimitadas  | Ilimitadas  | ❌ Em breve |

> **Nota V1:** Apenas o plano **Pro** está habilitado para compra. Business e Enterprise aparecem como "Em breve" na UI.

Planos disponíveis controlados em `billing_service.py → PURCHASABLE_PLANS`.

Preços definidos em `app/models/subscription.py → PLAN_LIMITS`.

---

## Banco de Dados

### Tabela `subscriptions` (modificada)

Campos genéricos substituindo Stripe-specific:
- `billing_provider` — `"mercadopago"`, `"stripe"`, etc.
- `billing_customer_id` — ID do cliente no provider
- `billing_subscription_id` — ID da assinatura/pagamento no provider
- `scheduled_plan_change` — Plano agendado (downgrade/cancel ao fim do período)
- `scheduled_change_date` — Data efetiva da mudança

### Tabela `billing_events` (nova)

Audit trail de todos os eventos de billing:

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `workspace_id` | FK | Workspace alvo |
| `event_type` | str | `checkout_created`, `upgrade`, `downgrade`, `cancellation`, `payment_confirmed`, `payment_failed` |
| `plan_from` | str | Plano anterior |
| `plan_to` | str | Plano destino |
| `amount_brl` | float | Valor do pagamento |
| `billing_provider` | str | Provider usado |
| `external_payment_id` | str | ID do pagamento no provider |
| `status` | str | `pending`, `confirmed`, `failed`, `cancelled` |

---

## Endpoints

### `GET /api/v1/billing/current`
**Auth:** Bearer token (logado)  
**Retorna:** Plano atual, uso, planos disponíveis, histórico

### `POST /api/v1/billing/checkout`
**Auth:** Bearer token (owner/admin)  
**Body:** `{ "plan": "pro" }`  
**Retorna:** `{ "checkout_url": "https://...", "plan": "pro", "price_brl": 49 }`

### `POST /api/v1/billing/webhook/{provider}`
**Auth:** Público (validado por assinatura do provider)  
**Payload:** Depende do provider

### `POST /api/v1/billing/cancel`
**Auth:** Bearer token (owner/admin)  
**Body:** `{ "confirm": true }`

### `POST /api/v1/billing/downgrade`
**Auth:** Bearer token (owner/admin)  
**Body:** `{ "plan": "free" }`  
**Comportamento:** Agenda para o fim do período. Se não há período ativo, aplica imediato.

---

## Endpoints Admin

### `GET /api/v1/admin/billing/stats`
**Auth:** Admin  
**Retorna:** Receita total, MRR, distribuição de planos, últimos eventos

### `POST /api/v1/admin/billing/reconcile`
**Auth:** Admin  
**Query:** `hours_back=48` (default)  
**O que faz:**
1. Busca checkouts pendentes nas últimas N horas
2. Consulta MercadoPago para verificar se pagamento foi feito
3. Se sim, aplica o upgrade automaticamente
4. Também aplica mudanças agendadas (downgrades/cancelamentos) que venceram

> Use este endpoint diariamente (via cron ou manualmente) para garantir que nenhum pagamento seja perdido.

### `POST /api/v1/admin/billing/apply-scheduled`
**Auth:** Admin  
**O que faz:** Aplica todas as mudanças de plano agendadas que já passaram da data

---

## Como Adicionar um Novo Provider

1. Crie `app/services/billing/novo_provider.py`:
   ```python
   from .billing_provider import BillingProvider, CheckoutResult, PaymentEvent

   class NovoProviderBilling(BillingProvider):
       name = "novo_provider"
       
       async def create_checkout(self, **kwargs) -> CheckoutResult: ...
       async def handle_webhook(self, payload, headers) -> PaymentEvent: ...
       async def cancel(self, billing_subscription_id) -> bool: ...
   ```

2. Registre em `billing_service.py → get_billing_provider()`:
   ```python
   if provider_name == "novo_provider":
       from .novo_provider import NovoProviderBilling
       return NovoProviderBilling()
   ```

3. Mude a env var:
   ```env
   BILLING_PROVIDER=novo_provider
   ```

Nenhuma outra mudança no código necessária.

---

## Decisões Técnicas (V1)

| Decisão | Escolha | Motivo |
|---------|---------|--------|
| **Modelo de cobrança** | Link externo (Checkout Preferences) | Mais simples, 100% desacoplado, sem checkout inline |
| **Recorrência** | Manual a cada mês | Sem API de recorrência (complexa, acoplada) |
| **Planos ativos** | Apenas Pro | Business/Enterprise ainda não validados comercialmente |
| **Downgrade** | Agendado (fim do período) | Justo: usuário pagou, mantém acesso até vencer |
| **Cancelamento** | Agendado (fim do período) | Mesma lógica do downgrade |
| **Webhook** | IPN do MercadoPago + reconciliação diária | Dupla garantia: webhook + polling de segurança |

---

## Reconciliação Diária

Webhooks podem falhar. Para garantir que nenhum pagamento se perca:

1. **Admin** → `POST /api/v1/admin/billing/reconcile?hours_back=48`
2. O sistema busca checkouts `pending` das últimas 48h
3. Para cada um, consulta `GET /v1/payments/search` no MercadoPago filtrando por `external_reference`
4. Se encontra pagamento `approved`, aplica o upgrade
5. Também aplica downgrades/cancelamentos agendados que venceram

**Recomendação:** Rodar 1x por dia via cron ou Cloud Scheduler.

---

## Melhorias Futuras (Roadmap)

### Prioridade Alta
- [ ] **Cobrança recorrente automática** — usar `preapproval` do MercadoPago ou Stripe Subscriptions para cobrar automaticamente a cada mês
- [ ] **Validação de webhook por assinatura** — verificar HMAC/assinatura do provider nos webhooks para segurança
- [ ] **Período de trial** — X dias grátis no plano Pro antes da primeira cobrança
- [ ] **Email de confirmação** — enviar email ao usuário quando upgrade/downgrade for confirmado
- [ ] **Cron automático** — Cloud Scheduler chamando `/admin/billing/reconcile` diariamente

### Prioridade Média
- [x] ~~**Downgrade ao fim do período**~~ — ✅ Implementado
- [x] ~~**Admin dashboard de billing**~~ — ✅ Implementado (stats, reconciliation)
- [ ] **Faturas / Receipts** — gerar PDF de comprovante de pagamento
- [ ] **Checkout inline** — renderizar formulário de pagamento dentro do StackPilot (vs. redirect externo)
- [ ] **Cupons / Desconto** — aplicar códigos de desconto no checkout
- [ ] **Multi-provider** — permitir usuário escolher como pagar (MP, Stripe, PIX direto)

### Prioridade Baixa
- [ ] **Stripe provider** — implementar `StripeBilling` para mercados internacionais
- [ ] **PagSeguro provider** — alternativa para clientes que não usam MP
- [ ] **Notificação de limite** — avisar pelo WhatsApp quando estiver perto do limite de queries
- [ ] **Upgrade automático** — sugerir upgrade quando atingir limite via bot
- [ ] **Habilitar Business/Enterprise** — quando os planos estiverem validados comercialmente
