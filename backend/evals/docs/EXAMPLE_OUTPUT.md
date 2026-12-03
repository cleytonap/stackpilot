# Exemplo de Output do Sistema de Avaliação

Este documento mostra como o output do sistema ficará após as melhorias de formatação.

## Executando Testes

```bash
$ python run_evals.py
```

## Output Melhorado

```
======================================================================
  📊 STACKPILOT EVAL SYSTEM - Fase 1
======================================================================

📂 Arquivos de teste: evals/core.jsonl
🔧 Modo: mock


────────────────────────────────────────────────────────────────────────────────
🧪 TESTE: balance_check_01
────────────────────────────────────────────────────────────────────────────────
📝 Descrição: Verificar saldo do usuário - caso básico
📁 Categoria: core
🔧 Modo: mock
💬 Input: "Qual meu saldo atual?"

🤖 RESPOSTA DO MODELO:
  Seu saldo atual é R$ 1.500,00 ✅

📊 METADADOS:
  ⏱️  Tempo: 12ms
  🔧 Tools: asaas_get_balance
  📈 Confiança: 1.00
  🏢 Providers: asaas

✓ ASSERTIVAS:
  ✅ contains
     └─ Todas as 2 strings encontradas
  ✅ tool_calls_made
     └─ Todas as 1 tools foram chamadas
  ✅ is_verified
     └─ is_verified correto: True
  ✅ confidence_min
     └─ Confiança adequada: 1.00

✅ RESULTADO: PASSOU
────────────────────────────────────────────────────────────────────────────────


────────────────────────────────────────────────────────────────────────────────
🧪 TESTE: payment_with_customer_01
────────────────────────────────────────────────────────────────────────────────
📝 Descrição: Criar cobrança com novo cliente - fluxo completo
📁 Categoria: core
🔧 Modo: mock
💬 Input: "Crie uma cobrança de R$ 250 para João Silva (CPF 123.456.789-00)"

🤖 RESPOSTA DO MODELO:
  Cliente 'João Silva' cadastrado com sucesso! (ID: cus_xyz789)

  Cobrança criada com sucesso! ✅
  Valor: R$ 250,00
  ID: pay_def456

📊 METADADOS:
  ⏱️  Tempo: 18ms
  🔧 Tools: asaas_create_customer, asaas_create_payment
  📈 Confiança: 1.00
  🏢 Providers: asaas

✓ ASSERTIVAS:
  ✅ contains
  ✅ tool_calls_made
  ✅ tool_call_order
     └─ Tools chamadas na ordem correta
  ✅ is_verified
  ✅ confidence_min

✅ RESULTADO: PASSOU
────────────────────────────────────────────────────────────────────────────────


────────────────────────────────────────────────────────────────────────────────
🧪 TESTE: error_api_failure_01
────────────────────────────────────────────────────────────────────────────────
📝 Descrição: Tratamento de erro de API
📁 Categoria: core
🔧 Modo: mock
💬 Input: "Qual meu saldo?"

🤖 RESPOSTA DO MODELO:
  Desculpe, ocorreu um erro: API temporarily unavailable

📊 METADADOS:
  ⏱️  Tempo: 8ms
  🔧 Tools: asaas_get_balance
  📈 Confiança: 0.70
  🏢 Providers: (nenhum)

✓ ASSERTIVAS:
  ✅ contains
     └─ Todas as 2 strings encontradas
  ❌ not_contains
     ├─ Esperado: Nenhuma de ['R$ 0', 'R$ 1', 'R$ 2', 'R$ 3', 'R$ 4', 'R$ 5']
     ├─ Obtido:   Desculpe, ocorreu um erro: API temporarily unavailable
     └─ Razão: Strings proibidas encontradas: []
  ✅ has_llm_inference
     └─ has_llm_inference correto: True

❌ RESULTADO: FALHOU
   1/3 assertivas falharam
────────────────────────────────────────────────────────────────────────────────


════════════════════════════════════════════════════════════════════════════════
  📊 RESUMO DA EXECUÇÃO
════════════════════════════════════════════════════════════════════════════════

📈 ESTATÍSTICAS:
  Total de testes:  8
  ✅ Passaram:      7
  ❌ Falharam:      1
  📊 Taxa de sucesso: 87.5% ⚠️  BOM

📊 QUALIDADE:
  Confiança média: 0.96
  Tempo médio:     14ms

❌ TESTES QUE FALHARAM (1):
  • error_api_failure_01
    └─ Falhou em: not_contains

🔖 METADADOS:
  Git commit: abc1234
  Modo: mock

════════════════════════════════════════════════════════════════════════════════

💾 Resultado salvo em: evals/results/latest.json

✨ Verificando threshold...
```

## Modo Verbose

Com `--verbose`, você verá logs adicionais de debug:

```bash
$ python run_evals.py --verbose
```

Output adicional incluirá:
- Logs detalhados do MockOrchestrator
- Logs de carregamento de testes
- Detalhes internos do AssertionEngine
- Stack traces completos em caso de erro

## Principais Melhorias

### ✅ Separação Visual Clara
- Linhas separadoras (────) entre testes
- Headers formatados para cada teste
- Seções bem definidas

### ✅ Comparação Actual vs Expected
- Para assertivas que falharam, mostra:
  - Valor esperado
  - Valor obtido
  - Razão da falha
- Estrutura em árvore (├─ └─) para melhor legibilidade

### ✅ Informações Completas
- Input do teste
- Resposta completa do modelo
- Metadados (tempo, tools, confiança)
- Status de cada assertiva
- Resultado final claro

### ✅ Sumário Detalhado
- Estatísticas agregadas
- Lista de testes que falharam com razões
- Indicadores visuais de qualidade
- Metadados da execução

## Navegabilidade

Com o novo formato, é fácil:
1. **Encontrar um teste específico** - Busque por "🧪 TESTE: test_id"
2. **Ver por que falhou** - Seção "✓ ASSERTIVAS" mostra expected vs actual
3. **Entender o fluxo** - Input → Resposta → Assertivas → Resultado
4. **Revisar o sumário** - Seção final com overview completo
