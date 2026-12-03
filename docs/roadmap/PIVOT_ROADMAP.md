# 🔄 StackPilot Pivot: Plataforma de Atendimento Multicanal com IA

## Visão Executiva

**De:** Assistente interno de gestão financeira/operacional
**Para:** Plataforma de atendimento ao cliente multicanal potencializada por IA

### A Nova Proposta de Valor
> "Seus clientes conversam no WhatsApp. Sua IA responde com dados reais do seu negócio."

O cliente final (ex: hóspede do Airbnb, comprador) envia mensagem → StackPilot responde usando dados das integrações (Asaas, calendário, etc.) → Atendimento 24/7 profissional e personalizado.

---

## 🎯 Definições Estratégicas

### Modelo de Negócio
| Aspecto | Decisão |
|---------|---------|
| **WhatsApp** | BYOP (Bring Your Own Provider) - Cliente paga direto ao provedor |
| **Nosso papel** | Plataforma de IA + Integrações, não revenda de mensagens |
| **Monetização** | Planos StackPilot (já existentes) + features premium |
| **Go-to-market** | Atendimento WhatsApp como porta de entrada → upsell gestão completa |

### Filosofia do Produto
1. **Cliente no controle** - Define comportamento da IA via prompt customizado
2. **IA com ações** - Pode criar cobranças, agendar, consultar - não só responder
3. **Segurança primeiro** - Ações sensíveis requerem confirmação ou limites
4. **Transparência** - Cliente vê exatamente o que a IA fez

---

## � Guia de Onboarding: Como o Cliente Ativa o WhatsApp

### Visão Geral do Fluxo

```
┌─────────────────────────────────────────────────────────────────────┐
│                     JORNADA DO CLIENTE                              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  PASSO 1: Provedor WhatsApp (externo ao StackPilot)                │
│  ════════════════════════════════════════════════════               │
│  Cliente cria conta em UM dos provedores:                          │
│  • 360dialog (recomendado para BR, mais barato)                    │
│  • Twilio (mais robusto, internacional)                            │
│  • Meta Cloud API (direto, mais complexo)                          │
│                                                                     │
│  Resultado: Cliente recebe API Token + Número WhatsApp Business    │
│  Custo: ~R$50-150/mês + R$0,30-0,50 por conversa                   │
│  Tempo: 1-3 dias (verificação do número)                           │
│                        │                                            │
│                        ▼                                            │
│  PASSO 2: Conectar no StackPilot                                   │
│  ════════════════════════════════════════════════════               │
│  No dashboard StackPilot:                                          │
│  • Canais → Adicionar WhatsApp                                     │
│  • Cola o API Token do provedor                                    │
│  • Sistema gera URL de webhook automática                          │
│  • Cliente copia URL e configura no provedor                       │
│                                                                     │
│  Resultado: Mensagens chegam no StackPilot                         │
│  Tempo: 5 minutos                                                  │
│                        │                                            │
│                        ▼                                            │
│  PASSO 3: Configurar Assistente IA                                 │
│  ════════════════════════════════════════════════════               │
│  • Define nome do assistente                                       │
│  • Escreve instruções personalizadas                               │
│  • Configura informações do negócio                                │
│  • Define horário de atendimento                                   │
│                                                                     │
│  Resultado: IA sabe como responder                                 │
│  Tempo: 15 minutos                                                 │
│                        │                                            │
│                        ▼                                            │
│  PASSO 4 (Opcional): Conectar Integrações                          │
│  ════════════════════════════════════════════════════               │
│  Para IA ter acesso a dados reais:                                 │
│  • Asaas/MercadoPago → Cobranças e pagamentos                      │
│  • Google Calendar → Agenda e horários                             │
│  • RD Station → Dados de leads                                     │
│                                                                     │
│  Resultado: IA responde com dados reais do negócio                 │
│                        │                                            │
│                        ▼                                            │
│  ✅ PRONTO PARA USAR                                                │
│  Cliente divulga o número e IA começa a atender                    │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### Cenário Mínimo (Funciona Sem Integrações)

| Componente | Obrigatório? | O que faz |
|------------|--------------|-----------|
| Conta no provedor WhatsApp | ✅ Sim | Recebe/envia mensagens |
| Token do provedor no StackPilot | ✅ Sim | Conecta sistemas |
| Prompt personalizado | ✅ Sim | IA sabe como responder |
| Integrações (Asaas, etc) | ❌ Não | Sem elas, IA só conversa (não consulta dados) |

**Sem integrações, a IA ainda funciona para:**
- Responder perguntas frequentes (horários, endereço, preços)
- Informar sobre o negócio (baseado no prompt)
- Coletar informações do cliente
- Fazer handoff para humano

**Com integrações, a IA pode:**
- Consultar cobranças e pagamentos
- Gerar boletos e links de pagamento
- Verificar agenda e disponibilidade
- Agendar compromissos
- Consultar dados de leads/clientes

### Passo a Passo Detalhado

#### Passo 1: Criar Conta no Provedor WhatsApp

**Opção A: 360dialog (Recomendado para Brasil)**
```
1. Acesse https://www.360dialog.com
2. Crie conta business
3. Faça verificação da empresa (CNPJ)
4. Adicione número de telefone
5. Aguarde aprovação do Meta (1-3 dias)
6. Copie o API Key gerado
```
Custo: ~R$50/mês + R$0,30 por conversa

**Opção B: Twilio**
```
1. Acesse https://www.twilio.com
2. Crie conta e adicione créditos
3. Vá em Messaging → WhatsApp
4. Conecte número ou use sandbox para testes
5. Copie Account SID + Auth Token
```
Custo: ~$15/mês + $0,05 por mensagem

**Opção C: Meta Cloud API (Avançado)**
```
1. Acesse https://developers.facebook.com
2. Crie app tipo Business
3. Adicione produto WhatsApp
4. Configure número business
5. Gere token permanente
```
Custo: Só paga por conversas (~R$0,25-0,50)

#### Passo 2: Conectar no StackPilot

```
No Dashboard StackPilot:

