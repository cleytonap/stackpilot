# StackPilot — Inventário Completo de Capacidades

> Documento de referência: tudo que o sistema faz (e pode fazer) no estágio atual.
> Atualizado em: 2026-03-25

---

## Visão Geral

O StackPilot é um assistente de IA multicanal (WhatsApp + web) que conecta o dono de uma PME brasileira às suas ferramentas de negócio via linguagem natural. O usuário conversa no WhatsApp (texto ou áudio) e a IA executa ações reais nas APIs dos provedores conectados.

**Integrações disponíveis para beta:**
- Asaas (pagamentos)
- Mercado Pago (pagamentos — OAuth + Sandbox)
- Google Calendar (agenda)
- Conta Azul (ERP financeiro — OAuth)

**Integrações adicionais (disponíveis para admins/dev):**
- PagSeguro / PagBank, RD Station CRM, RD Station Marketing, Slack, Email

**Total de ações discretas: 100+** (72 leitura, 22 criação, 5 modificação, 1 exclusão) em 11 agentes.

---

## 1. Jornada do Usuário (WhatsApp)

### 1.1 Onboarding

O usuário envia a primeira mensagem para o WhatsApp do StackPilot e inicia o fluxo:

| Etapa | O que acontece |
|-------|----------------|
| Boas-vindas | Mensagem de apresentação com opções |
| Nome | Usuário informa seu nome |
| Email | Usuário informa seu email (cria conta automaticamente) |
| Empresa | Pergunta opcional sobre nome da empresa |
| Menu de integrações | Dinâmico: botões interativos (top 3) + lista completa por texto |
| Conexão | Link seguro (válido 30 min) para inserir credencial ou autorizar OAuth |
| Confirmação proativa | Após conectar, IA busca dados reais e envia resumo no WhatsApp |

**O menu de integrações é dinâmico** — mostra apenas os provedores configurados em `USER_ALLOWED_PROVIDERS`. Os 3 primeiros aparecem como botões interativos do WhatsApp, os demais como opções numéricas.

**Alternativas no onboarding:**
- Usuário já tem conta: informa email, recebe código de 6 dígitos, vincula
- Usuário quer pular: diz "depois" e completa sem integração
- Pode conectar mais integrações a qualquer momento via conversa

### 1.2 Mensagens de áudio

O StackPilot transcreve automaticamente mensagens de áudio do WhatsApp usando OpenAI Whisper:

```
Áudio WhatsApp → WhatsApp Cloud API (download) → Whisper API → Texto
  → Processamento normal (mesmo fluxo de texto)
```

- Limite de tamanho: 25MB
- Idioma padrão: pt-BR
- Suporta formatos: OGG/Opus (padrão WhatsApp), MP3, WAV, M4A

### 1.3 Uso contínuo

Após onboarding, qualquer mensagem (texto ou áudio) no WhatsApp é processada pela IA:

```
Mensagem WhatsApp → OwnerBotHandler → QueryOrchestrator
  → AgenticLoop (até 5 turnos de tool calls)
    → ToolExecutor → ActionGuard → Agent → API externa
  → Resposta verificada → WhatsApp
```

---

## 2. Asaas — Gestão de Cobranças

> **Auth:** API Key | **Categoria:** Pagamentos | **11 ações**

### Consultas (sem confirmação)

| Ação | O que o usuário pode pedir | Exemplos |
|------|---------------------------|----------|
| **Saldo** | Ver saldo disponível e a receber | "Qual meu saldo?", "Quanto tenho disponível?" |
| **Listar clientes** | Ver clientes cadastrados, filtrar por data | "Quantos clientes tenho?", "Clientes cadastrados este mês" |
| **Detalhes de cliente** | Buscar dados completos de um cliente | "Dados do cliente João Silva" |
| **Listar cobranças** | Ver cobranças por status, data, cliente | "Cobranças pendentes", "Pagamentos recebidos hoje" |
| **Detalhes de cobrança** | Ver dados completos de uma cobrança | "Status do pagamento ABC" |
| **Estatísticas** | Resumo financeiro por período | "Resumo do mês", "Receita desta semana" |
| **Listar faturas** | Ver faturas emitidas, filtrar por status | "Faturas pendentes", "Faturas do cliente X" |
| **Detalhes de fatura** | Dados completos de uma fatura | "Detalhes da fatura XYZ" |

