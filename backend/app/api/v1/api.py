"""API v1 Router"""
from fastapi import APIRouter
from app.api.v1.endpoints import auth, credentials, chat, chat_stream, llm, oauth, waitlist, password_reset, dashboard, admin, subscription, workspace, webhooks, channels, knowledge, users, connect, integrations, billing


api_router = APIRouter()

# Include auth endpoints
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])

# Include user profile endpoints (WhatsApp linking, etc.)
api_router.include_router(users.router, prefix="/users", tags=["Users"])

# Include subscription/plans endpoints
api_router.include_router(subscription.router, prefix="/subscription", tags=["Subscription"])

# Include workspace endpoints
api_router.include_router(workspace.router, prefix="/workspaces", tags=["Workspaces"])

# Include credentials endpoints
api_router.include_router(credentials.router, prefix="/credentials", tags=["Credentials"])

# Include chat endpoints
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"])

# Include chat streaming endpoints (SSE for real-time feedback)
api_router.include_router(chat_stream.router, prefix="/chat", tags=["Chat Streaming"])

# Include LLM configuration endpoints
api_router.include_router(llm.router, prefix="/llm", tags=["LLM"])

# Include OAuth endpoints
api_router.include_router(oauth.router, prefix="/oauth", tags=["OAuth"])

# Include waitlist and invite endpoints
api_router.include_router(waitlist.router, prefix="/waitlist", tags=["Waitlist"])

# Include password reset endpoints
api_router.include_router(password_reset.router, prefix="/password-reset", tags=["Password Reset"])

# Include dashboard endpoints
api_router.include_router(dashboard.router, prefix="/dashboards", tags=["Dashboards"])

# Include admin endpoints (requires admin role)
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])

# Multicanal: Webhooks para receber mensagens de canais externos
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])

# Multicanal: Gerenciamento de canais de atendimento
api_router.include_router(channels.router, prefix="/channels", tags=["Channels"])

# Multicanal: Base de conhecimento para IA
api_router.include_router(knowledge.router, prefix="/knowledge", tags=["Knowledge Base"])

# Onboarding: Links seguros para conexão de API keys via WhatsApp
api_router.include_router(connect.router, prefix="/connect", tags=["Connect"])

# Catálogo público de integrações (providers disponíveis, auth_type, instruções)
api_router.include_router(integrations.router, prefix="/integrations", tags=["Integrations"])

# Billing: checkout, webhook, plan management
api_router.include_router(billing.router, prefix="/billing", tags=["Billing"])