┌─────────────────────────────────────────────────────────────┐
│  📱 Canais de Atendimento                                   │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  [+ Adicionar Canal]                                        │
│                                                             │
│  Selecione o provedor:                                      │
│  ○ 360dialog                                                │
│  ○ Twilio                                                   │
│  ○ Meta Cloud API                                           │
│                                                             │
│  API Token: [________________________________]              │
│                                                             │
│  Número WhatsApp: [+55 11 99999-9999________]              │
│                                                             │
│  [Testar Conexão]                                           │
│                                                             │
│  ────────────────────────────────────────────               │
│                                                             │
│  📋 Configure o webhook no seu provedor:                    │
│                                                             │
│  URL: https://api.stackpilot.com/webhooks/whatsapp/abc123  │
│  [Copiar URL]                                               │
│                                                             │
│  Eventos: messages, message_status                          │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

#### Passo 3: Configurar Assistente

```
┌─────────────────────────────────────────────────────────────┐
│  🤖 Configuração do Assistente IA                           │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Nome: [Assistente da Pousada Sol_______]                   │
│                                                             │
│  Tom: ○ Formal  ● Cordial  ○ Descontraído                  │
│                                                             │
│  Instruções para a IA:                                      │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Você atende hóspedes da Pousada Sol Nascente.       │   │
│  │ Horário check-in: 14h. Check-out: 12h.              │   │
│  │ Café da manhã das 7h às 10h.                        │   │
│  │ WiFi: rede "Pousada", senha "sol2024".              │   │
│  │ Estacionamento gratuito.                            │   │
│  │ Para novas reservas: pousada.com/reservar           │   │
│  │ Não ofereça descontos.                              │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  Horário de atendimento automático:                        │
│  [08:00] às [22:00]                                        │
│  Fora do horário: "Olá! Nosso atendimento é das 8h às 22h" │
│                                                             │
│  Fallback (quando IA não sabe):                            │
│  "Vou verificar com a equipe e retorno em breve!"          │
│  Notificar: [contato@pousada.com________________]          │
│                                                             │
│  [Salvar]  [Testar Assistente]                             │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

#### Passo 4: Conectar Integrações (Opcional, mas Recomendado)

```
┌─────────────────────────────────────────────────────────────┐
│  🔗 Integrações                                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Com integrações, seu assistente pode:                     │
│  • Consultar cobranças e pagamentos                        │
│  • Gerar boletos automaticamente                           │
│  • Verificar sua agenda                                    │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ 💰 Asaas                              [Conectar]    │   │
│  │ Cobranças, pagamentos, clientes                     │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ 📅 Google Calendar                    [Conectar]    │   │
│  │ Agenda, horários disponíveis                        │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ 💳 MercadoPago                        [Conectar]    │   │
│  │ Pagamentos, QR Code Pix                             │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Resumo: O Que o Cliente Precisa

