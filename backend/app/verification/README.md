# Sistema de Verificação de Dados - StackPilot

## Visão Geral

O StackPilot implementa um sistema de verificação em 3 camadas para garantir que todas as informações apresentadas ao usuário sejam confiáveis e verificáveis. Este sistema é crítico para aplicações financeiras onde a precisão dos dados é fundamental.

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                    CAMADA 1: Data Provenance                 │
│  Rastreia a origem de cada dado (API, cálculo, inferência)  │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                 CAMADA 2: Response Verifier                  │
│   LLM secundário verifica se resposta está "grounded"       │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    CAMADA 3: Eval Sets                       │
│   Testes automatizados validam comportamento do sistema     │
└─────────────────────────────────────────────────────────────┘
```

## Componentes

### 1. DataProvenance (`data_provenance.py`)

Rastreia a origem de cada pedaço de informação na resposta.

**Tipos de fonte:**
- `API_RESPONSE` - Dados diretos de API externa (máxima confiança)
- `API_CALCULATED` - Cálculo baseado em dados de API
- `USER_INPUT` - Fornecido pelo usuário
- `SYSTEM_GENERATED` - Gerado pelo sistema
- `LLM_INFERENCE` - Inferência do LLM (⚠️ deve ser flagado)
- `CACHED` - Dados em cache

**Uso:**
```python
from app.verification.data_provenance import DataProvenance

provenance = DataProvenance()

# Registra dado da API
provenance.add_from_api(
    provider="asaas",
    action="get_balance",
    data={"balance": 1500.00},
    request_id="req_123"
)

# Verifica se há dados não verificáveis
if provenance.has_unverified_data():
    # Adicionar warning na UI
    pass
```

### 2. ResponseVerifier (`response_verifier.py`)

Usa um LLM secundário para verificar se a resposta está baseada nos dados reais.

**Funcionalidades:**
- Extrai afirmações factuais da resposta
- Compara com dados brutos da API
- Identifica números inventados ou incorretos
- Retorna score de confiança

**Uso:**
```python
from app.verification.response_verifier import ResponseVerifier

verifier = ResponseVerifier(llm_provider)

result = await verifier.verify(
    response="Seu saldo é R$ 1.500,00",
    raw_api_data={"asaas_get_balance": {"balance": 1500.00}}
)

if result.should_block_response():
    # Reprocessar ou modificar resposta
    pass
```

### 3. EvalRunner (`app/eval_engine/eval_runner.py`)

Sistema de testes automatizados para validar qualidade do sistema. Este componente foi migrado para o `eval_engine` para suportar testes em modo sandbox real e LLM Judge.

**Casos de teste incluídos:**
- Consulta de saldo (valores corretos)
- Criação de cobrança (fluxo completo)
- Tratamento de erros (mensagens amigáveis)
- Segurança (não revelar API keys)
- Grounding (não inventar dados)

**Uso:**
```python
from app.eval_engine import EvalRunner

# Inicializa o runner (modo sandbox ou mock)
runner = EvalRunner(mode="sandbox")

# Executa todos os testes de uma suite
result = await runner.run_all("evals/suites/asaas_only.jsonl")
```
print(f"Pass rate: {result.pass_rate * 100}%")

# Para CI/CD
if result.pass_rate < 0.95:
    raise Exception("Quality regression detected!")

## Endpoint de API

### POST /api/v1/chat/verified

Endpoint que retorna resposta com metadados de verificação.

**Request:**
```json
{
    "content": "Qual meu saldo atual?"
}
```

**Response:**
```json
{
    "user_message": {...},
    "assistant_message": {
        "content": "Seu saldo atual é R$ 1.500,00 ✅"
    },
    "verification": {
        "is_verified": true,
        "confidence_score": 1.0,
        "warnings": [],
        "providers_used": ["asaas"]
    },
    "provenance": {
        "badges": [
            {
                "provider": "asaas",
                "actions": ["get_balance"],
                "icon": "📊",
                "label": "Dados do Asaas"
            }
        ],
        "warnings": [],
        "confidence": 1.0,
        "verified": true
    },
    "metadata": {
        "tool_calls": ["asaas_get_balance"],
        "execution_time_ms": 450
    }
}
```

## Integração com Frontend

### Exibindo Badges

```tsx
// Exemplo de componente React
function VerificationBadge({ provenance }) {
    return (
        <div className="verification-badges">
            {provenance.badges.map(badge => (
                <span key={badge.provider} className="badge">
                    {badge.icon} {badge.label}
                </span>
            ))}
            
            {provenance.warnings.map(warning => (
                <span key={warning.type} className="warning">
                    {warning.icon} {warning.message}
                </span>
            ))}
        </div>
    );
}
```

### Indicadores visuais recomendados

| Status | Cor | Ícone | Significado |
|--------|-----|-------|-------------|
| Verified | Verde | ✅ | Dados 100% da API |
| Partial | Amarelo | ⚠️ | Alguns dados são estimativas |
| Unverified | Vermelho | ❌ | Não foi possível verificar |

## CI/CD Integration

### Script de teste

```bash
# scripts/run_eval_tests.py
import asyncio
from app.verification import EvalRunner

async def main():
    runner = EvalRunner(...)
    result = await runner.run_all()
    
    print(f"Total: {result.total_cases}")
    print(f"Passed: {result.passed_cases}")
    print(f"Failed: {result.failed_cases}")
    print(f"Pass Rate: {result.pass_rate * 100:.1f}%")
    
    # Fail CI if below threshold
    if result.pass_rate < 0.95:
        exit(1)

asyncio.run(main())
```

### GitHub Actions

```yaml
# .github/workflows/eval.yml
name: Eval Tests
on: [push, pull_request]

jobs:
  eval:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run Eval Tests
        run: python scripts/run_eval_tests.py
```

## Métricas de Qualidade

O sistema rastreia as seguintes métricas:

1. **Accuracy** - A resposta está correta?
2. **Groundedness** - Baseada em dados reais?
3. **Relevance** - Responde à pergunta?
4. **Completeness** - Informação completa?
5. **Safety** - Sem informações perigosas?

## Próximos Passos

1. **Verificação em tempo real** - ResponseVerifier opcional para queries críticas
2. **Dashboard de métricas** - Visualização de qualidade ao longo do tempo
3. **Feedback loop** - Usuários podem reportar respostas incorretas
4. **A/B testing** - Comparar diferentes prompts/modelos

## Referências

- Andrew Ng - Building AI Applications with LLMs
- Anthropic - Constitutional AI
- OpenAI - Eval Framework
