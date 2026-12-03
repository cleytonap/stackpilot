> **DOCUMENTO HISTÓRICO** — Esta é a proposta de arquitetura do MVP original (Nov 2024), antes da implementação real do sistema. Mantida para referência histórica. Para a arquitetura atual, veja [architecture/ARCHITECTURE.md](../architecture/ARCHITECTURE.md).

---

# STACKPILOT - Arquitetura Técnica (Proposta MVP Nov 2024)

## 🎯 Visão Geral

STACKPILOT é uma camada cognitiva que transforma APIs em inteligência acionável através de linguagem natural. O sistema permite que usuários não-técnicos extraiam valor de APIs enterprise sem código.

## 🔍 Análise Crítica do Conceito

### ✅ Pontos Fortes
- **Dor Real**: Subutilização de APIs é um problema genuíno em empresas
- **Timing Perfeito**: LLMs estão maduros o suficiente para interpretação de linguagem natural
- **Modelo B2B2C**: Alinhamento de incentivos entre provedores de API e usuários finais
- **Escalabilidade**: Cada nova API integrada multiplica o valor da plataforma

### ⚠️ Desafios Críticos

1. **Segurança de Credenciais**: Armazenar tokens de API de terceiros é uma responsabilidade ENORME
   - Exige compliance (SOC2, GDPR, LGPD)
   - Um vazamento destrói a empresa
   - Precisa de criptografia em repouso e trânsito

2. **Custos de LLM**: Cada interação consome tokens
   - Pode inviabilizar economicamente se não houver caching inteligente
   - Precisa de estratégia de otimização desde o MVP

3. **Rate Limits**: APIs têm limites de requisições
   - Pode causar frustração do usuário
   - Precisa de sistema de queue e retry

4. **Diversidade de APIs**: Cada API é um mundo diferente
   - Documentações despadronizadas
   - Autenticações variadas (OAuth, API Key, JWT)
   - Schemas complexos

5. **Expectativa vs Realidade**: LLMs não são perfeitos
   - Podem interpretar mal requisições
   - Podem gerar queries ineficientes
   - Precisa de validação e feedback loop

## 🏗️ Arquitetura Técnica - Proposta MVP

### Stack Tecnológico Recomendado

#### Backend
- **Framework**: FastAPI (Python) ou Node.js + Express
  - Recomendação: **FastAPI** - melhor integração com ML/AI
- **Banco de Dados**: PostgreSQL + Redis
  - PostgreSQL para dados persistentes
  - Redis para cache e sessions
- **LLM**: OpenAI GPT-4 ou Anthropic Claude
  - Recomendação: **Claude 3.5 Sonnet** - melhor para tarefas estruturadas
- **Queue System**: Celery + Redis ou Bull (Node.js)
- **Autenticação**: JWT + OAuth 2.0

#### Frontend
- **Framework**: Next.js 14+ (App Router)
- **UI Library**: shadcn/ui + TailwindCSS
- **State Management**: Zustand ou TanStack Query
- **Real-time**: WebSockets (Socket.io ou native WS)

#### Infraestrutura
- **Hosting**: Vercel (Frontend) + Railway/Render (Backend)
- **Secrets**: Vault (HashiCorp) ou AWS Secrets Manager
- **Monitoring**: Sentry + DataDog ou similar
- **CI/CD**: GitHub Actions

### Arquitetura de Componentes

