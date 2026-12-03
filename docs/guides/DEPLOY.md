# 🚀 Deploy do StackPilot

Guia completo para deploy do StackPilot em servidor Ubuntu com Docker e Nginx.

## Pré-requisitos

- Ubuntu 20.04+ com acesso root
- Domínio configurado (ex: `stackpilot-ai.com` e `api.stackpilot-ai.com`)
- Chave de API do LLM (Anthropic ou OpenAI)

---

## 1. Instalar Docker

```bash
# Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Docker Compose (standalone)
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Verificar
docker --version
docker-compose --version

# Aplicar grupo (ou fazer logout/login)
newgrp docker
```

---

## 2. Clonar Repositório

```bash
sudo mkdir -p /var/www
cd /var/www
sudo git clone https://github.com/seu-usuario/stackpilot-b2c.git
sudo chown -R $USER:$USER stackpilot-b2c
cd stackpilot-b2c
```

---

## 3. Configurar Variáveis de Ambiente

```bash
# Copiar template
cp .env.production.example .env

# Gerar chaves seguras
SECRET_KEY=$(openssl rand -hex 32)
ENCRYPTION_KEY=$(openssl rand -hex 16)

# Editar .env
nano .env
```

### Configuração Mínima do .env

```bash
# Database
POSTGRES_USER=stackpilot
POSTGRES_PASSWORD=GERE_UMA_SENHA_FORTE
POSTGRES_DB=stackpilot
DATABASE_URL=postgresql://stackpilot:SUA_SENHA@postgres:5432/stackpilot

# Redis
REDIS_URL=redis://redis:6379/0

# LLM - Escolha UM:
# Opção 1: Claude (Anthropic)
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-api03-xxx...

# Opção 2: OpenAI
# LLM_PROVIDER=openai
# OPENAI_API_KEY=sk-proj-xxx...

# Security
SECRET_KEY=COLE_O_SECRET_KEY_GERADO
ENCRYPTION_KEY=COLE_O_ENCRYPTION_KEY_GERADO

# CORS
ALLOWED_ORIGINS=https://seu-dominio.com

# Environment
ENVIRONMENT=production

# Frontend
NEXT_PUBLIC_API_URL=https://api.seu-dominio.com
NEXT_PUBLIC_APP_NAME=StackPilot
```

---

## 4. Configurar Nginx

### Instalar Nginx e Certbot

```bash
sudo apt update
sudo apt install -y nginx certbot python3-certbot-nginx
```

### Configurar Sites

```bash
# API Backend
sudo cp nginx/stackpilot-api.conf /etc/nginx/sites-available/stackpilot-api

# Frontend
sudo cp nginx/stackpilot-frontend.conf /etc/nginx/sites-available/stackpilot-frontend

# Ativar sites
sudo ln -sf /etc/nginx/sites-available/stackpilot-api /etc/nginx/sites-enabled/
sudo ln -sf /etc/nginx/sites-available/stackpilot-frontend /etc/nginx/sites-enabled/

# Testar e recarregar
sudo nginx -t
sudo systemctl reload nginx
```

### Gerar Certificados SSL

```bash
# Frontend
sudo certbot --nginx -d seu-dominio.com -d www.seu-dominio.com

# API
sudo certbot --nginx -d api.seu-dominio.com

# Testar renovação
sudo certbot renew --dry-run
```

---

## 5. Iniciar Aplicação

```bash
cd /var/www/stackpilot-b2c

# Build e iniciar containers
docker-compose -f docker-compose.prod.yml up -d --build

# Ver status
docker-compose -f docker-compose.prod.yml ps

# Ver logs
docker-compose -f docker-compose.prod.yml logs -f
```

---

## 6. Configurar Firewall

```bash
sudo ufw allow 22    # SSH
sudo ufw allow 80    # HTTP
sudo ufw allow 443   # HTTPS
sudo ufw enable
```

---

## Comandos Úteis

### Gerenciar Containers

```bash
cd /var/www/stackpilot-b2c

# Iniciar
docker-compose -f docker-compose.prod.yml up -d

# Parar
docker-compose -f docker-compose.prod.yml down

# Reiniciar serviço específico
docker-compose -f docker-compose.prod.yml restart backend

# Rebuild completo
docker-compose -f docker-compose.prod.yml up -d --build --force-recreate
```

### Ver Logs

```bash
# Todos os logs
docker-compose -f docker-compose.prod.yml logs -f

# Logs específicos
docker-compose -f docker-compose.prod.yml logs -f backend
docker-compose -f docker-compose.prod.yml logs -f frontend

# Nginx
tail -f /var/log/nginx/stackpilot-api-error.log
```

### Acessar Containers

```bash
# Backend (bash)
docker-compose -f docker-compose.prod.yml exec backend bash

# Frontend (sh)
docker-compose -f docker-compose.prod.yml exec frontend sh

# PostgreSQL
docker-compose -f docker-compose.prod.yml exec postgres psql -U stackpilot

# Redis
docker-compose -f docker-compose.prod.yml exec redis redis-cli
```

### Backup do Banco