| Item | Onde Consegue | Custo | Tempo |
|------|---------------|-------|-------|
| Número WhatsApp Business | 360dialog/Twilio/Meta | R$50-150/mês | 1-3 dias |
| Conta StackPilot | stackpilot.com | Plano (grátis ou pago) | 5 min |
| Instruções para IA | Cliente escreve | - | 15 min |
| Integrações (opcional) | APIs das ferramentas | - | 10 min cada |

**Total para começar: 1-3 dias (por causa da aprovação do WhatsApp)**

---

## � Análise Crítica Honesta

### ✅ Pontos Fortes do Pivot

1. **Arquitetura favorável** - O sistema de agentes já é plugável e extensível
2. **Integrações valiosas** - Asaas, MercadoPago, Google Calendar já funcionam
3. **Dor real de mercado** - PMEs sofrem com atendimento manual 24/7
4. **Diferencial claro** - IA + Dados reais do negócio (não é chatbot genérico)

### ⚠️ Riscos e Desafios Críticos

| Risco | Severidade | Mitigação |
|-------|------------|-----------|
| **WhatsApp Business API é cara e burocrática** | 🔴 Alto | Começar com provedor BSP (360dialog, Twilio) |
| **Latência de resposta** | 🔴 Alto | Usuário espera resposta em <3s, LLM pode demorar 5-15s |
| **Contexto do cliente final** | 🟡 Médio | Precisa mapear número → cliente no sistema |
| **Erros da IA podem ser públicos** | 🔴 Alto | Fallback humano obrigatório, limites claros |
| **Compliance LGPD** | 🟡 Médio | Dados de terceiros transitando no sistema |
| **Concorrência** | 🟡 Médio | Zenvia, Take Blip, Manychat já estabelecidos |
| **Custo de mensagens WhatsApp** | 🟡 Médio | ~R$0,30-0,50 por conversa iniciada pelo negócio |

### 🎯 Perguntas Críticas a Responder

1. **Quem paga?** O dono do negócio (B2B) ou incluso no plano existente?
2. **Volume esperado?** 100 msgs/dia vs 10.000 muda completamente a arquitetura
3. **Escopo da IA?** Só informativo ou pode tomar ações (criar cobrança, agendar)?
4. **Handoff humano?** Como/quando passa para atendente real?
5. **Treinamento?** IA genérica ou treinada no tom/contexto de cada negócio?

---

## 🏗️ Arquitetura Proposta

### Modelo Conceitual

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CANAIS DE ENTRADA                           │
├─────────────┬─────────────┬─────────────┬─────────────┬────────────┤
│  WhatsApp   │  Instagram  │   Airbnb    │  Telegram   │   Outros   │
│  (Fase 1)   │  (Fase 2)   │  (Fase 2)   │  (Fase 3)   │  (Fase 3)  │
└──────┬──────┴──────┬──────┴──────┬──────┴──────┬──────┴─────┬──────┘
       │             │             │             │            │
       └─────────────┴──────┬──────┴─────────────┴────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │   CHANNEL ADAPTER LAYER     │
              │  (Normaliza todas mensagens)│
              └─────────────┬───────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │    CONVERSATION MANAGER     │
              │  - Sessões por contato      │
              │  - Histórico de contexto    │
              │  - Identificação cliente    │
              └─────────────┬───────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │      AI ORCHESTRATOR        │
              │  (Query Orchestrator atual) │
              │  - Entende intenção         │
              │  - Decide ações             │
              │  - Gera resposta            │
              └─────────────┬───────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │      BUSINESS AGENTS        │
              │  Asaas │ Calendar │ CRM...  │
              └─────────────────────────────┘
