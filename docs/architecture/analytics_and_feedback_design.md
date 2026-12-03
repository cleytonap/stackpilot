# Design Document: Analytics, Funnel Tracking e Feedback

**Autor:** Claude
**Data:** 2026-03-18
**Status:** Implementado
**Revisores:** StackPilot Contributors

---

## 1. Contexto e Problema

### 1.1 Situação

O StackPilot está entrando em fase de beta com usuários reais. Para tomar decisões de produto baseadas em dados, precisamos responder três perguntas fundamentais:

1. **As pessoas que descobrem o StackPilot têm interesse real em testar?**
2. **Quem testa consegue ativar e usar de forma independente?**
3. **Quem ativa volta a usar nos dias seguintes?**

### 1.2 Desafios

- O funil inteiro acontece no **WhatsApp** (backend), não no browser — ferramentas web como GA4 ou Mixpanel não capturam a jornada principal
- Não queremos "inchar" o sistema do StackPilot com tabelas de métricas e dashboards internos
- A solução de analytics deve ser **desacoplada** — trocar de provider sem mudar código do produto
- Feedback qualitativo precisa chegar ao time em tempo real, sem ser inconveniente para o usuário

---

## 2. Decisões de Arquitetura

### 2.1 Analytics: PostHog via Ports & Adapters

**Decisão:** Usar PostHog como provider externo, acessado exclusivamente por uma camada de abstração interna.

**Alternativas consideradas:**

| Abordagem | Prós | Contras |
|-----------|------|---------|
| Internalizar no BD + Metabase | Zero dependência externa | Precisa construir funnel/retention/cohorts do zero; infla o schema |
| PostHog direto (sem abstração) | Rápido de implementar | Lock-in; `import posthog` espalhado pelo código |
| **PostHog via Ports & Adapters** | Desacoplado; troca de provider em 1 arquivo | Uma camada a mais |

**Justificativa:** A abstração adiciona ~50 linhas de código mas garante que nenhum arquivo do produto importe `posthog` diretamente. Se amanhã migrarmos para Amplitude ou Mixpanel, só o adapter muda.

### 2.2 Feedback: Mensagem Delayed + Slack

**Decisão:** Enviar pedido de feedback como mensagem separada no WhatsApp após 30 minutos de inatividade, com notificação via Slack webhook.

**Alternativas consideradas:**

| Abordagem | Prós | Contras |
|-----------|------|---------|
| Anexar à resposta da IA na Nª mensagem | Simples | Interrompe o fluxo ativo; irritante |
| Anexar quando usuário volta após inatividade | Não interrompe | Depende do retorno do usuário; pode nunca coletar |
| **Mensagem separada após inatividade** | Natural ("ei, antes que eu esqueça"); dentro da janela 24h (sem custo); coleta mesmo se o usuário não voltar | Precisa de background task com delay |

**Justificativa:** A mensagem delayed simula o comportamento humano de "lembrar de perguntar" e aproveita a janela de 24h do WhatsApp (sem custo de template). Se o usuário mandou outra mensagem durante o delay, o envio é cancelado.

### 2.3 Signup Source: Campo no BD (não só analytics)

**Decisão:** Manter `signup_source` como campo no modelo `Contact`, além de enviar ao PostHog.

**Justificativa:** O dado é útil para o produto (segmentar atendimento, personalizar onboarding futuro), não apenas para analytics. Um campo no BD é mais confiável que depender exclusivamente de um serviço externo.

---

## 3. Arquitetura

### 3.1 Camada de Analytics

```
Código do produto              Abstração                 Provider
─────────────────              ─────────                 ────────
owner_handler.py    ─┐
onboarding_service  ─┤     analytics/protocol.py
connect.py          ─┼──→  analytics/__init__.py ──→  PostHogAdapter ──→ PostHog Cloud
oauth.py            ─┤     (get_analytics())              ou
tool_executor.py    ─┤                                 NoopAdapter (dev/test)
feedback_service    ─┘
```

**Interface (`AnalyticsPort`):**
```python
class AnalyticsPort(Protocol):
    def track(self, event, *, user_id=None, properties=None) -> None: ...
    def identify(self, user_id, *, traits=None) -> None: ...
    def shutdown(self) -> None: ...
```

**Regras:**
- Todo método é fire-and-forget (try/except interno, nunca levanta exceção)
- Singleton inicializado no lifespan do FastAPI (`init_analytics()` / `close_analytics()`)
- `NoopAdapter` ativa quando `POSTHOG_API_KEY` não está configurado
- PostHog SDK batcha eventos internamente (capture é non-blocking)

