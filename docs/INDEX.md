# StackPilot — Documentação

**Última atualização:** Mar 2026

---

## Arquitetura Técnica

Documentação do sistema atual em produção.

| Documento | Descrição |
|-----------|-----------|
| [architecture/ARCHITECTURE.md](architecture/ARCHITECTURE.md) | Visão geral do sistema: componentes, stack, modelo de dados, segurança |
| [architecture/API_AGENTS_ARCHITECTURE.md](architecture/API_AGENTS_ARCHITECTURE.md) | Interface dos agentes, agentes disponíveis, como criar novos |
| [architecture/backend_flow.md](architecture/backend_flow.md) | Fluxo completo de uma requisição (sequence diagram Mermaid) |
| [architecture/agentic_loop_design.md](architecture/agentic_loop_design.md) | Design doc do AgenticLoop multi-turn — análise de alternativas e decisão |
| [architecture/memory_design.md](architecture/memory_design.md) | Arquitetura de memória do assistente — short-term (histórico de conversa) e long-term (MEMORY.md, roadmap) |
| [architecture/eval_flow.md](architecture/eval_flow.md) | Arquitetura do sistema de evals (sandbox + mock) |
| [architecture/analytics_and_feedback_design.md](architecture/analytics_and_feedback_design.md) | Analytics (PostHog), funnel tracking, feedback proativo e Slack |
| [architecture/INTERNAL_AGENTS_ARCHITECTURE.md](architecture/INTERNAL_AGENTS_ARCHITECTURE.md) | Arquitetura de Internal Agents — agentes sem credenciais externas |
| [architecture/query_trace_audit_design.md](architecture/query_trace_audit_design.md) | Design do sistema de auditoria por traces (QueryTrace) — decisões, schema, complementaridade |
| [architecture/FEEDBACK_REFACTORING_PLAN.md](architecture/FEEDBACK_REFACTORING_PLAN.md) | Plano de refatoração: feedback → FeedbackAgent (internal agent) |

---

## Guias Operacionais

| Documento | Descrição |
|-----------|-----------|
| [guides/DEPLOY.md](guides/DEPLOY.md) | Deploy em produção com Docker + Nginx |
| [guides/WHATSAPP_SETUP_GUIDE.md](guides/WHATSAPP_SETUP_GUIDE.md) | Configurar canal WhatsApp (360dialog, Twilio, Meta Cloud API) |
| [guides/GOOGLE_CALENDAR_SETUP.md](guides/GOOGLE_CALENDAR_SETUP.md) | Configurar integração Google Calendar (OAuth) |

---

## Roadmap & Planejamento

| Documento | Descrição |
|-----------|-----------|
| [roadmap/ROADMAP.md](roadmap/ROADMAP.md) | Roadmap geral de versões |
| [roadmap/PIVOT_ROADMAP.md](roadmap/PIVOT_ROADMAP.md) | Pivot para plataforma multicanal — detalhes do sistema de canais e WhatsApp |
| [roadmap/WAVE1_EXECUTION_PLAN.md](roadmap/WAVE1_EXECUTION_PLAN.md) | Plano de execução Wave 1 (Fev 2026) |
| [roadmap/MVP.md](roadmap/MVP.md) | Escopo do MVP |
| [roadmap/V1.md](roadmap/V1.md) | Planejamento V1 |
| [roadmap/V2.md](roadmap/V2.md) | Planejamento V2 |
| [roadmap/V3.md](roadmap/V3.md) | Planejamento V3 |

---

## Histórico

Documentos arquivados — superados pela implementação atual, mantidos para referência.

| Documento | Descrição |
|-----------|-----------|
| [historical/ARCHITECTURE_MVP_PROPOSAL_NOV2024.md](historical/ARCHITECTURE_MVP_PROPOSAL_NOV2024.md) | Proposta de arquitetura MVP (Nov 2024) — anterior à implementação real |

---

## Integrações

Documentação completa por integração, incluindo setup, capabilities e troubleshooting.

| Documento | Descrição |
|-----------|-----------|
| [integrations/INDEX.md](integrations/INDEX.md) | Mapa completo de todas as integrações (status, auth, categoria) |
| [integrations/ROADMAP.md](integrations/ROADMAP.md) | Plano executivo — Leva 2 (RD Station, MP Point, Stone) |
| [integrations/asaas.md](integrations/asaas.md) | Asaas — gateway de pagamento (API Key) |
| [integrations/mercadopago.md](integrations/mercadopago.md) | MercadoPago — gateway de pagamento (OAuth) |
| [integrations/google-calendar.md](integrations/google-calendar.md) | Google Calendar — agenda (OAuth) |
| [integrations/contaazul.md](integrations/contaazul.md) | Conta Azul — ERP financeiro (OAuth) |
| [integrations/pagseguro.md](integrations/pagseguro.md) | PagSeguro/PagBank — pagamentos (OAuth/API Key) |
| [integrations/rdstation-crm.md](integrations/rdstation-crm.md) | RD Station CRM — vendas e pipeline (API Key) |
| [integrations/rdstation-marketing.md](integrations/rdstation-marketing.md) | RD Station Marketing — automação (API Key) |
| [integrations/mercadopago-point.md](integrations/mercadopago-point.md) | MercadoPago Point — maquininha (planejada) |
| [integrations/stone.md](integrations/stone.md) | Stone — maquininha + banking (avaliação) |

---

## Funcionalidades Principais

### Atendimento Multicanal
- **WhatsApp** — Via Meta Cloud API (modelo BYOP)
- Base de conhecimento com upload de documentos (PDF, XLSX, TXT)
- IA configurável por workspace (prompt, políticas de ação, limites)
- Transcrição de áudio (WhatsApp voice messages)

### Integrações Ativas
- **Financeiro:** Asaas, MercadoPago, PagSeguro, Conta Azul
- **Produtividade:** Google Calendar
- **CRM/Marketing:** RD Station CRM, RD Station Marketing (implementadas, não liberadas)
- **Comunicação:** Email (SendGrid), Slack
- **POS/Maquininha:** MercadoPago Point (parcial), Stone (avaliação)