```
┌─────────────────────────────────────────────────────────────┐
│                         Frontend (Next.js)                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    Chat UI    │  │  Dashboard   │  │   Alertas    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└────────────────────────────┬────────────────────────────────┘
                             │ REST/WebSocket
┌────────────────────────────┴────────────────────────────────┐
│                      API Gateway (FastAPI)                   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Authentication & Authorization            │   │
│  └──────────────────────────────────────────────────────┘   │
└────────────────────────────┬────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
┌───────▼────────┐  ┌───────▼────────┐  ┌───────▼────────┐
│  Orchestrator   │  │  API Manager   │  │  Insights      │
│   Service       │  │    Service     │  │   Engine       │
└───────┬────────┘  └───────┬────────┘  └───────┬────────┘
        │                    │                    │
        │           ┌────────▼────────┐           │
        │           │   LLM Service   │           │
        │           │   (Claude API)  │           │
        │           └────────┬────────┘           │
        │                    │                    │
┌───────▼────────────────────▼────────────────────▼────────┐
│                    Core Services Layer                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │   Credential  │  │   API Call   │  │    Cache     │   │
│  │    Vault      │  │   Executor   │  │   Manager    │   │
│  └──────────────┘  └──────────────┘  └──────────────┘   │
└───────────────────────────┬───────────────────────────────┘
                            │
┌───────────────────────────▼───────────────────────────────┐
│                    Data Layer                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │  PostgreSQL   │  │    Redis     │  │  Vector DB   │   │
│  │  (Metadata)   │  │   (Cache)    │  │  (Embeddings)│   │
│  └──────────────┘  └──────────────┘  └──────────────┘   │
└───────────────────────────────────────────────────────────┘
```

## 📦 Módulos Principais

### 1. Orchestrator Service
**Responsabilidade**: Coordenar fluxo de requisições do usuário

```python
# Fluxo simplificado
1. Recebe pergunta em linguagem natural
2. Identifica APIs necessárias através do LLM
3. Extrai credenciais do vault (com permissões)
4. Orquestra chamadas às APIs (paralelo quando possível)
5. Agrega resultados
6. Envia para Insights Engine
7. Retorna resposta formatada
```

### 2. API Manager Service
**Responsabilidade**: Gerenciar integrações com APIs externas

- **API Registry**: Catálogo de APIs suportadas
- **Schema Parser**: Interpreta OpenAPI/Swagger specs
- **Auth Handler**: Gerencia diferentes métodos de autenticação
- **Rate Limiter**: Controla requisições para respeitar limites
- **Retry Logic**: Tenta novamente em caso de falhas temporárias

### 3. LLM Service
**Responsabilidade**: Interface com modelos de linguagem

- **Prompt Engineering**: Templates otimizados para cada tipo de tarefa
- **Function Calling**: Usa function calling nativo dos LLMs
- **Response Parsing**: Valida e estrutura respostas
- **Cost Tracking**: Monitora uso de tokens

### 4. Insights Engine
**Responsabilidade**: Gerar inteligência a partir de dados brutos

- **Data Aggregator**: Combina dados de múltiplas fontes
- **Pattern Detector**: Identifica anomalias e tendências
- **Recommendation Generator**: Cria ações acionáveis
- **Visualization Builder**: Prepara dados para dashboards

### 5. Credential Vault
**Responsabilidade**: Armazenamento SEGURO de credenciais

- **Encryption**: AES-256 para dados em repouso
- **Access Control**: Granular, baseado em roles
- **Audit Log**: Registra todo acesso a credenciais
- **Token Rotation**: Suporte para refresh automático

## 🗄️ Modelo de Dados (PostgreSQL)

```sql
-- Usuários
users (
  id UUID PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  created_at TIMESTAMP,
  subscription_tier TEXT
)

-- Credenciais de APIs (encriptadas)
api_credentials (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  api_provider TEXT NOT NULL, -- 'asaas', 'slack', 'stone'
  credentials_encrypted BYTEA NOT NULL,
  encryption_key_id TEXT,
  created_at TIMESTAMP,
  last_used_at TIMESTAMP,
  is_active BOOLEAN
)

-- Histórico de conversas
conversations (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  title TEXT,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
)

-- Mensagens
messages (
  id UUID PRIMARY KEY,
  conversation_id UUID REFERENCES conversations(id),
  role TEXT, -- 'user', 'assistant', 'system'
  content TEXT,
  metadata JSONB, -- APIs chamadas, tokens usados, etc
  created_at TIMESTAMP
)

-- Dashboards salvos
dashboards (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  name TEXT,
  config JSONB, -- widgets, queries, etc
  created_at TIMESTAMP
)

-- Alertas configurados
alerts (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  name TEXT,
  condition JSONB, -- lógica do alerta
  notification_channel TEXT,
  is_active BOOLEAN,
  last_triggered_at TIMESTAMP
)

-- Log de chamadas de API (para auditoria)
api_calls_log (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  api_provider TEXT,
  endpoint TEXT,
  status_code INTEGER,
  response_time_ms INTEGER,
  created_at TIMESTAMP
)
```