```

### Novos Componentes Necessários

```
backend/app/
├── channels/                    # 🆕 NOVO - Adaptadores de canal
│   ├── base.py                  # Interface base para canais
│   ├── whatsapp/
│   │   ├── provider.py          # Abstração (Twilio, 360dialog, Meta)
│   │   ├── webhook.py           # Recebe mensagens
│   │   └── sender.py            # Envia respostas
│   ├── instagram/
│   ├── airbnb/
│   └── telegram/
│
├── conversations/               # 🆕 NOVO - Gestão de conversas
│   ├── manager.py               # Sessões e contexto
│   ├── models.py                # Conversation, Message, Contact
│   └── customer_resolver.py     # Mapeia contato → cliente no sistema
│
├── inbox/                       # 🆕 NOVO - Interface unificada
│   ├── router.py                # Roteia mensagens
│   ├── queue.py                 # Fila de processamento
│   └── handoff.py               # Transfere para humano
│
├── ai_config/                   # 🆕 NOVO - Configuração de IA por workspace
│   ├── models.py                # AIConfig, ActionPolicy
│   ├── prompt_builder.py        # Monta prompt com config do cliente
│   └── action_guard.py          # Valida ações antes de executar
│
└── agents/                      # ✅ EXISTENTE - Mantém estrutura
    ├── asaas.py
    ├── google_calendar.py
    └── ...
```

---

## 🔐 Sistema de Segurança para Ações da IA

### Classificação de Ações

| Nível | Tipo | Exemplos | Comportamento |
|-------|------|----------|---------------|
| 🟢 **Read** | Consulta | Ver saldo, listar cobranças, ver agenda | Sempre permitido |
| 🟡 **Create** | Criação | Criar cobrança, agendar | Requer confirmação ou limite |
| 🔴 **Modify** | Alteração | Cancelar cobrança, remarcar | Sempre requer confirmação |
| ⛔ **Delete** | Exclusão | Excluir cliente, cancelar assinatura | Bloqueado por padrão |

### Modelo de Configuração por Workspace

```python
# Exemplo de configuração do cliente
{
    "workspace_id": "abc123",
    "ai_config": {
        "enabled": true,
        "channels": ["whatsapp"],
        
        # Prompt customizado pelo cliente
        "system_prompt": """
            Você é a assistente virtual da Pousada Sol Nascente.
            Seja sempre cordial e use o nome do hóspede.
            Horário de check-in: 14h. Check-out: 12h.
            Para reservas, direcione para nosso site.
        """,
        
        # Políticas de ação
        "action_policies": {
            "asaas_get_balance": "auto",           # 🟢 Sempre executa
            "asaas_list_payments": "auto",         # 🟢 Sempre executa
            "asaas_create_payment": "confirm",     # 🟡 Pede confirmação
            "asaas_cancel_payment": "blocked",     # 🔴 Bloqueado
            "calendar_list_events": "auto",        # 🟢 Sempre executa
            "calendar_create_event": "limit:5/day" # 🟡 Limite diário
        },
        
        # Limites de segurança
        "limits": {
            "max_payment_amount": 1000.00,         # Valor máximo por cobrança
            "daily_actions_limit": 50,             # Ações por dia
            "require_customer_match": true         # Só age se identificar cliente
        },
        
        # Fallback
        "fallback": {
            "message": "Um momento, vou chamar alguém para te ajudar!",
            "notify_email": "contato@pousada.com",
            "notify_whatsapp": "+5511999999999"
        }
    }
}
```

### Fluxo de Execução Segura

```
Mensagem recebida
       │
       ▼
┌──────────────────┐
│ Identificar      │
│ cliente/contato  │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Carregar config  │
│ do workspace     │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Montar prompt    │◄── System prompt do cliente
│ + contexto       │◄── Dados do contato
└────────┬─────────┘◄── Histórico conversa
         │
         ▼
┌──────────────────┐
│ LLM decide ação  │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐     ┌─────────────────┐
│ Action Guard     │────►│ Ação bloqueada? │──► Responde que não pode
│ verifica política│     └─────────────────┘
└────────┬─────────┘
         │
         ▼