### Ações com confirmação

| Ação | O que o usuário pode pedir | Confirmação |
|------|---------------------------|-------------|
| **Criar cliente** | Cadastrar novo cliente com CPF/CNPJ | "Posso cadastrar o cliente João Silva (CPF 123...)?" |
| **Criar cobrança** | Gerar boleto, PIX ou cartão | "Posso criar cobrança de R$ 150,00 (Mensalidade)?" |
| **Cancelar cobrança** | Cancelar cobrança pendente ou vencida | "Deseja realmente cancelar esta cobrança?" |

---

## 3. Mercado Pago — Pagamentos e Cobranças

> **Auth:** OAuth 2.0 (produção) ou API Key (sandbox) | **Categoria:** Pagamentos | **11 ações**

### Consultas (sem confirmação)

| Ação | O que o usuário pode pedir | Exemplos |
|------|---------------------------|----------|
| **Saldo** | Saldo disponível e total | "Meu saldo no MercadoPago", "Quanto tenho no MP?" |
| **Listar pagamentos** | Pagamentos por status e data | "Pagamentos aprovados esta semana", "Vendas de hoje no MP" |
| **Detalhes de pagamento** | Dados completos de um pagamento | "Detalhes do pagamento 12345" |
| **Maquininhas Point** | Lista dispositivos vinculados | "Quais maquininhas Point tenho?" |
| **Vendas Point** | Vendas por período e dispositivo | "Quanto vendi na maquininha?" |
| **Listar clientes** | Clientes cadastrados | "Meus clientes no MercadoPago" |
| **Resumo diário** | Total, quantidade, ticket médio | "Como foram as vendas hoje no MP?" |
| **Info da conta** | Dados cadastrais da conta | "Informações da minha conta MercadoPago" |

### Ações com confirmação

| Ação | O que o usuário pode pedir | Confirmação |
|------|---------------------------|-------------|
| **Criar QR Code** | QR Code PIX para pagamento | "Posso criar QR Code de R$ 50?" |
| **Criar link de pagamento** | Checkout compartilhável | "Posso gerar link de R$ 200?" |
| **Reembolsar pagamento** | Estorno total ou parcial | "Posso estornar o pagamento 12345?" |

---

## 4. Conta Azul — ERP Financeiro

> **Auth:** OAuth 2.0 (via Cognito) | **Categoria:** ERP/Financeiro | **17 ações**

### Consultas (sem confirmação)

| Ação | O que o usuário pode pedir | Exemplos |
|------|---------------------------|----------|
| **Listar clientes** | Clientes/fornecedores cadastrados | "Meus clientes no Conta Azul" |
| **Detalhes de cliente** | Dados completos de pessoa | "Dados do fornecedor X" |
| **Listar vendas** | Vendas por período e status | "Vendas deste mês", "Quanto vendi em março?" |
| **Detalhes de venda** | Dados completos de uma venda | "Detalhes da venda 123" |
| **PDF de venda** | Gerar/visualizar PDF de uma venda | "PDF da venda 123" |
| **Contas a receber** | Receitas por vencimento e status | "Contas a receber este mês", "Receitas pendentes" |
| **Contas a pagar** | Despesas por vencimento e status | "Contas a pagar esta semana", "Quanto devo?" |
| **Saldo bancário** | Saldo de contas financeiras | "Qual meu saldo nas contas?" |
| **Listar categorias** | Categorias financeiras (receita/despesa) | "Categorias de despesa" |
| **Notas fiscais (NF-e)** | Notas fiscais de produto | "Notas fiscais de março" |
| **Notas de serviço (NFS-e)** | Notas fiscais de serviço | "Notas de serviço emitidas" |
| **Contratos** | Contratos recorrentes | "Meus contratos ativos" |
| **Vendedores** | Lista de vendedores | "Quais vendedores tenho?" |

### Ações com confirmação