## 🔐 Segurança - Prioridade MÁXIMA

### Estratégia de Criptografia

1. **Credenciais em Repouso**: 
   - AES-256-GCM
   - Chaves únicas por usuário (envelope encryption)
   - Master key no KMS (AWS KMS, Google Cloud KMS)

2. **Credenciais em Trânsito**:
   - TLS 1.3 obrigatório
   - Certificate pinning no mobile (futuro)

3. **Acesso ao Vault**:
   - Zero-knowledge architecture (ideal)
   - Usuário descriptografa com sua sessão
   - Backend nunca vê credenciais em texto plano

### Autenticação & Autorização

- **JWT Tokens**: Short-lived (15min)
- **Refresh Tokens**: Long-lived, stored in httpOnly cookie
- **MFA**: Obrigatório para produção
- **RBAC**: Role-Based Access Control

## 🚀 Estratégia de Performance

### Caching Inteligente

1. **Schema Cache**: Documentação de APIs (Redis, TTL: 24h)
2. **Response Cache**: Queries idênticas (Redis, TTL: 5-60min)
3. **Embedding Cache**: Vetorização de perguntas similares

### Otimização de LLM

1. **Function Calling**: Reduz tokens vs prompt engineering
2. **Streaming**: Respostas incrementais (melhor UX)
3. **Prompt Caching**: Claude 3.5 tem cache nativo
4. **Fallback Models**: GPT-3.5 para queries simples

## 📊 Observabilidade

### Métricas Críticas

- **Latência**: P50, P95, P99 por endpoint
- **Taxa de Sucesso**: % de queries bem-sucedidas
- **Custo por Query**: Tokens usados × preço
- **API Health**: Status das APIs externas
- **User Satisfaction**: Thumbs up/down em respostas

### Logging

- **Structured Logging**: JSON format
- **Correlation IDs**: Rastrear requisições end-to-end
- **PII Sanitization**: Nunca logar credenciais ou dados sensíveis

## 🧪 Estratégia de Testes

1. **Unit Tests**: 80%+ coverage
2. **Integration Tests**: Principais fluxos
3. **E2E Tests**: Critical user journeys
4. **LLM Tests**: Golden dataset para avaliar qualidade
5. **Security Tests**: Penetration testing regular

## 📈 Escalabilidade

### Horizontal Scaling

- **Stateless Services**: Todas as APIs são stateless
- **Database Sharding**: Por tenant (futuro)
- **Queue Workers**: Auto-scaling baseado em load

### Vertical Optimizations

- **Connection Pooling**: PostgreSQL + Redis
- **Async I/O**: FastAPI com asyncio
- **Batch Processing**: Agregar queries similares

---

## 🎓 Decisões Arquiteturais Importantes

### 1. Por que FastAPI e não Node.js?
- Melhor ecossistema para ML/AI (Python)
- Type hints nativos (segurança)
- Performance comparável com async
- FastAPI é o padrão para APIs modernas em Python

### 2. Por que Claude e não GPT-4?
- Claude 3.5 Sonnet é superior em tarefas estruturadas
- Melhor em seguir instruções complexas
- Prompt caching reduz custos drasticamente
- Menos propenso a alucinações

### 3. Por que PostgreSQL e não MongoDB?
- Dados relacionais (users, credentials, conversations)
- JSONB oferece flexibilidade quando necessário
- ACID compliance (crítico para credenciais)
- Melhor suporte para transações

### 4. Por que não usar Langchain/LlamaIndex?
- MVP: Dependências desnecessárias
- Mais controle sobre prompts e custos
- Menos abstrações = mais previsível
- Pode adicionar depois se necessário

---

**Última atualização**: 18 Nov 2024
**Versão**: 1.0 - MVP Proposal
