# Integrações StackPilot

Mapa completo de todas as integrações — ativas, em desenvolvimento e planejadas.

## Status Geral

| Integração | Status | Auth | Categoria | Doc |
|---|---|---|---|---|
| [Asaas](asaas.md) | Ativa | API Key | Financeiro | [asaas.md](asaas.md) |
| [MercadoPago](mercadopago.md) | Ativa | OAuth 2.0 | Financeiro | [mercadopago.md](mercadopago.md) |
| [Google Calendar](google-calendar.md) | Ativa | OAuth 2.0 | Agenda | [google-calendar.md](google-calendar.md) |
| [Conta Azul](contaazul.md) | Ativa | OAuth 2.0 | ERP | [contaazul.md](contaazul.md) |
| [PagSeguro](pagseguro.md) | Ativa | OAuth 2.0 / API Key | Financeiro | [pagseguro.md](pagseguro.md) |
| [RD Station CRM](rdstation-crm.md) | Implementada (não liberada) | API Key | CRM | [rdstation-crm.md](rdstation-crm.md) |
| [RD Station Marketing](rdstation-marketing.md) | Implementada (não liberada) | API Key | Marketing | [rdstation-marketing.md](rdstation-marketing.md) |
| [MercadoPago Point](mercadopago-point.md) | Planejada | OAuth 2.0 (reusa MP) | POS/Maquininha | [mercadopago-point.md](mercadopago-point.md) |
| [Stone](stone.md) | Avaliação | Vários | POS/Maquininha | [stone.md](stone.md) |
| [Slack](slack.md) | Interna | OAuth 2.0 | Comunicação | [slack.md](slack.md) |
| [Email](email.md) | Interna | SendGrid API Key | Comunicação | [email.md](email.md) |

## Plano Executivo — Leva 2

Ver [ROADMAP.md](ROADMAP.md) para o plano detalhado de priorização e execução.

## Arquitetura

Toda integração segue o padrão `BaseAgent`:
- `get_capabilities()` — declara ações com categoria (read/create/modify/delete)
- `execute_action()` — executa a ação contra a API do provider
- `validate_credentials()` — testa se as credenciais são válidas
- `to_tools()` — gera automaticamente o schema de tools para o LLM

Ver [API_AGENTS_ARCHITECTURE.md](../architecture/API_AGENTS_ARCHITECTURE.md) para detalhes.