| Ação | O que o usuário pode pedir | Confirmação |
|------|---------------------------|-------------|
| **Criar cliente** | Cadastrar pessoa (cliente/fornecedor) | "Posso cadastrar o cliente Maria?" |
| **Criar venda** | Nova venda com itens | "Posso criar venda de R$ 500?" |
| **Criar conta a receber** | Nova receita/recebível | "Posso lançar receita de R$ 1.000?" |
| **Criar conta a pagar** | Nova despesa/pagável | "Posso lançar despesa de R$ 200?" |

---

## 5. Google Calendar — Gestão de Agenda

> **Auth:** OAuth 2.0 | **Categoria:** Produtividade | **7 ações**

### Consultas

| Ação | O que o usuário pode pedir | Exemplos |
|------|---------------------------|----------|
| **Listar eventos** | Ver compromissos por período | "Meus eventos de amanhã", "Agenda da semana" |
| **Detalhes de evento** | Dados completos (local, participantes) | "Detalhes da reunião de segunda" |
| **Listar calendários** | Ver calendários disponíveis | "Quais calendários tenho?" |
| **Verificar disponibilidade** | Free/busy em um período | "Estou livre na terça às 14h?" |

### Ações com confirmação

| Ação | O que o usuário pode pedir | Confirmação |
|------|---------------------------|-------------|
| **Criar evento** | Agendar compromisso | "Posso agendar 'Reunião com cliente' para terça às 10h?" |
| **Atualizar evento** | Alterar horário, título, local | "Posso mover a reunião para 15h?" |
| **Cancelar evento** | Remover evento (bloqueado por padrão) | Requer política personalizada do workspace |

---

## 6. PagSeguro / PagBank (admin/dev)

> **Auth:** OAuth 2.0 ou API Key | **Categoria:** Pagamentos | **12 ações**

### Consultas

| Ação | Descrição |
|------|-----------|
| **Saldo** | Saldo disponível e bloqueado |
| **Listar transações** | Vendas por status, data, referência |
| **Detalhes de transação** | Dados completos de uma venda |
| **Listar pedidos** | Orders com itens e cobranças |
| **Detalhes de pedido** | Dados completos do pedido |
| **Listar clientes** | Clientes derivados dos pedidos |
| **Resumo diário** | Total de vendas, ticket médio |
| **Listar assinaturas** | Planos recorrentes ativos/suspensos |
| **Detalhes de assinatura** | Dados completos da recorrência |
| **Info da conta** | Dados cadastrais da conta |

### Ações com confirmação

| Ação | Descrição |
|------|-----------|
| **Criar pedido** | Cobrança via boleto, PIX ou cartão |
| **Criar PIX (QR Code)** | QR Code para pagamento instantâneo |
| **Estornar cobrança** | Reembolso total ou parcial |

---

## 7. RD Station CRM (admin/dev)

> **Auth:** API Key | **Categoria:** CRM | **13 ações**

### Consultas

| Ação | Descrição |
|------|-----------|
| **Listar contatos** | Leads com filtro por nome/email |
| **Detalhes de contato** | Dados completos + campos customizados |
| **Listar oportunidades** | Deals no funil de vendas |
| **Detalhes de oportunidade** | Dados completos do deal |
| **Listar pipelines** | Funis de vendas configurados |
| **Listar etapas** | Etapas dos funis |
| **Listar organizações** | Empresas cadastradas |
| **Listar tarefas** | Tarefas pendentes/concluídas |
| **Resumo** | Visão geral do CRM |

### Ações com confirmação

| Ação | Descrição |
|------|-----------|
| **Criar contato** | Novo lead no CRM |
| **Criar oportunidade** | Nova deal no funil |
| **Criar organização** | Nova empresa |
| **Criar tarefa** | Nova tarefa |
| **Atualizar contato** | Editar dados de um lead |

---

## 8. RD Station Marketing (admin/dev)

> **Auth:** API Key | **Categoria:** Marketing | **11 ações**

### Consultas

