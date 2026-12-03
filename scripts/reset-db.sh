#!/bin/bash
# =============================================================================
# Script para resetar o banco de dados do StackPilot
# Útil para demonstrações e testes do zero
# =============================================================================

echo "🗑️  Resetando banco de dados do StackPilot..."
echo ""

# Confirmar antes de executar
read -p "⚠️  Isso vai APAGAR todos os dados (usuários, credenciais, mensagens). Continuar? (s/N): " confirm
if [[ ! "$confirm" =~ ^[Ss]$ ]]; then
    echo "❌ Operação cancelada."
    exit 0
fi

echo ""
echo "📦 Parando containers..."
docker-compose down

echo ""
echo "🗄️  Removendo volume do PostgreSQL..."
docker volume rm stackpilot-b2c_postgres_data 2>/dev/null || echo "   (volume não existia)"

echo ""
echo "🚀 Reiniciando containers..."
docker-compose up -d

echo ""
echo "⏳ Aguardando banco de dados inicializar..."
sleep 5

echo ""
echo "✅ Banco de dados resetado com sucesso!"
echo ""
echo "📋 Próximos passos:"
echo "   1. Acesse http://localhost:3000"
echo "   2. Clique em 'Acessar Plataforma'"
echo "   3. Registre um novo usuário"
echo "   4. Cadastre suas credenciais de API"
echo "   5. Use o chat para testar!"
echo ""