### 3.2 Eventos do Funil

```
contact_created → onboarding_started → onboarding_completed → integration_connected → action_success → message_sent
```

| Evento | Arquivo | Quando dispara |
|--------|---------|----------------|
| `contact_created` | `owner_handler.py` | Primeiro contato ou contato resetado (state = "new") |
| `onboarding_started` | `onboarding_service.py` | Início do onboarding (Flow ou texto) |
| `identify` | `onboarding_service.py` | User criado — associa phone ao user_id |
| `onboarding_completed` | `onboarding_service.py` | Transição para state COMPLETED (via `_set_state`) |
| `integration_connected` | `connect.py` + `oauth.py` | API key validada ou OAuth callback bem-sucedido |
| `action_success` | `tool_executor.py` | Execução de tool com status=success |
| `message_sent` | `owner_handler.py` | Resposta da IA enviada ao usuário |
| `feedback_received` | `feedback_service.py` | Usuário responde com nota 1-5 |

### 3.3 Rastreamento de Origem (signup_source)

Links do site enviam mensagem pré-preenchida ao WhatsApp:

```
wa.me/5511999990000?text=Vim%20pelo%20site%20—%20quero%20testar%20o%20StackPilot!
```

O `OwnerBotHandler._parse_signup_source()` extrai a origem da primeira mensagem:

| Texto contém | signup_source |
|-------------|---------------|
| "site" | `site` |
| "instagram" | `instagram` |
| "linkedin" | `linkedin` |
| "indicad" | `indicacao` |
| (outro) | `direct` |

O valor é salvo em `Contact.signup_source` e enviado como property do `contact_created` no PostHog, permitindo segmentar o funil por canal de aquisição.

### 3.4 Feedback Proativo

```
Usuário interage normalmente
        ↓
Bot responde (processo normal)
        ↓
Background task agendado: asyncio.sleep(30 min)
        ↓
Após 30 min, verifica:
├── Usuário mandou msg nesse tempo? → Cancela
├── Feedback pendente? → Cancela
└── Inativo? → Envia mensagem separada:
      "💬 Ei! De 1 a 5, como está sendo sua experiência?"
        ↓
Usuário responde "4 muito prático"
        ↓
Salva: BD (user_feedbacks) + PostHog + Slack
```

**Condições para elegibilidade:**
1. Onboarding completo (`contact.user_id` preenchido)
2. Mínimo de 5 mensagens enviadas
3. 14+ dias desde último feedback ou pergunta

**Feedback espontâneo:** A qualquer momento, o usuário pode mandar `feedback 5 muito bom!`.

**Estado controlado via `contact.collected_data`:**
- `feedback_pending: true/false` — há pergunta pendente de resposta
- `feedback_asked_at: ISO datetime` — quando a última pergunta foi enviada
- `last_feedback_at: ISO datetime` — quando o último feedback foi dado

### 3.5 Frontend (PostHog JS)

Componente `PostHogProvider` inicializa `posthog-js` no client-side para:
- Pageviews automáticos (captura visitas ao site)
- Autocapture de cliques (CTAs, botões)

Ativa apenas quando `NEXT_PUBLIC_POSTHOG_KEY` está configurado. Usa dynamic import para não impactar o bundle quando desabilitado.

---

## 4. Modelo de Dados

### 4.1 Campo novo em Contact

```sql
ALTER TABLE contacts ADD COLUMN signup_source VARCHAR(50);
```

### 4.2 Tabela user_feedbacks

```sql
CREATE TABLE user_feedbacks (
    id          SERIAL PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    rating      INTEGER NOT NULL,  -- 1-5
    comment     TEXT,
    trigger     VARCHAR(50) DEFAULT 'proactive',  -- 'proactive' | 'user_initiated'
    created_at  TIMESTAMP DEFAULT NOW()
);
```

### 4.3 Migrações

- `20260318_funnel_tracking_fields` — `signup_source` no contacts
- `20260318_user_feedbacks` — tabela user_feedbacks

---

## 5. Configuração

### Backend (.env)

```bash
POSTHOG_API_KEY=phc_xxx          # Habilita PostHog; vazio = NoopAdapter
POSTHOG_HOST=https://us.i.posthog.com  # Default US; mudar para EU se necessário
SLACK_FEEDBACK_WEBHOOK_URL=https://hooks.slack.com/services/xxx  # Opcional
```