| Ação | Descrição |
|------|-----------|
| **Buscar lead por email** | Dados + tags + histórico de conversão |
| **Buscar lead por UUID** | Dados completos |
| **Listar segmentações** | Segmentações disponíveis |
| **Leads de segmentação** | Leads dentro de uma segmentação |
| **Listar fluxos** | Automações configuradas |
| **Listar campos** | Campos padrão e customizados |
| **Listar landing pages** | Páginas de captura |
| **Listar popups** | Popups configurados |
| **Listar emails** | Campanhas de email |
| **Funil de analytics** | Métricas do funil |
| **Resumo de marketing** | Visão geral |

### Ações com confirmação

| Ação | Descrição |
|------|-----------|
| **Registrar conversão** | Evento de conversão para um lead |
| **Atualizar lead** | Editar dados + tags |

---

## 9. Slack (admin/dev)

> **Auth:** OAuth 2.0 | **Categoria:** Comunicação | **5 ações**

### Consultas

| Ação | Descrição |
|------|-----------|
| **Listar canais** | Canais do workspace |
| **Buscar mensagens** | Pesquisa por termo |
| **Info de usuário** | Dados de um membro |
| **Listar usuários** | Membros do workspace |

### Ações com confirmação

| Ação | Descrição |
|------|-----------|
| **Enviar mensagem** | Mensagem para canal ou DM |

---

## 10. Email (admin/dev)

> **Auth:** API Key (SendGrid) | **Categoria:** Comunicação | **2 ações**

### Ações com confirmação

| Ação | Descrição |
|------|-----------|
| **Enviar email** | Email individual via SendGrid |
| **Enviar email em massa** | Email para múltiplos destinatários |

---

## 11. Capacidades Cross-Integração

A IA opera em modo agêntico (até 5 turnos de tool calls por query), o que permite combinar ações de diferentes provedores em uma única conversa:

| Cenário | Integrações | Fluxo |
|---------|-------------|-------|
| "Crie um cliente e gere um boleto" | Asaas | create_customer → pega ID → create_payment |
| "Agende uma reunião e avise no Slack" | Calendar + Slack | create_event → send_message |
| "Quanto recebi hoje no Asaas e no MercadoPago?" | Asaas + MercadoPago | get_balance + get_daily_summary |
| "Quanto tenho a receber e a pagar no Conta Azul?" | Conta Azul | list_receivables + list_payables |
| "Registre o lead no RD e crie a oportunidade" | RD Marketing + RD CRM | create_conversion → create_contact → create_deal |
| "Cancele a cobrança do João e avise ele por email" | Asaas + Email | cancel_payment → send_email |
| "Estorne o pagamento e notifique o time" | MercadoPago + Slack | create_refund → send_message |
| "Tenho algo amanhã? Se não, crie uma reunião às 10h" | Calendar | get_free_busy → create_event (condicional) |

### Contexto de sessão (auto-fill)

O ToolExecutor mantém contexto entre tool calls:
- ID do último cliente criado → auto-preenche em `create_payment`
- ID do último calendário listado → auto-preenche em `create_event`
- ID do último pagamento → auto-preenche em consultas subsequentes

---

## 12. Sistema de Segurança (ActionGuard)

| Categoria | Comportamento padrão | Exemplos |
|-----------|---------------------|----------|
| **READ** | Executa automaticamente | Consultar saldo, listar clientes |
| **CREATE** | Pede confirmação ao usuário | Criar cobrança, agendar evento |
| **MODIFY** | Pede confirmação ao usuário | Cancelar cobrança, atualizar evento |
| **DELETE** | Bloqueado | Remover evento do calendário |

**Fluxo de confirmação (stateless):**
1. Usuário pede: "Crie uma cobrança de R$ 200"
2. IA prepara a ação mas NÃO executa
3. IA pergunta: "Posso criar cobrança de R$ 200,00 (Boleto)? Responda SIM."
4. Usuário confirma: "Sim"
5. IA executa a ação de fato

**Limites configuráveis por workspace:**
- Valor máximo por cobrança
- Limite diário de ações
- Exigência de identificação do cliente
- Políticas por ação específica

---

## 13. Capacidades do Sistema (não-integração)

### Gestão de integrações via conversa

