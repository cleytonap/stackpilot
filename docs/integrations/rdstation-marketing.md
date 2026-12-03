# RD Station Marketing

**Status:** Implementada (não liberada para usuários) | **Auth:** API Key | **Categoria:** Marketing

## Visão geral

RD Station Marketing é a plataforma de automação de marketing da RD Station (Totvs). Gerencia leads, segmentações, workflows, landing pages, emails e funil de marketing.

## Autenticação

- **Tipo:** API Key (private token)
- **Header:** `Authorization: Bearer {api_token}`
- **Base URL:** `https://api.rd.services`
- **Obtenção:** Painel RD Station → Configurações → Tokens

## Configuração no StackPilot

**Variáveis de ambiente:** Nenhuma necessária (API Key fornecida pelo usuário).

**Para ativar:**
1. Adicionar `rdstation_marketing` ao `USER_ALLOWED_PROVIDERS` no `.env`
2. Deploy

## Capabilities (13 ações)

### Read (10 ações)
| Action | Descrição |
|---|---|
| `get_contact_by_email` | Busca lead por email |
| `get_contact_by_uuid` | Busca lead por UUID |
| `list_segmentations` | Listas/segmentos de marketing |
| `get_segmentation_contacts` | Leads de um segmento com paginação |
| `list_workflows` | Fluxos de automação |
| `list_fields` | Campos padrão e customizados |
| `list_landing_pages` | Landing pages com contagem de conversões |
| `list_popups` | Pop-ups configurados |
| `list_emails` | Emails enviados/agendados com métricas |
| `get_analytics_funnel` | Estatísticas do funil por período |
| `get_marketing_summary` | Dashboard geral de marketing |

### Create/Modify (2 ações)
| Action | Descrição |
|---|---|
| `update_contact` | Atualiza lead por email (campos, tags) |
| `create_conversion` | Registra evento de conversão (email, identificador, campos) |

## Exemplos de uso via WhatsApp

- "Quantos leads entraram essa semana?"
- "Me mostra o funil de marketing do último mês"
- "Quais landing pages convertem mais?"
- "Buscar lead fulano@empresa.com"
- "Quais workflows de automação estão ativos?"
