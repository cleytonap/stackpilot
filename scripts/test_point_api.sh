#!/bin/bash
# =============================================================================
# Teste rápido: a API de Point funciona com as credenciais atuais?
#
# Uso:
#   ./scripts/test_point_api.sh <ACCESS_TOKEN>
#
# Testa 3 endpoints da API de Point do MercadoPago:
#   1. GET /terminals/v1/list     — listar maquininhas
#   2. GET /users/me              — info da conta (para confirmar que o token é válido)
#   3. GET /pos                   — listar pontos de venda
# =============================================================================

set -euo pipefail

TOKEN="${1:-}"

if [ -z "$TOKEN" ]; then
  echo "❌ Uso: ./scripts/test_point_api.sh <ACCESS_TOKEN>"
  echo ""
  echo "Onde obter o access token:"
  echo "  - Do banco de dados: credentials.api_key do usuário conectado ao mercadopago"
  echo "  - Se for OAuth, o campo api_key contém um JSON com 'access_token' dentro"
  exit 1
fi

echo "====================================="
echo "  MercadoPago Point API Test"
echo "====================================="
echo ""

# ---- Test 1: Validate token (GET /users/me) ----
echo "📋 Test 1: Validando token (GET /users/me)..."
RESPONSE=$(curl -s -w "\n%{http_code}" \
  -H "Authorization: Bearer $TOKEN" \
  "https://api.mercadopago.com/users/me")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | sed '$d')

if [ "$HTTP_CODE" = "200" ]; then
  USER_ID=$(echo "$BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('id','?'))" 2>/dev/null || echo "?")
  NICKNAME=$(echo "$BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('nickname','?'))" 2>/dev/null || echo "?")
  echo "  ✅ Token válido! User ID: $USER_ID | Nickname: $NICKNAME"
else
  echo "  ❌ Token inválido! HTTP $HTTP_CODE"
  echo "  Response: $BODY"
  exit 1
fi
echo ""

# ---- Test 2: List Point devices (GET /terminals/v1/list) ----
echo "📱 Test 2: Listando maquininhas Point (GET /terminals/v1/list)..."
RESPONSE=$(curl -s -w "\n%{http_code}" \
  -H "Authorization: Bearer $TOKEN" \
  "https://api.mercadopago.com/terminals/v1/list?limit=10&offset=0")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | sed '$d')

echo "  HTTP Status: $HTTP_CODE"
if [ "$HTTP_CODE" = "200" ]; then
  echo "  ✅ API de Point FUNCIONA com este token!"
  echo "  Response (primeiros 500 chars):"
  echo "  $(echo "$BODY" | head -c 500)"
elif [ "$HTTP_CODE" = "403" ]; then
  echo "  ❌ FORBIDDEN — O token não tem permissão para acessar a API de Point"
  echo "  Isso confirma que a aplicação precisa ser configurada para 'Pagamentos presenciais'"
  echo "  Response: $BODY"
elif [ "$HTTP_CODE" = "401" ]; then
  echo "  ❌ UNAUTHORIZED — Problema de autenticação"
  echo "  Response: $BODY"
else
  echo "  ⚠️  Response inesperada: $BODY"
fi
echo ""

# ---- Test 3: List POS (GET /pos) ----
echo "🏪 Test 3: Listando pontos de venda (GET /pos)..."
RESPONSE=$(curl -s -w "\n%{http_code}" \
  -H "Authorization: Bearer $TOKEN" \
  "https://api.mercadopago.com/pos?limit=10&offset=0")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | sed '$d')

echo "  HTTP Status: $HTTP_CODE"
if [ "$HTTP_CODE" = "200" ]; then
  echo "  ✅ API de POS FUNCIONA com este token!"
  echo "  Response (primeiros 500 chars):"
  echo "  $(echo "$BODY" | head -c 500)"
elif [ "$HTTP_CODE" = "403" ]; then
  echo "  ❌ FORBIDDEN — Sem permissão para POS"
  echo "  Response: $BODY"
else
  echo "  ⚠️  HTTP $HTTP_CODE: $(echo "$BODY" | head -c 300)"
fi
echo ""

# ---- Test 4: List stores (GET /users/{user_id}/stores) ----
echo "🏬 Test 4: Listando lojas (GET /users/$USER_ID/stores/search)..."
RESPONSE=$(curl -s -w "\n%{http_code}" \
  -H "Authorization: Bearer $TOKEN" \
  "https://api.mercadopago.com/users/$USER_ID/stores/search")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | sed '$d')

echo "  HTTP Status: $HTTP_CODE"
if [ "$HTTP_CODE" = "200" ]; then
  echo "  ✅ API de Stores FUNCIONA!"
  echo "  Response (primeiros 500 chars):"
  echo "  $(echo "$BODY" | head -c 500)"
elif [ "$HTTP_CODE" = "403" ]; then
  echo "  ❌ FORBIDDEN — Sem permissão para Stores"
else
  echo "  ⚠️  HTTP $HTTP_CODE: $(echo "$BODY" | head -c 300)"
fi

echo ""
echo "====================================="
echo "  Resumo"
echo "====================================="
echo ""
echo "Se os testes 2, 3 e 4 retornaram ✅ (HTTP 200):"
echo "  → A API de Point funciona com o token atual!"
echo "  → Não precisa criar nova aplicação."
echo ""
echo "Se retornaram ❌ (HTTP 403):"
echo "  → Precisa configurar a app para 'Pagamentos presenciais'"
echo "  → Opção A: Alterar a app existente no painel do MercadoPago"
echo "  → Opção B: Criar uma segunda app para Point"
