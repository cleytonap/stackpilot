#!/bin/bash

# Parse arguments
NO_CACHE=""
while [[ "$#" -gt 0 ]]; do
    case $1 in
        --no-cache) NO_CACHE="--no-cache"; shift ;;
        *) shift ;;
    esac
done

echo "🚀 Iniciando deploy do StackPilot..."

cd /var/www/stackpilot-b2c

# Verificar se .env existe
if [ ! -f ".env" ]; then
    echo "❌ Arquivo .env não encontrado!"
    exit 1
fi

# Verificar variáveis críticas
echo "🔍 Verificando variáveis de ambiente..."
LLM_PROVIDER=$(grep "^LLM_PROVIDER=" .env | cut -d'=' -f2)

if [ "$LLM_PROVIDER" = "anthropic" ]; then
    if ! grep -q "^ANTHROPIC_API_KEY=sk-ant-" .env; then
        echo "❌ ANTHROPIC_API_KEY não configurada corretamente!"
        exit 1
    fi
    echo "✅ Usando Claude (Anthropic)"
elif [ "$LLM_PROVIDER" = "openai" ]; then
    if ! grep -q "^OPENAI_API_KEY=sk-" .env; then
        echo "❌ OPENAI_API_KEY não configurada corretamente!"
        exit 1
    fi
    echo "✅ Usando OpenAI"
elif [ "$LLM_PROVIDER" = "gemini" ]; then
    if ! grep -q "^GOOGLE_API_KEY=AIza" .env; then
        echo "❌ GOOGLE_API_KEY não configurada corretamente!"
        exit 1
    fi
    echo "✅ Usando Google Gemini"
else
    echo "⚠️  LLM_PROVIDER não definido ou desconhecido, usando padrão (anthropic / gemini)"
fi

# Pull
echo "📥 Baixando atualizações..."
git pull origin main

# Build da imagem antes dos testes (garante pytest.ini e código atualizado)
echo "🔨 Building imagem do backend..."
docker compose -f docker-compose.prod.yml build backend

# Rodar testes antes de fazer deploy
echo "🧪 Rodando testes..."
TEST_OUTPUT=$(docker compose -f docker-compose.prod.yml run --rm -T \
    -e DATABASE_URL=sqlite:// \
    backend python -m pytest app/tests/ -v --tb=short 2>&1) || {
    echo "❌ Testes falharam! Deploy abortado."
    echo "$TEST_OUTPUT"
    exit 1
}
echo "$TEST_OUTPUT" | tail -5
echo "✅ Todos os testes passaram!"

# Rebuild e restart containers
echo "🐳 Rebuilding containers..."
if [ -n "$NO_CACHE" ]; then
    echo "🔄 Rebuild sem cache (--no-cache)"
    docker compose -f docker-compose.prod.yml build --no-cache
    docker compose -f docker-compose.prod.yml up -d
else
    docker compose -f docker-compose.prod.yml up -d --build
fi

# Aguardar postgres estar pronto
echo "⏳ Aguardando banco de dados..."
sleep 5

# Rodar migrations do banco de dados
echo "🗄️  Rodando migrations do banco de dados..."

MIGRATION_OUTPUT=$(docker compose -f docker-compose.prod.yml run --rm -T backend alembic upgrade head 2>&1)
MIGRATION_EXIT=$?

echo "$MIGRATION_OUTPUT" | grep -E "^INFO|Running upgrade|^$" || true

if [ $MIGRATION_EXIT -ne 0 ]; then
    echo "❌ Erro na migration — abortando deploy:"
    echo "$MIGRATION_OUTPUT" | tail -10
    exit 1
fi

echo "✅ Migrations aplicadas!"

# Reiniciar backend para aplicar as mudanças
echo "🔄 Reiniciando backend..."
docker compose -f docker-compose.prod.yml restart backend

# Aguardar containers ficarem healthy
echo "⏳ Aguardando containers..."
sleep 10

echo "✅ Deploy concluído!"
echo ""
echo "🔍 Status dos containers:"
docker compose -f docker-compose.prod.yml ps

echo ""
echo "🔗 Health check:"
curl -s http://localhost:8000/health | head -c 100
echo ""
echo ""
echo "📊 Logs recentes do backend:"
docker compose -f docker-compose.prod.yml logs --tail=20 backend