```bash
# Exportar
docker-compose -f docker-compose.prod.yml exec postgres pg_dump -U stackpilot stackpilot > backup_$(date +%Y%m%d).sql

# Restaurar
docker-compose -f docker-compose.prod.yml exec -T postgres psql -U stackpilot stackpilot < backup.sql
```

---

## Troubleshooting

### Erro CORS Duplicado

**Sintoma:** `Access-Control-Allow-Origin` com valores duplicados

**Solução:** CORS deve ser gerenciado apenas pelo FastAPI, não pelo Nginx.

```bash
# Verificar config do Nginx
cat /etc/nginx/sites-available/stackpilot-api | grep -i "access-control"

# Se tiver headers CORS no Nginx, remover e usar a config limpa:
sudo cp nginx/stackpilot-api.conf /etc/nginx/sites-available/stackpilot-api
sudo nginx -t && sudo systemctl reload nginx
```

### Erro LLM "API key is required"

**Causa:** Variável de ambiente não está sendo passada para o container.

```bash
# Verificar .env
grep -E "LLM_PROVIDER|ANTHROPIC_API_KEY|OPENAI_API_KEY" .env

# Verificar se está no container
docker-compose -f docker-compose.prod.yml exec backend env | grep -E "LLM|API_KEY"

# Reiniciar com rebuild
docker-compose -f docker-compose.prod.yml up -d --build backend
```

### Erro ALLOWED_ORIGINS

**Causa:** Formato incorreto no .env

```bash
# CORRETO
ALLOWED_ORIGINS=https://seu-dominio.com

# ERRADO (não use aspas ou colchetes)
ALLOWED_ORIGINS="https://seu-dominio.com"
ALLOWED_ORIGINS=["https://seu-dominio.com"]
```

### Container não inicia

```bash
# Ver logs de erro
docker-compose -f docker-compose.prod.yml logs backend

# Verificar status
docker-compose -f docker-compose.prod.yml ps -a

# Limpar e recomeçar
docker-compose -f docker-compose.prod.yml down
docker-compose -f docker-compose.prod.yml up -d --build
```

### Erro 502 Bad Gateway

```bash
# Verificar se containers estão rodando
docker-compose -f docker-compose.prod.yml ps

# Verificar portas
sudo netstat -tlnp | grep -E '3000|8000'

# Testar diretamente
curl http://localhost:8000/health
curl http://localhost:3000
```

---

## Script de Deploy Automático

Criar `/var/www/stackpilot-b2c/deploy.sh`:

```bash
#!/bin/bash
echo "🚀 Iniciando deploy..."

cd /var/www/stackpilot-b2c

# Pull
git pull origin main

# Rebuild
docker-compose -f docker-compose.prod.yml up -d --build

# Aguardar
sleep 15

# Status
docker-compose -f docker-compose.prod.yml ps

# Health check
curl -s http://localhost:8000/health
```

Usar:

```bash
chmod +x deploy.sh
./deploy.sh
```

---

## Operações de Teste (Beta)

### Resetar Onboarding de um Número

Útil durante a fase beta para deixar um número WhatsApp passar pelo onboarding novamente.

**Via script no servidor (sem precisar de token JWT):**

```bash
cd /var/www/stackpilot-b2c

# Soft reset: desvincula o user do contact, limpa o estado de onboarding.
# A conta do User é mantida no banco.
docker compose -f docker-compose.prod.yml exec backend \
    python scripts/reset_onboarding.py +5511999990000

# Hard reset: apaga o User inteiro (credenciais, workspace, histórico).
# Use para simular uma pessoa completamente nova.
docker compose -f docker-compose.prod.yml exec backend \
    python scripts/reset_onboarding.py +5511999990000 --hard

# Dry run: só mostra o que faria, sem alterar nada.
docker compose -f docker-compose.prod.yml exec backend \
    python scripts/reset_onboarding.py +5511999990000 --dry
```

**Via endpoint admin (requer JWT de admin):**

```bash
# Soft reset
curl -X POST https://api.stackpilot-ai.com/api/v1/admin/reset-onboarding \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+5511999990000"}'

# Hard reset
curl -X POST https://api.stackpilot-ai.com/api/v1/admin/reset-onboarding \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+5511999990000", "hard": true}'
```

| Modo | O que faz |
|------|-----------|
| **Soft** (padrão) | Desvincula número do User + limpa estado de onboarding. Conta mantida. |
| **Hard** | Deleta o User + credenciais + workspace. Simula pessoa nova. |

---

## Checklist de Deploy

- [ ] Docker e Docker Compose instalados
- [ ] Repositório clonado em `/var/www/stackpilot-b2c`
- [ ] Arquivo `.env` configurado
- [ ] DNS apontando para o servidor
- [ ] Containers rodando: `docker-compose ps`
- [ ] Nginx configurado e SSL ativo
- [ ] Firewall configurado (22, 80, 443)
- [ ] Teste: `curl https://api.seu-dominio.com/health`

---

## Atualização

Para atualizar a aplicação:

```bash
cd /var/www/stackpilot-b2c
git pull origin main
docker-compose -f docker-compose.prod.yml up -d --build
```

Ou use o script `./deploy.sh`.