┌──────────────────┐     ┌─────────────────┐
│ Requer           │────►│ Sim: Pede       │──► "Posso criar cobrança 
│ confirmação?     │     │ confirmação     │    de R$50 para João?"
└────────┬─────────┘     └─────────────────┘
         │ Não / Confirmado
         ▼
┌──────────────────┐
│ Executa ação     │
│ via Agent        │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Log completo     │──► Dashboard do cliente
│ para auditoria   │
└──────────────────┘
```

### Confirmação de Ação (UX)

```
Cliente final: "Quero pagar minha conta"

IA: "Encontrei uma cobrança em aberto de R$ 150,00 referente 
    ao serviço de hospedagem (vencimento 15/01).
    
    Posso gerar o link de pagamento via Pix?
    
    Responda SIM para confirmar."

Cliente final: "sim"

IA: "Pronto! Aqui está seu link de pagamento:
    https://asaas.com/pay/xxx
    
    O pagamento será confirmado automaticamente. 
    Qualquer dúvida, estou aqui! 😊"
```

---

## 📚 Categorização de Integrações e Base de Conhecimento

### Por que categorizar integrações?

Nem todas as integrações devem estar disponíveis para o atendimento via canais. Existem dois tipos:

| Categoria | Propósito | Disponível no Canal? | Exemplos |
|-----------|-----------|---------------------|----------|
| **Fonte de Dados** | Base para IA consultar e responder | ✅ Sim (leitura) | Asaas (clientes, cobranças), Calendar (agenda) |
| **Ações no Canal** | IA pode executar com confirmação | ✅ Sim (com limites) | Criar cobrança, agendar evento |
| **Controle Interno** | Apenas para gestão no painel | ❌ Não | Email marketing, Slack, PagSeguro |

### Classificação das Integrações Atuais

```python
INTEGRATION_CATEGORIES = {
    # DADOS PARA ATENDIMENTO - A IA pode consultar
    "data_source": {
        "providers": ["asaas", "asaas_sandbox", "google_calendar", "rdstation_crm"],
        "allowed_actions": ["read"]
    },
    
    # AÇÕES NO ATENDIMENTO - A IA pode executar (com confirmação)
    "channel_actions": {
        "providers": ["asaas", "asaas_sandbox", "google_calendar"],
        "allowed_actions": ["read", "create"]
    },
    
    # CONTROLE INTERNO - Só disponível no painel web
    "internal_only": {
        "providers": ["email", "slack", "rdstation_marketing", "pagseguro", "mercadopago"],
        "allowed_actions": ["read", "create", "update", "delete"]
    }
}
```

### 📄 Base de Conhecimento com Documentos

Além das integrações, o cliente pode fazer upload de documentos que servem como base de conhecimento para a IA:

| Tipo | Extensões | Uso |
|------|-----------|-----|
| **PDF** | .pdf | Manuais, políticas, contratos, FAQs |
| **Planilhas** | .xlsx, .csv | Tabelas de preços, disponibilidade, listas |
| **Texto** | .txt, .md | Informações gerais, scripts de atendimento |

### Fluxo de Processamento de Documentos

```
Upload do documento
        │
        ▼
┌──────────────────┐
│ Extração de      │
│ texto (PyPDF2,   │
│ pandas, etc.)    │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Chunking         │
│ (dividir em      │
│ pedaços menores) │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Indexação        │
│ (busca semântica │
│ futura: pgvector)│
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Pronto para uso  │
│ pela IA          │
└──────────────────┘
```

### Exemplo de Uso

```
Cliente final: "Qual o horário do café da manhã?"

IA consulta base de conhecimento:
├── Documento: "Manual do Hóspede.pdf"
│   └── Chunk encontrado: "O café da manhã é servido das 7h às 10h..."
│
└── Resposta: "O café da manhã é servido das 7h às 10h no 
              restaurante do térreo. Temos opções veganas 
              disponíveis mediante solicitação prévia!"
```

### Modelo de Dados

```
knowledge_documents
├── id
├── workspace_id (FK)
├── name ("Manual do Hóspede")
├── document_type (pdf, spreadsheet, text)
├── file_path (S3 ou local)
├── status (pending, processing, ready, error)
├── extracted_text
├── chunk_count
└── is_active

