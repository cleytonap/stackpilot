# StackPilot 🚀

> Plataforma de Atendimento Multicanal com IA

StackPilot permite **automatizar atendimento ao cliente** no WhatsApp e outros canais. A IA responde usando dados reais do seu negócio - cobranças, agenda, base de conhecimento.

**🌐 Produção:** [stackpilot-ai.com](https://stackpilot-ai.com)

---

## ✨ Funcionalidades

### 💬 Atendimento WhatsApp
```
🧑 "Qual o status do meu pagamento?"
🤖 "Encontrei uma cobrança em aberto de R$ 150,00 com vencimento em 25/01.
    Posso gerar o link de pagamento via Pix?"
```

### 📚 Base de Conhecimento
- Upload de PDFs, planilhas, textos
- IA responde baseada nos documentos
- Exemplo: Manual do hóspede, tabela de preços

### 🔗 Integrações
| Integração | O que a IA pode fazer |
|------------|----------------------|
| **Asaas** | Consultar cobranças, gerar boletos |
| **Google Calendar** | Ver agenda, verificar disponibilidade |
| **MercadoPago** | Consultar pagamentos, gerar QR Code Pix |
| **PagSeguro** | Status de transações |

### ⚙️ Configuração da IA
- Prompt customizado em português
- Tom de voz configurável
- Políticas de ação (o que a IA pode/não pode fazer)
- Horário de atendimento

---

## 🛠️ Stack

| Camada | Tecnologia |
|--------|------------|
| **Backend** | FastAPI, Python 3.11, PostgreSQL, Redis |
| **Frontend** | Next.js 14, TypeScript, TailwindCSS |
| **LLM** | Claude 3.5 Sonnet / GPT-4 / Gemini |
| **Deploy** | Docker, Nginx, Ubuntu |

---

## 🚀 Setup Local (Docker)

```bash
# 1. Clone
git clone https://github.com/seu-usuario/stackpilot-b2c.git
cd stackpilot-b2c

# 2. Configure
cp .env.docker.example .env.docker
# Edite .env.docker e adicione suas chaves de API

# 3. Suba
docker-compose up -d

# 4. Acesse
# Frontend: http://localhost:3000
# Backend:  http://localhost:8000
# API Docs: http://localhost:8000/docs
```

---

## 📚 Documentação

| Documento | Descrição |
|-----------|-----------|
| [docs/DEPLOY.md](docs/DEPLOY.md) | Deploy em servidor Ubuntu |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitetura técnica |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Planejamento de versões |
| [docs/PIVOT_ROADMAP.md](docs/PIVOT_ROADMAP.md) | Detalhes do sistema de canais |

---

## 📅 Roadmap

### ✅ Concluído
- Autenticação e multi-workspace
- Chat interno com IA
- Integrações: Asaas, MercadoPago, PagSeguro, Google Calendar
- **Atendimento via WhatsApp** (Twilio)
- **Base de Conhecimento** (PDFs, planilhas)
- **Configuração de IA personalizável**

### 🚧 Em Desenvolvimento
- Instagram Direct
- Busca semântica na base de conhecimento
- Dashboard de analytics

### 📋 Planejado
- Telegram, Email
- Multi-atendente
- White-label

---

## 📄 Licença

MIT License