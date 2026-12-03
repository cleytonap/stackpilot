# Sandbox Mode Setup - Testing with Real Agent

## O que é Sandbox Mode?

O modo sandbox executa testes usando:
- **LLM real** (Anthropic Claude)
- **APIs reais** (ASAAS Sandbox)
- **QueryOrchestrator de produção**
- **Validação end-to-end**

## Pré-requisitos

### 1. Variáveis de Ambiente

No arquivo `backend/.env`, configure:

```bash
# LLM Provider
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Database
DATABASE_URL=postgresql://user:pass@localhost/stackpilot

# Eval Test Credentials (Master Keychain)
# API keys for provisioning ephemeral test users.
# Each suite's .suite.yaml declares which providers it needs.
TEST_MASTER_KEY_ASAAS=$aact_your_asaas_sandbox_key
# TEST_MASTER_KEY_GOOGLE_CALENDAR=your-oauth-refresh-token
# TEST_MASTER_KEY_RDSTATION_CRM=your-rdstation-token
```

### 2. Banco de Dados Configurado

Certifique-se de que:
- O banco de dados está rodando
- As migrations foram executadas

```bash
./venv/bin/alembic upgrade head
```

### 3. Usuário de Teste

Existem duas formas de definir o usuário para os testes:

#### a) Usuário efêmero (default)

O sistema de fixtures provisiona automaticamente um **usuário efêmero** para cada run. O processo:

1. O runner lê o `.suite.yaml` da suite para descobrir quais credenciais são necessárias
2. Valida que as env vars `TEST_MASTER_KEY_*` existem (fail-fast se não)
3. Cria um usuário temporário com workspace e credenciais
4. Executa os testes
5. Deleta o usuário ao final (cleanup automático)

#### b) Usuário existente (`--user`)

Use a flag `--user` para rodar com um usuário já cadastrado no banco de dados:

```bash
python run_evals.py --file evals/suites/asaas_only.jsonl --user user@example.com
```

Ou fixe o usuário no `.suite.yaml`:

```yaml
user: "user@example.com"
prerequisites:
  credentials:
    - asaas_sandbox
```

**Prioridade:** `--user` CLI > `user:` no YAML > efêmero.

Quando um usuário existente é utilizado:
- O prerequisite check é ignorado (o usuário já tem suas credenciais no DB)
- O usuário **não** é deletado ao final da execução

## Executando Testes Sandbox

### Teste simples

```bash
cd backend
python run_evals.py --mode sandbox --file evals/suites/core_sandbox.jsonl
```

### Testes de indisponibilidade (usuário sem credenciais)

```bash
python run_evals.py --mode sandbox --file evals/suites/unavailable_services.jsonl
```

### Com tracking de histórico

```bash
python run_evals.py --mode sandbox --file evals/suites/core_sandbox.jsonl --track-history
```

### Com threshold de qualidade

```bash
python run_evals.py --mode sandbox --file evals/suites/core_sandbox.jsonl --fail-under 0.95
```

### Com usuário existente (sem provisioning efêmero)

```bash
python run_evals.py --mode sandbox --file evals/suites/asaas_only.jsonl --user user@example.com
```

### Múltiplas suites (cada uma com seu próprio fixture)

```bash
python run_evals.py --mode sandbox \
  --file evals/suites/core_sandbox.jsonl \
  --file evals/suites/unavailable_services.jsonl
```

## Como Funciona o Sistema de Fixtures

### Suite YAML (Sidecar Configuration)

Cada suite `.jsonl` pode ter um companion `.suite.yaml` que declara seus prerequisites:

```yaml
# core_sandbox.suite.yaml
description: "Core functionality tests with real sandbox APIs"
prerequisites:
  credentials:
    - asaas
```

```yaml
# unavailable_services.suite.yaml
description: "Tests system behavior when services are missing"
prerequisites:
  credentials: []  # Empty = user has NO credentials
```

### Fluxo de Execução

**Com usuário efêmero (default):**
```
1. EvalRunner carrega .suite.yaml
2. PrerequisiteChecker valida env vars (fail-fast)
3. FixtureManager cria usuário efêmero + workspace + credenciais
4. Testes executam com o usuário provisionado
5. FixtureManager deleta tudo (try/finally)
```

**Com usuário existente (`--user` ou `user:` no YAML):**
```
1. EvalRunner carrega .suite.yaml
2. FixtureManager busca o usuário no DB (ValueError se não encontrado)
3. Testes executam com o usuário existente
4. Nenhum teardown — o usuário permanece intacto
```

### Convenção de Env Vars

`TEST_MASTER_KEY_{PROVIDER_UPPER}` — exemplo: `asaas` → `TEST_MASTER_KEY_ASAAS`

## Diferenças: Mock vs Sandbox

| Aspecto | Mock | Sandbox |
|---------|------|---------|
| LLM | Heurísticas simples | Claude real |
| APIs | Respostas mockadas | ASAAS Sandbox |
| Custo | Grátis | ~$0.01 por teste |
| Velocidade | <1s por teste | 2-5s por teste |
| Credenciais | Não precisa | Precisa (via `TEST_MASTER_KEY_*`) |
| Testa agente real | Não | Sim |
| Usuário | MockUser (in-memory) | Efêmero (DB real) ou existente (`--user`) |

## Criando Novos Testes Sandbox

1. Crie o `.jsonl` com os test cases
2. Crie o `.suite.yaml` declarando os prerequisites
3. Adicione a env var `TEST_MASTER_KEY_*` se for um provider novo

```jsonl
{
  "id": "test_id",
  "category": "core",
  "mode": "sandbox",
  "description": "Descrição do teste",
  "input": "Query do usuário em português",
  "assertions": {
    "regex_match": "R\\$?\\s*\\d+",
    "contains": ["palavra esperada"],
    "tool_calls_made": ["asaas_get_balance"],
    "is_verified": true
  }
}
```

**Nota:** Remova `mock_responses` - o agente real vai decidir quais tools chamar!

## Troubleshooting

### Erro: "PREREQUISITE CHECK FAILED"
```
Missing environment variables:
  - TEST_MASTER_KEY_ASAAS (required by: credentials.asaas)
```

Solução: Adicione a env var ao `backend/.env`:
```bash
TEST_MASTER_KEY_ASAAS=$aact_your_sandbox_key
```

### Erro: "ANTHROPIC_API_KEY not found"
```bash
# Verificar variáveis de ambiente
echo $ANTHROPIC_API_KEY
```

### Erro de conexão ASAAS
- Verifique se está usando a sandbox URL: `https://sandbox.asaas.com`
- Confirme que a API key é válida
- Teste manualmente: `curl -H "access_token: $TEST_MASTER_KEY_ASAAS" https://sandbox.asaas.com/api/v3/customers`

## Best Practices

1. **Use sandbox mode para validação real** - Mock tests são apenas para validar a infraestrutura de eval
2. **Minimize testes caros** - Cada teste sandbox consome créditos de API
3. **Use regex para números/datas** - Formatos podem variar
4. **Track histórico** - Permite detectar regressões ao longo do tempo
5. **CI/CD:** Mock diário, Sandbox antes de deploy