knowledge_chunks
├── id
├── document_id (FK)
├── content (texto do chunk)
├── chunk_index
├── page_number (para PDFs)
└── metadata (headers, contexto)
```

---

## ✏️ Sistema de Prompt Customizável

### Interface para o Cliente

O cliente configura pelo dashboard:

```
┌─────────────────────────────────────────────────────────────┐
│  ⚙️ Configuração do Assistente IA                           │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Nome do Assistente: [Maria_____________]                   │
│                                                             │
│  Tom de voz:                                                │
│  ○ Formal    ● Cordial    ○ Descontraído                   │
│                                                             │
│  Instruções personalizadas:                                 │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Você é assistente da Pousada Sol Nascente.          │   │
│  │ Sempre pergunte o nome do hóspede.                  │   │
│  │ Check-in: 14h, Check-out: 12h.                      │   │
│  │ Não faça promessas de desconto.                     │   │
│  │ Para reservas novas, envie link: pousada.com/reserva│   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  Informações do negócio (a IA terá acesso):                │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ - Café da manhã incluso das 7h às 10h               │   │
│  │ - WiFi: rede "Pousada" senha "sol2024"              │   │
│  │ - Estacionamento gratuito                           │   │
│  │ - Aceita pets pequenos (até 10kg)                   │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  [Testar assistente]  [Salvar configuração]                │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Prompt Montado Automaticamente

```python
def build_workspace_prompt(workspace_config, contact, conversation):
    return f"""
{workspace_config.system_prompt}

## Informações do Negócio
{workspace_config.business_info}

## Integrações Disponíveis
Você tem acesso às seguintes ferramentas:
{list_available_tools(workspace_config)}

## Políticas de Ação
- Consultas: pode fazer livremente
- Criar cobrança: peça confirmação, máximo R${workspace_config.limits.max_payment}
- Ações destrutivas: não são permitidas

## Contexto Atual
- Canal: {conversation.channel}
- Contato: {contact.name or contact.phone}
- Cliente identificado: {contact.customer_name or 'Não identificado'}
- Histórico: {len(conversation.messages)} mensagens anteriores

## Instruções Finais
1. Responda sempre em português brasileiro
2. Seja {workspace_config.tone}
3. Se não souber algo, diga que vai verificar
4. Se precisar de ação humana, use a função handoff()
"""
```

---

## 📅 Roadmap por Fases

### Fase 0: Fundação (2-3 semanas)
> Preparar arquitetura sem quebrar o que existe

**Tarefas:**
- [ ] Criar modelo `Conversation` (canal, contato, workspace, status)
- [ ] Criar modelo `InboundMessage` (origem, conteúdo, timestamp)
- [ ] Criar modelo `OutboundMessage` (resposta, status envio)
- [ ] Criar modelo `Contact` (número/ID, nome, mapeamento cliente)
- [ ] Criar modelo `AIConfig` (prompt, policies, limits por workspace)
- [ ] Criar `ActionGuard` para validar ações antes de executar
- [ ] Classificar todas as ações dos agents existentes (read/create/modify/delete)
- [ ] Abstrair `ChannelAdapter` base
- [ ] Criar `ConversationManager` para sessões
- [ ] Adaptar `QueryOrchestrator` para receber contexto de conversa externa

**Entregável:** Arquitetura pronta para plugar canais

---

### Fase 1: WhatsApp MVP (4-6 semanas)
> Primeiro canal funcionando end-to-end

**Modelo BYOP (Bring Your Own Provider):**
- Cliente cria conta no 360dialog/Twilio/Meta Cloud API
- Cliente configura webhook apontando para StackPilot
- Cliente insere token da API no StackPilot
- Custo de mensagens é do cliente, não nosso

**Tarefas:**
- [ ] Criar tela de configuração de canal WhatsApp (token, webhook URL)
- [ ] Webhook genérico para receber mensagens de qualquer provedor
- [ ] Adaptadores para 360dialog, Twilio e Meta Cloud API
- [ ] Sistema de fila (Redis/Celery) para processar assíncrono
- [ ] Resposta automática via LLM + Agentes + ActionGuard
- [ ] Mapeamento número → cliente (busca por telefone no Asaas)
- [ ] Tela de configuração do assistente (prompt, tom, limites)
- [ ] Dashboard de conversas com histórico
- [ ] Fallback configurável + notificação para humano
- [ ] Logs de auditoria (o que a IA fez)

