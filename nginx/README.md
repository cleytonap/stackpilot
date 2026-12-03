# Configurações Nginx - StackPilot

## Arquitetura

```
stackpilot-ai.com (Frontend)
    ↓
    Nginx → Docker Container :3000

api.stackpilot-ai.com (Backend API)
    ↓
    Nginx → Docker Container :8000
```

## Pré-requisitos

**IMPORTANTE:** Configure os registros DNS ANTES de prosseguir:

| Tipo | Nome | Valor |
|------|------|-------|
| A | `stackpilot-ai.com` | IP do servidor |
| A | `www.stackpilot-ai.com` | IP do servidor |
| A | `api.stackpilot-ai.com` | IP do servidor |

## Instalação

### 1. Copiar arquivos de configuração

```bash
# No servidor
cd /var/www/stackpilot-b2c

# Copiar configurações (sem SSL - será adicionado pelo Certbot)
sudo cp nginx/stackpilot-api.conf /etc/nginx/sites-available/stackpilot-api
sudo cp nginx/stackpilot-frontend.conf /etc/nginx/sites-available/stackpilot-frontend

# Ativar sites
sudo ln -s /etc/nginx/sites-available/stackpilot-api /etc/nginx/sites-enabled/
sudo ln -s /etc/nginx/sites-available/stackpilot-frontend /etc/nginx/sites-enabled/

# Testar configuração
sudo nginx -t

# Se OK, recarregar
sudo systemctl reload nginx
```

### 2. Gerar certificados SSL com Certbot

```bash
# Instalar Certbot
sudo apt install -y certbot python3-certbot-nginx

# Frontend (Certbot vai modificar o arquivo automaticamente)
sudo certbot --nginx -d stackpilot-ai.com -d www.stackpilot-ai.com

# API (Certbot vai modificar o arquivo automaticamente)
sudo certbot --nginx -d api.stackpilot-ai.com

# Testar renovação automática
sudo certbot renew --dry-run
```

**O que o Certbot faz:**
- Gera certificados SSL
- Modifica automaticamente os arquivos do Nginx
- Adiciona redirecionamento HTTP → HTTPS
- Configura renovação automática

## Verificação

```bash
# Testar frontend
curl https://stackpilot-ai.com

# Testar API
curl https://api.stackpilot-ai.com/health

# Ver logs
tail -f /var/log/nginx/stackpilot-frontend-access.log
tail -f /var/log/nginx/stackpilot-api-access.log
```

## Troubleshooting

### Erro 502 Bad Gateway

```bash
# Verificar se containers estão rodando
docker-compose -f docker-compose.prod.yml ps

# Verificar se portas estão escutando
sudo netstat -tlnp | grep -E '3000|8000'

# Testar diretamente
curl http://localhost:3000
curl http://localhost:8000/health
```

### CORS Error

Verifique se o `ALLOWED_ORIGINS` no `.env` está correto:
```bash
grep ALLOWED_ORIGINS .env
# Deve ser: ALLOWED_ORIGINS=https://stackpilot-ai.com
```

### SSL não funciona

```bash
# Verificar certificados
sudo certbot certificates

# Renovar manualmente
sudo certbot renew --dry-run
```