### Frontend (.env)

```bash
NEXT_PUBLIC_POSTHOG_KEY=phc_xxx  # Mesmo project API key do backend
NEXT_PUBLIC_POSTHOG_HOST=https://us.i.posthog.com
```

### docker-compose.prod.yml

As variáveis devem estar listadas explicitamente no compose (não são passadas automaticamente do `.env`):

```yaml
backend:
  environment:
    - POSTHOG_API_KEY=${POSTHOG_API_KEY:-}
    - POSTHOG_HOST=${POSTHOG_HOST:-https://us.i.posthog.com}
    - SLACK_FEEDBACK_WEBHOOK_URL=${SLACK_FEEDBACK_WEBHOOK_URL:-}

frontend:
  build:
    args:
      - NEXT_PUBLIC_POSTHOG_KEY=${NEXT_PUBLIC_POSTHOG_KEY:-}
      - NEXT_PUBLIC_POSTHOG_HOST=${NEXT_PUBLIC_POSTHOG_HOST:-https://us.i.posthog.com}
```

---

## 6. Estrutura de Arquivos

### Criados

| Arquivo | Propósito |
|---------|-----------|
| `backend/app/services/analytics/__init__.py` | Factory singleton |
| `backend/app/services/analytics/protocol.py` | Interface `AnalyticsPort` |
| `backend/app/services/analytics/posthog_adapter.py` | Implementação PostHog |
| `backend/app/services/analytics/noop_adapter.py` | No-op para dev/test |
| `backend/app/services/feedback_service.py` | Persiste feedback + Slack |
| `backend/app/models/user_feedback.py` | Modelo UserFeedback |
| `frontend/src/components/PostHogProvider.tsx` | PostHog JS wrapper |

### Modificados

| Arquivo | Mudança |
|---------|---------|
| `backend/app/core/config.py` | Settings: POSTHOG_API_KEY, POSTHOG_HOST, SLACK_FEEDBACK_WEBHOOK_URL |
| `backend/app/main.py` | Lifecycle: init_analytics / close_analytics |
| `backend/app/models/contact.py` | Campo signup_source |
| `backend/app/channels/owner/owner_handler.py` | signup_source parsing, eventos, feedback proativo com delay |
| `backend/app/channels/onboarding_service.py` | Eventos onboarding_started/completed, identify |
| `backend/app/api/v1/endpoints/connect.py` | Evento integration_connected |
| `backend/app/api/v1/endpoints/oauth.py` | Evento integration_connected (3 providers × 2 flows) |
| `backend/app/orchestrator/tool_executor.py` | Evento action_success |
| `backend/app/api/v1/endpoints/admin.py` | Endpoint GET /admin/feedbacks |
| `frontend/src/app/page.tsx` | WA_LINK com source, CNPJ no footer, login → CTA |
| `frontend/src/app/pricing/page.tsx` | Idem |
| `frontend/src/app/layout.tsx` | PostHogProvider |
| `docker-compose.prod.yml` | Env vars para analytics |

---

## 7. PostHog: Dashboard Recomendado

### Funnel de Ativação
```
Step 1: contact_created
Step 2: onboarding_started
Step 3: onboarding_completed
Step 4: integration_connected
Step 5: action_success
```
- Breakdown by: `signup_source`
- Conversion window: 14 dias

### Retention
- Returning event: `message_sent`
- On date of first: `onboarding_completed`
- Período: Week

### North Star (Trends)
- Event: `action_success`, contagem por semana, unique users

---

## 8. Considerações

### Identidade no PostHog

Antes do onboarding, o distinct_id é o **número de telefone** (ex: "5511999990000"). Após criar o User, o `identify()` associa o user_id ao phone, unificando a pessoa no PostHog. Isso é essencial para que o funnel conecte `contact_created` (phone) com `action_success` (user_id).

### Testes

- Sem `POSTHOG_API_KEY`: `NoopAdapter` ativa automaticamente — zero impacto nos testes
- 361 testes passando após todas as mudanças
- Admin reset (`reset-phone` e `reset-onboarding`) limpa `signup_source` para permitir re-testes limpos

### Custos

- **PostHog Cloud free tier:** 1M eventos/mês — suficiente para beta
- **WhatsApp:** Feedback enviado dentro da janela de 24h — sem custo de template
- **Slack webhook:** Gratuito