**Entregável:** WhatsApp respondendo e **executando ações** com segurança

**Casos de Uso Iniciais:**
1. "Qual o status do meu pagamento?" → 🟢 Consulta Asaas
2. "Quero a segunda via do boleto" → 🟢 Gera link Asaas
3. "Cria uma cobrança de R$100" → 🟡 Pede confirmação → Cria no Asaas
4. "Qual horário posso agendar?" → 🟢 Consulta Google Calendar
5. "Agenda pra mim sexta às 14h" → 🟡 Pede confirmação → Cria evento
6. "Quero falar com alguém" → Handoff para humano

---

### Fase 2: Canais Adicionais (6-8 semanas)
> Expandir para Instagram e Airbnb

**Instagram Direct:**
- [ ] Integração via Meta Business API
- [ ] Mesmo fluxo do WhatsApp (adapter diferente)
- [ ] Suporte a imagens/mídia

**Airbnb Messages:**
- [ ] API de mensagens Airbnb (requer parceria/aprovação)
- [ ] Contexto de reserva automático
- [ ] Templates de check-in/check-out

**Entregável:** 3 canais unificados no mesmo inbox

---

### Fase 3: Inteligência Avançada (4-6 semanas)
> IA mais sofisticada e personalizada

- [ ] **Treinamento por workspace** - Tom de voz customizado
- [ ] **Ações automáticas** - Criar cobrança, agendar, etc.
- [ ] **Classificação de urgência** - Priorizar conversas
- [ ] **Análise de sentimento** - Detectar cliente irritado
- [ ] **Sugestões para humano** - IA sugere resposta para aprovar
- [ ] **Telegram + outros canais**

---

### Fase 4: Escala e Enterprise (8-12 semanas)
> Preparar para volume e clientes grandes

- [ ] **Multi-atendente** - Vários humanos no mesmo workspace
- [ ] **Roteamento inteligente** - Por skill, disponibilidade
- [ ] **SLA e métricas** - Tempo resposta, satisfação
- [ ] **Integrações adicionais** - Zendesk, Freshdesk import
- [ ] **API pública** - Clientes plugarem seus canais
- [ ] **White-label** - Clientes podem usar domínio próprio

---

## 💰 Impacto no Modelo de Negócio

### Modelo BYOP - Sem Custo de Mensagens Para Nós

| Componente | Quem Paga | Como |
|------------|-----------|------|
| WhatsApp Business API | Cliente | Direto ao provedor (360dialog, Twilio, Meta) |
| StackPilot (IA + Integrações) | Cliente | Planos StackPilot |
| LLM (OpenAI/Anthropic) | Nós | Incluso no plano |

**Vantagem:** Margem limpa, sem risco de custo variável de mensagens.

### Precificação Sugerida (Atualizada)

| Plano | Conversas/mês | Canais | Preço |
|-------|---------------|--------|-------|
| Free | 100 | 1 canal | R$ 0 |
| Pro | 1.000 | 2 canais | R$ 149/mês |
| Business | 5.000 | Todos | R$ 399/mês |
| Enterprise | Ilimitado | Todos + API | Sob consulta |

*Conversas = sessões de 24h com um contato*

### Estratégia: Porta de Entrada