| O que o usuário pode pedir | Comportamento |
|---------------------------|---------------|
| "Quais integrações posso conectar?" | Lista provedores disponíveis (filtrado por plano) |
| "Quero conectar o Asaas" | Gera link seguro de 30 min |
| "Configurar Conta Azul" | Inicia fluxo OAuth |
| "Já tenho o Asaas conectado?" | Informa se já está ativo |

### Áudio (WhatsApp)

- Transcrição automática via OpenAI Whisper
- Formatos suportados: OGG/Opus, MP3, WAV, M4A
- Limite: 25MB por áudio
- Após transcrição, segue o mesmo fluxo de texto

### Personalidade e comportamento

- **Persona:** Definida em SOUL.md (~500 bytes)
- **Tom de voz:** Configurável (formal, cordial, casual, profissional)
- **Idioma:** Português brasileiro
- **Contexto temporal:** Timezone-aware (ex: "amanhã" calcula corretamente)
- **Histórico:** Mantém contexto da conversa para perguntas de follow-up

### Auditoria (admin) — QueryTrace

Sistema de auditoria completo que registra cada interação end-to-end:

| Dado capturado | Descrição |
|----------------|-----------|
| **Query do usuário** | Mensagem original que iniciou o processamento |
| **Trace completo** | Cada step: user_query → tool_calls (com argumentos e resultado) → resposta |
| **URL da requisição** | Endpoint exato chamado em cada tool call |
| **Modelo LLM** | Qual modelo processou (Gemini, Claude, OpenAI) |
| **Tokens** | Input/output tokens e custo estimado em USD |
| **Tempo de execução** | Tempo total + rounds do agentic loop |
| **Confiança** | Score de confiança da resposta |
| **Provenance** | Badges de verificação e warnings |
| **Contexto** | User ID, workspace, canal, conversation ID, message IDs |

**Filtros disponíveis:**
- Por usuário, status (sucesso/falha), busca textual
- Agrupamento por usuário e por sessão/conversa

### Tool Calls (log legado)

Complementar ao QueryTrace, registra cada chamada de API individualmente:
- Provider, action, argumentos, resposta completa
- Duração, status, erro
- Filtros por provider, action, status

### Painel Admin (web)

| Aba | O que mostra |
|-----|-------------|
| **Visão Geral** | Dashboard com métricas, usuários ativos, custos, top users |
| **Usuários** | Lista de usuários, integrações, reset de telefone/conexões |
| **Auditoria** | QueryTrace — interações completas com trace expansível |
| **Tool Calls** | Log individual de cada chamada de API |
| **Uso do Sistema** | Métricas de LLM por provider/modelo, custos detalhados |

---

## 14. Limitações Conhecidas

| Limitação | Detalhe |
|-----------|---------|
| DELETE bloqueado por padrão | Ações de exclusão requerem policy override |
| Sem webhooks inbound | Sistema não recebe notificações das APIs (ex: pagamento confirmado) |
| Sem agendamento | Não pode "cobrar todo dia 5" automaticamente |
| Sem relatórios visuais | Retorna dados em texto, sem gráficos |
| Sem multi-conta | Um usuário = um token por provedor |
| Sem busca por nome no Asaas | API requer filtros exatos (data, status), não full-text |
| Máx 5 turnos por query | Agentic loop limita complexidade de uma única pergunta |
| Token Conta Azul expira em 1h | Refresh automático via refresh_token; se falhar, requer re-autorização |

---

## Resumo Numérico

| Métrica | Valor |
|---------|-------|
| Agentes registrados | 11 (incluindo 2 sandboxes) |
| Ações READ | 72 |
| Ações CREATE | 22 |
| Ações MODIFY | 5 |
| Ações DELETE | 1 |
| **Total de ações** | **100** |
| Integrações beta | 4 (Asaas, Mercado Pago, Google Calendar, Conta Azul) |
| Integrações admin/dev | 5 (PagSeguro, RD CRM, RD Marketing, Slack, Email) |
| Canais | 2 (WhatsApp, Web) |
| Entrada de áudio | Sim (Whisper) |
