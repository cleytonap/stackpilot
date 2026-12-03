# RD Station CRM

**Status:** Implementada (não liberada para usuários) | **Auth:** API Key | **Categoria:** CRM

## Visão geral

RD Station CRM é o CRM de vendas da RD Station (Totvs). Gerencia contatos, oportunidades (deals), pipelines, tarefas e organizações.

## Autenticação

- **Tipo:** API Key (token fixo)
- **Header:** `Token token={api_key}`
- **Base URL:** `https://crm.rdstation.com/api/v1`
- **Obtenção:** Painel RD Station CRM → Configurações → Extensões → Token da API

## Configuração no StackPilot

**Variáveis de ambiente:** Nenhuma necessária (API Key fornecida pelo usuário).

**Para ativar:**
1. Adicionar `rdstation_crm` ao `USER_ALLOWED_PROVIDERS` no `.env`
2. Deploy

## Capabilities (14 ações)

### Read (9 ações)
| Action | Descrição |
|---|---|
| `list_contacts` | Leads com filtro por nome/email, paginação |
| `get_contact` | Detalhes de um contato por ID |
| `list_deals` | Oportunidades com filtro (stage, win status, responsável) |
| `get_deal` | Detalhes de uma oportunidade |
| `list_deal_pipelines` | Funis de vendas com etapas |
| `list_deal_stages` | Etapas de um funil específico |
| `list_organizations` | Empresas/organizações cadastradas |
| `list_tasks` | Tarefas com filtro (concluídas, tipo) |
| `get_summary` | Dashboard: totais de contatos, deals, tarefas pendentes |

### Create (4 ações)
| Action | Descrição |
|---|---|
| `create_contact` | Cria lead (nome, email, telefone, cargo, redes sociais, notas) |
| `create_deal` | Cria oportunidade (nome, etapa, contato, valor, data) |
| `create_organization` | Cria empresa (nome) |
| `create_task` | Cria tarefa (assunto, tipo, data, vinculada a deal/contato) |

### Modify (1 ação)
| Action | Descrição |
|---|---|
| `update_contact` | Atualiza campos do contato |

## Exemplos de uso via WhatsApp

- "Quantos leads tenho no CRM?"
- "Quais oportunidades estão na etapa de proposta?"
- "Criar lead Maria Silva, email maria@empresa.com"
- "Me mostra um resumo do pipeline de vendas"
- "Quais tarefas estão pendentes?"