```
┌─────────────────────────────────────────────────────────────┐
│                    FUNIL DE AQUISIÇÃO                       │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. DESCOBERTA                                              │
│     "Preciso de atendimento WhatsApp automatizado"          │
│                    │                                        │
│                    ▼                                        │
│  2. ENTRADA (GRÁTIS)                                        │
│     Configura WhatsApp + IA básica                          │
│     Usa por 7-14 dias, vê valor                             │
│                    │                                        │
│                    ▼                                        │
│  3. EXPANSÃO                                                │
│     "Quero que a IA acesse minhas cobranças"                │
│     → Conecta Asaas/MercadoPago                             │
│     → Upgrade para Pro                                      │
│                    │                                        │
│                    ▼                                        │
│  4. ADOÇÃO COMPLETA                                         │
│     "Quero gerenciar meu negócio por aqui"                  │
│     → Usa chat interno (já existe)                          │
│     → Usa dashboards                                        │
│     → Upgrade para Business                                 │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**Insight:** O atendimento WhatsApp é o **hook**. Uma vez que o cliente conecta suas APIs para alimentar o atendimento, ele naturalmente passa a usar o StackPilot para gestão interna também.

### Métricas de Sucesso

- **Taxa de resolução automática** - % conversas sem humano
- **Tempo médio de resposta** - Meta: <30s para primeira resposta
- **CSAT** - Satisfação do cliente final
- **Economia de tempo** - Horas economizadas vs atendimento manual

---

## 🚨 Decisões Críticas Pendentes

### 1. Provedor WhatsApp
| Opção | Prós | Contras |
|-------|------|---------|
| **360dialog** | Barato, bom suporte BR | Menos features |
| **Twilio** | Robusto, multi-canal | Caro, suporte US |
| **Meta Cloud API** | Direto, sem intermediário | Complexo, sem suporte |

**Recomendação:** 360dialog para MVP

### 2. Processamento
| Opção | Prós | Contras |
|-------|------|---------|
| **Síncrono** | Simples | Timeout, bloqueio |
| **Fila (Redis+Celery)** | Escalável | Complexidade |
| **Serverless (Lambda)** | Auto-scale | Cold start |

**Recomendação:** Fila com Redis+Celery

### 3. Latência da IA
O LLM demora 3-10s. Opções:
- **Resposta imediata genérica** + resposta real depois
- **Typing indicator** enquanto processa
- **Cache de respostas comuns**
- **Modelo menor para triagem** (classificar antes de processar)

**Recomendação:** Typing indicator + cache

---

## 📋 Próximos Passos Imediatos

1. **Validar com clientes** - Confirmar que pagariam por isso
2. **Escolher provedor WhatsApp** - Criar conta sandbox
3. **Definir escopo MVP** - Quais 3-5 casos de uso iniciais?
4. **Estimar custos** - WhatsApp API + infra adicional
5. **Criar modelos de dados** - Conversation, Contact, Message

---

## 🤔 Minha Análise Final

### O pivot faz sentido?
**Sim, mas com ressalvas.**

**A favor:**
- Resolve dor real (atendimento 24/7 é caro)
- Diferencial vs chatbots burros (dados reais do negócio)
- Arquitetura atual é extensível
- Mercado grande (PMEs brasileiras)

**Contra:**
- Concorrência estabelecida (Zenvia, Take Blip)
- WhatsApp Business API tem fricção
- Risco de IA dar resposta errada publicamente
- Custo por mensagem pode corroer margem

### Recomendação
> Fazer MVP restrito com 3-5 clientes beta antes de investir pesado.

Validar:
1. Disposição real de pagar (não só interesse)
2. Volume real de mensagens
3. Casos de uso mais frequentes
4. Tolerância a erros da IA
5. Se a porta de entrada realmente converte para uso completo

Se validado, o pivot tem potencial de 10x o valor do produto atual.

---

## 📋 Próximos Passos Imediatos

### Semana 1-2: Validação
- [ ] Confirmar 3-5 clientes beta interessados
- [ ] Definir quais provedores WhatsApp eles usariam
- [ ] Mapear casos de uso prioritários deles
- [ ] Estimar volume de mensagens/dia

### Semana 3-4: Fundação Técnica
- [ ] Criar modelos de dados (Conversation, Contact, AIConfig)
- [ ] Implementar ActionGuard com classificação de ações
- [ ] Criar interface de configuração do assistente
- [ ] Adaptar QueryOrchestrator para contexto externo

### Semana 5-8: MVP WhatsApp
- [ ] Implementar webhook e adaptadores
- [ ] Sistema de fila para processamento assíncrono
- [ ] Dashboard de conversas
- [ ] Testes com clientes beta

---

*Documento criado em: Janeiro 2026*
*Última atualização: 12/01/2026*
