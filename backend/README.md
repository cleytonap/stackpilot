# StackPilot Backend

Backend da aplicação StackPilot - API REST construída com FastAPI.

## 🚀 Quick Start

### 1. Setup Environment

```bash
# Criar virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Instalar dependências
pip install -r requirements.txt

# Configurar variáveis de ambiente
cp .env.example .env
# Edite .env com suas credenciais
```

### 2. Database Setup

```bash
# Criar database
createdb stackpilot

# Rodar migrations (quando implementadas)
# alembic upgrade head
```

### 3. Run Server

```bash
# Development (com reload)
python -m app.main

# Ou usando uvicorn diretamente
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Acessar

- **API**: http://localhost:8000
- **Docs (Swagger)**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Health Check**: http://localhost:8000/health

## 📂 Estrutura

```
backend/
├── app/
│   ├── agents/          # 🎯 API Agents (modular)
│   │   ├── base.py      # BaseAgent abstrato
│   │   ├── registry.py  # AgentRegistry
│   │   ├── asaas.py     # AsaasAgent
│   │   ├── slack.py     # SlackAgent
│   │   └── email.py     # EmailAgent
│   ├── api/
│   │   └── v1/          # API endpoints v1
│   ├── core/            # Config, security, logging
│   ├── db/              # Database session, base
│   ├── models/          # SQLAlchemy models
│   ├── schemas/         # Pydantic schemas
│   ├── services/        # Business logic
│   ├── utils/           # Utilities
│   ├── tests/           # Tests
│   └── main.py          # FastAPI app
├── alembic/             # Database migrations
├── requirements.txt     # Python dependencies
└── .env.example         # Environment variables template
```

## 🎯 API Agents Architecture

Os **API Agents** são o coração da arquitetura. Cada agente:

- **É especializado** em uma API específica
- **Herda de `BaseAgent`** (interface padronizada)
- **Se apresenta ao LLM** via `get_capabilities()`
- **Executa ações** via `execute_action()`
- **É auto-contido** e pode ser testado isoladamente

### Exemplo de Uso

```python
from app.agents.registry import get_agent_registry

# Obter registry
registry = get_agent_registry()

# Listar agentes disponíveis
print(registry.list_agents())  # ['asaas', 'slack', 'email']

# Obter agente específico
asaas = registry.get_agent('asaas')

# Ver capacidades
capabilities = asaas.get_capabilities()

# Executar ação
result = await asaas.execute_action(
    action='list_customers',
    params={'limit': 10},
    credentials={'api_key': 'xxx'}
)
```

### Adicionar Novo Agente

1. Criar arquivo `app/agents/nova_api.py`:

```python
from .base import BaseAgent, AgentResponse

class NovaAPIAgent(BaseAgent):
    name = "nova_api"
    display_name = "Nova API"
    description = "Descrição da nova API"
    
    def get_capabilities(self):
        return {...}
    
    async def execute_action(self, action, params, credentials):
        # Implementar
        pass
    
    def validate_credentials(self, credentials):
        # Implementar
        return True
```

2. Registrar em `app/agents/registry.py`:

```python
from .nova_api import NovaAPIAgent

class AgentRegistry:
    def _load_agents(self):
        ...
        self._agents["nova_api"] = NovaAPIAgent()
```

3. Pronto! O agente estará disponível automaticamente.

## 🧪 Testing

```bash
# Rodar todos os testes
pytest

# Com coverage
pytest --cov=app --cov-report=html

# Testes específicos
pytest app/tests/test_agents.py -v

# Watch mode (rerun on changes)
pytest-watch
```

## 🔧 Development

### Code Quality

```bash
# Format code
black app/

# Lint
ruff check app/

# Type check
mypy app/
```

### Database Migrations

```bash
# Criar migration
alembic revision --autogenerate -m "descrição"

# Aplicar migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## 📝 Environment Variables

Ver `.env.example` para todas as variáveis disponíveis.

**Essenciais**:
- `DATABASE_URL` - PostgreSQL connection string
- `REDIS_URL` - Redis connection string
- `SECRET_KEY` - JWT secret (32+ chars)
- `ENCRYPTION_KEY` - Para criptografar credenciais
- `ANTHROPIC_API_KEY` - Claude API key

**Gerar chaves**:

```bash
# SECRET_KEY
openssl rand -hex 32

# ENCRYPTION_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 🚀 Deploy

### Railway

```bash
# Install CLI
npm install -g @railway/cli

# Login e deploy
railway login
railway init
railway up
```

### Docker

```bash
# Build
docker build -t stackpilot-backend .

# Run
docker run -p 8000:8000 --env-file .env stackpilot-backend
```

## 📚 Documentação Adicional

- [API Agents Architecture](../docs/API_AGENTS_ARCHITECTURE.md)
- [Architecture Overview](../docs/ARCHITECTURE.md)
- [Implementation Guide](../docs/MVP_IMPLEMENTATION.md)

## 🐛 Troubleshooting

### Agentes não carregam

```bash
# Verificar imports
python -c "from app.agents.registry import get_agent_registry; print(get_agent_registry())"
```

### Database connection error

```bash
# Verificar se PostgreSQL está rodando
pg_isready

# Criar database se não existe
createdb stackpilot
```

### Erro de import

```bash
# Garantir que está no diretório correto
cd backend

# Ativar venv
source venv/bin/activate

# Instalar em modo editable
pip install -e .
```

## 📞 Suporte

Dúvidas? Abra uma issue ou consulte a [documentação completa](../docs/INDEX.md).
