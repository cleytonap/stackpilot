# Plano Executivo — Integrações Leva 2

Data: 2026-03-27

## Resumo

| # | Integração | Esforço | Dependência externa | Prioridade |
|---|---|---|---|---|
| 1 | RD Station CRM & Marketing | Mínimo (config) | Nenhuma | Alta |
| 2 | MercadoPago Point | Baixo (4 endpoints) | Nenhuma | Alta |
| 3 | Stone | Alto (parceria + auth) | Aprovação Stone | Futura |

---

## 1. RD Station CRM & Marketing

**Status:** Agentes 100% implementados, registrados, com validate_credentials. Não estão liberados para usuários.

### O que já existe
- `rdstation_crm.py` — 14 ações (contacts, deals, pipelines, tasks, organizations)
- `rdstation_marketing.py` — 13 ações (contacts, segments, workflows, emails, analytics)
- Ambos registrados no `AgentRegistry`
- Auth por API Key (sem necessidade de OAuth)
- `validate_credentials()` implementado em ambos

### Passos para ativar

1. **Adicionar ao `USER_ALLOWED_PROVIDERS`** no `.env` de produção:
   ```
   USER_ALLOWED_PROVIDERS=asaas,mercadopago,google_calendar,contaazul,rdstation_crm,rdstation_marketing
   ```

2. **Adicionar labels no connect flow** (`connect.py`):
   - Verificar se `rdstation_crm` e `rdstation_marketing` já estão no `PROVIDER_LABELS`
   - Verificar first-win queries

3. **Adicionar cards na landing page** (frontend `page.tsx`):
   - Logo + descrição + exemplos de uso

4. **Testar E2E** com conta real:
   - Criar conta trial no RD Station
   - Gerar API Key
   - Conectar via WhatsApp (onboarding ou "configurar rdstation")
   - Testar: listar contatos, criar deal, ver pipeline, ver emails

### Riscos
- Nenhum bloqueio técnico
- API Key não expira (sem necessidade de refresh)

---

## 2. MercadoPago Point (Maquininha)

**Status:** 2 ações já implementadas. Reutiliza token OAuth existente do MercadoPago.

### O que já existe
- `list_point_devices` — lista maquininhas conectadas
- `get_point_sales` — vendas via Point (filtra por `operation_type=pos_payment`)
- Mesmo token OAuth do MercadoPago (sem config adicional)
- Base URL: `https://api.mercadopago.com`

### Endpoints a implementar

| Action | Method | Path | Categoria |
|---|---|---|---|
| `create_point_payment` | POST | `/point/integration-api/devices/{deviceId}/payment-intents` | create |
| `get_payment_intent` | GET | `/point/integration-api/payment-intents/{paymentIntentId}` | read |
| `cancel_payment_intent` | DELETE | `/point/integration-api/devices/{deviceId}/payment-intents/{paymentIntentId}` | modify |
| `change_device_mode` | PATCH | `/point/integration-api/devices/{deviceId}` | modify |

### Detalhes dos endpoints

#### create_point_payment
```
POST /point/integration-api/devices/{deviceId}/payment-intents
Body: {
  "amount": 1500,           // centavos (R$15,00)
  "description": "Venda #123",
  "external_reference": "order-456",
  "print_on_terminal": true
}
Response: { "id": "...", "state": "OPEN", "device_id": "..." }
```

#### get_payment_intent
```
GET /point/integration-api/payment-intents/{paymentIntentId}
Response: {
  "id": "...",
  "state": "FINISHED",  // OPEN, FINISHED, CANCELED, ERROR
  "amount": 1500,
  "payment": { "id": "..." }
}
Rate limit: 1 req/segundo (usar para consulta pontual, não polling)
```

#### cancel_payment_intent
```
DELETE /point/integration-api/devices/{deviceId}/payment-intents/{paymentIntentId}
Response: { "id": "..." }
Constraint: Só funciona enquanto status é OPEN (antes de ir pro terminal)
```

#### change_device_mode
```
PATCH /point/integration-api/devices/{deviceId}
Body: { "operating_mode": "PDV" }  // PDV = integrado, STANDALONE = independente
Note: Dispositivo precisa ser reiniciado após mudança
```

### Passos para implementar

1. **Adicionar capabilities em `mercadopago.py`** — 4 novos entries em `get_capabilities()`
2. **Implementar handlers** — 4 métodos: `_create_point_payment`, `_get_payment_intent`, `_cancel_payment_intent`, `_change_device_mode`
3. **Testar em sandbox** — usar header `x-test-scope: sandbox` (não precisa maquininha física)
4. **Atualizar CAPABILITIES.md** e docs

### Considerações
- Valor em centavos (1500 = R$15,00) — precisa converter na description do tool
- Sem webhook próprio configurável via API — precisa configurar no painel MP
- Refund usa o mesmo endpoint de refund online (`POST /v1/payments/{id}/refunds`)
- Não precisa de nenhuma nova variável de ambiente

### Riscos
- Baixo risco técnico (mesmo token, mesma base URL)
- Sem maquininha física, teste limitado ao sandbox

---

## 3. Stone (Avaliação — Prioridade Futura)

**Status:** Pesquisa concluída. Requer parceria comercial com Stone.

### Cenário

Stone não tem API self-service. São 5 APIs separadas, cada uma com auth diferente:

| API | Auth | Uso principal |
|---|---|---|
| Connect (POS) | Basic Auth + partner key | Enviar pagamento para maquininha |
| Conciliation | OAuth2 (senha AES encrypted) | Histórico de transações |
| OpenBank | JWT + RSA 4096 | Banking, Pix, saldo |
| Online | mTLS + XML | Sub-adquirente (não aplicável) |
| BaaS | API Key | White-label banking |

### Bloqueios

1. **Registro como parceiro obrigatório** — precisa entrar no Programa de Parcerias Stone
2. **Sem sandbox no Connect API** — só ambiente de produção
3. **Auth complexo** — cada API tem mecanismo diferente
4. **Refunds não disponíveis via API** (Connect) — só no terminal ou portal
5. **Conciliation usa AES CBC PKCS7** para encriptar senha — complexidade adicional

### Caminho recomendado

1. **Preencher formulário** de parceiro Stone: https://sdkpos.stone.com.br/docs/quero-ser-parceiro-stone
2. **Aguardar aprovação** e receber credenciais
3. **Priorizar Conciliation API** — read-only, similar ao analytics do MercadoPago
4. **Depois Connect API** — para interação com maquininhas
5. **OpenBank opcional** — se clientes usarem conta Stone

### Decisão necessária
- Entrar em contato com Stone para iniciar processo de parceria? (timeline: 2-4 semanas)
- Priorizar Conciliation (leitura) ou Connect (comandos na maquininha)?

---

## Cronograma sugerido

```
Semana 1:
  ├─ RD Station: ativar em produção (config + teste)
  └─ MercadoPago Point: implementar 4 endpoints

Semana 2:
  ├─ MercadoPago Point: testes sandbox + deploy
  ├─ Stone: iniciar contato comercial
  └─ Documentação e CAPABILITIES.md atualizado

Semana 3+:
  └─ Stone: aguardar aprovação, implementar quando credenciais chegarem
```
