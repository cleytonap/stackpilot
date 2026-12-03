#!/bin/bash
# Script de teste para OpenAI integration

echo "🧪 Testando StackPilot com OpenAI"
echo "=================================="
echo ""

# 1. Login
echo "1️⃣ Fazendo login..."
TOKEN=$(curl -s http://localhost:8000/api/v1/auth/login \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"email":"teste@stackpilot.com","password":"teste123"}' \
  | jq -r '.access_token')

if [ "$TOKEN" == "null" ] || [ -z "$TOKEN" ]; then
  echo "❌ Erro no login!"
  exit 1
fi

echo "✅ Login OK! Token: ${TOKEN:0:20}..."
echo ""

# 2. Teste sem credenciais (resposta direta)
echo "2️⃣ Testando resposta direta (sem tool calling)..."
RESPONSE=$(curl -s http://localhost:8000/api/v1/chat/ \
  -X POST \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Olá! Me explique em uma frase o que você faz."}')

echo "Resposta:"
echo "$RESPONSE" | jq -r '.assistant_message.content'
echo ""

# 3. Verificar se há erro
ERROR=$(echo "$RESPONSE" | jq -r '.detail // empty')
if [ ! -z "$ERROR" ]; then
  echo "❌ Erro: $ERROR"
  echo ""
  echo "💡 Dica: Verifique se você adicionou sua chave da OpenAI no .env.docker"
  echo "   Edite: nano .env.docker"
  echo "   Linha: OPENAI_API_KEY=YOUR_OPENAI_API_KEY_HERE"
  echo "   Depois: docker-compose restart backend"
  exit 1
fi

echo "✅ OpenAI está funcionando!"
echo ""

# 4. Teste com credenciais (opcional)
echo "3️⃣ Para testar tool calling com Asaas:"
echo "   Adicione uma credencial Asaas primeiro:"
echo ""
echo "   curl -s http://localhost:8000/api/v1/credentials/ \\"
echo "     -X POST -H \"Authorization: Bearer $TOKEN\" \\"
echo "     -H \"Content-Type: application/json\" \\"
echo "     -d '{\"provider\":\"asaas\",\"api_token\":\"SUA_CHAVE_ASAAS\",\"nickname\":\"Teste\"}'"
echo ""
echo "   Depois pergunte:"
echo "   curl -s http://localhost:8000/api/v1/chat/ \\"
echo "     -X POST -H \"Authorization: Bearer $TOKEN\" \\"
echo "     -H \"Content-Type: application/json\" \\"
echo "     -d '{\"content\":\"Liste meus clientes do Asaas\"}' | jq ."
echo ""

echo "🎉 Teste completo!"
