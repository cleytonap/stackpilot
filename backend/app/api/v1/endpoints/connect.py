"""
Connect Endpoints - Links seguros para conexão de API keys

Permite que usuários colem API keys via web em vez de WhatsApp.
Os tokens são gerados durante o onboarding e expiram em 30 minutos.
"""

import asyncio
import logging
from datetime import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.connect_token import ConnectToken
from app.models.user import User
from app.models.contact import Contact
from app.core.encryption import encryption_service
from app.agents.registry import get_agent_registry

logger = logging.getLogger(__name__)

router = APIRouter()

PROVIDER_DISPLAY = {
    "asaas": "Asaas",
    "google_calendar": "Google Calendar",
    "mercadopago": "MercadoPago",
    "pagseguro": "PagSeguro",
    "rdstation": "RD Station",
    "rdstation_crm": "RD Station CRM",
    "rdstation_marketing": "RD Station Marketing",
    "slack": "Slack",
    "contaazul": "Conta Azul",
}


class ConnectTokenInfo(BaseModel):
    """Info about a connect token (returned to the frontend page)."""
    provider: str
    user_name: str
    expired: bool
    used: bool
    valid: bool
    auth_type: str  # "api_key" | "oauth"


class OAuthUrlResponse(BaseModel):
    """OAuth authorization URL for OAuth providers."""
    authorization_url: str


class SubmitKeyRequest(BaseModel):
    """Request to submit an API key via connect link."""
    api_key: str


class SubmitKeyResponse(BaseModel):
    """Response after submitting an API key."""
    success: bool
    message: str
    provider: str


# Google OAuth constants (mirrored from oauth.py for the public connect flow)
_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_CALENDAR_SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
]

# PagBank OAuth constants
_PAGSEGURO_AUTH_URL = "https://connect.pagbank.com.br/oauth2/authorize"
_PAGSEGURO_SANDBOX_AUTH_URL = "https://connect.sandbox.pagbank.com.br/oauth2/authorize"
_PAGSEGURO_SCOPES = "payments.read payments.create payments.refund accounts.read"

# MercadoPago OAuth constants
_MERCADOPAGO_AUTH_URL = "https://auth.mercadopago.com/authorization"

# Conta Azul OAuth constants
_CONTAAZUL_AUTH_URL = "https://auth.contaazul.com/login"
_CONTAAZUL_SCOPES = "openid profile aws.cognito.signin.user.admin"


@router.get("/{token_id}", response_model=ConnectTokenInfo)
async def get_connect_token_info(
    token_id: str,
    db: Session = Depends(get_db),
):
    """
    Get info about a connect token (for the frontend page).

    No authentication required — the token ID itself is the auth.
    """
    token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link não encontrado ou inválido."
        )

    user = db.query(User).filter(User.id == token.user_id).first()
    user_name = user.full_name or user.email.split("@")[0] if user else "Usuário"

    registry = get_agent_registry()
    agent = registry.get_agent(token.provider)
    auth_type = agent.auth_type if agent else "api_key"

    return ConnectTokenInfo(
        provider=token.provider,
        user_name=user_name,
        expired=token.is_expired,
        used=token.used,
        valid=token.is_valid,
        auth_type=auth_type,
    )


@router.get("/{token_id}/oauth-url", response_model=OAuthUrlResponse)
async def get_oauth_url(
    token_id: str,
    db: Session = Depends(get_db),
):
    """
    Return the OAuth authorization URL for OAuth-based providers.

    No authentication required — the ConnectToken UUID is the auth.
    The state encodes the token_id with a 'ct_' prefix so the OAuth
    callback can distinguish this flow from the authenticated app flow.
    """
    token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()

    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link não encontrado.")
    if token.used:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Este link já foi utilizado.")
    if token.is_expired:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Este link expirou.")

    registry = get_agent_registry()
    agent = registry.get_agent(token.provider)

    if not agent or agent.auth_type != "oauth":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este provider não usa autenticação OAuth.",
        )

    if token.provider == "google_calendar":
        if not settings.GOOGLE_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Google OAuth não está configurado neste ambiente.",
            )
        params = {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(_GOOGLE_CALENDAR_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": f"ct_{token_id}",
        }
        auth_url = f"{_GOOGLE_AUTH_URL}?{urlencode(params)}"
        return OAuthUrlResponse(authorization_url=auth_url)

    if token.provider == "pagseguro":
        if not settings.PAGSEGURO_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="PagBank OAuth não está configurado neste ambiente.",
            )
        base = _PAGSEGURO_SANDBOX_AUTH_URL if settings.DEBUG else _PAGSEGURO_AUTH_URL
        params = {
            "client_id": settings.PAGSEGURO_CLIENT_ID,
            "redirect_uri": settings.PAGSEGURO_REDIRECT_URI,
            "response_type": "code",
            "scope": _PAGSEGURO_SCOPES,
            "state": f"ct_{token_id}",
        }
        auth_url = f"{base}?{urlencode(params)}"
        return OAuthUrlResponse(authorization_url=auth_url)

    if token.provider == "mercadopago":
        if not settings.MERCADOPAGO_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="MercadoPago OAuth não está configurado neste ambiente.",
            )
        params = {
            "client_id": settings.MERCADOPAGO_CLIENT_ID,
            "redirect_uri": settings.MERCADOPAGO_REDIRECT_URI,
            "response_type": "code",
            "platform_id": "mp",
            "state": f"ct_{token_id}",
        }
        auth_url = f"{_MERCADOPAGO_AUTH_URL}?{urlencode(params)}"
        return OAuthUrlResponse(authorization_url=auth_url)

    if token.provider == "contaazul":
        if not settings.CONTAAZUL_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Conta Azul OAuth não está configurado neste ambiente.",
            )
        params = {
            "response_type": "code",
            "client_id": settings.CONTAAZUL_CLIENT_ID,
            "redirect_uri": settings.CONTAAZUL_REDIRECT_URI,
            "scope": _CONTAAZUL_SCOPES,
            "state": f"ct_{token_id}",
        }
        auth_url = f"{_CONTAAZUL_AUTH_URL}?{urlencode(params)}"
        return OAuthUrlResponse(authorization_url=auth_url)

    # TODO: Implementar OAuth para Slack (requer SLACK_CLIENT_ID e SLACK_REDIRECT_URI)
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"OAuth para '{token.provider}' ainda não implementado.",
    )


@router.post("/{token_id}/submit", response_model=SubmitKeyResponse)
async def submit_api_key(
    token_id: str,
    request: SubmitKeyRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Submit an API key via the secure connect link.

    Validates the key with the provider, creates an APICredential,
    marks the onboarding as complete, and triggers a proactive WOW
    notification on WhatsApp with real data from the provider.
    """
    # 1. Buscar e validar token
    token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link não encontrado."
        )

    if token.used:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Este link já foi utilizado."
        )

    if token.is_expired:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Este link expirou. Peça um novo link no WhatsApp."
        )

    # 2a. Bloquear submit para providers OAuth
    registry = get_agent_registry()
    agent = registry.get_agent(token.provider)
    if agent and agent.auth_type == "oauth":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"{agent.display_name} usa autenticação OAuth. "
                "Use o botão de autorização na página do link."
            ),
        )

    api_key = request.api_key.strip()
    if not api_key or len(api_key) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key inválida. Verifique e tente novamente."
        )

    # 2b. Validar a key com o provider
    validation = await _validate_api_key(token.provider, api_key)
    if not validation["valid"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=validation["error"]
        )

    # 3. Criar APICredential
    from app.models.api_credential import APICredential

    existing = db.query(APICredential).filter(
        APICredential.user_id == token.user_id,
        APICredential.provider == token.provider,
    ).first()

    if existing:
        existing.encrypted_token = encryption_service.encrypt(api_key)
        existing.is_active = True
        logger.info(f"[Connect] Updated credential for user {token.user_id}, provider={token.provider}")
    else:
        user = db.query(User).filter(User.id == token.user_id).first()
        workspace = user.get_primary_workspace() if user else None

        credential = APICredential(
            user_id=token.user_id,
            workspace_id=workspace.id if workspace else None,
            provider=token.provider,
            encrypted_token=encryption_service.encrypt(api_key),
            is_active=True,
            nickname=validation.get("label", f"{token.provider} via WhatsApp"),
        )
        db.add(credential)
        logger.info(f"[Connect] Created credential for user {token.user_id}, provider={token.provider}")

    # 4. Marcar token como usado
    token.used = True
    token.used_at = datetime.utcnow()

    # 5. Marcar onboarding como completo no contact
    contact = db.query(Contact).filter(
        Contact.user_id == token.user_id,
        Contact.channel_type == "whatsapp",
    ).first()

    if contact:
        from app.channels.onboarding_service import OnboardingService
        onboarding = OnboardingService(db)
        onboarding.mark_onboarding_complete(contact, token.provider)

    db.commit()

    # Analytics: integration connected
    from app.services.analytics import get_analytics
    get_analytics().track(
        "integration_connected",
        user_id=str(token.user_id),
        properties={"provider": token.provider},
    )

    # 6. WOW moment: notificação proativa com dados reais (fire-and-forget)
    user_id = token.user_id
    provider = token.provider
    background_tasks.add_task(
        _send_first_win_whatsapp,
        user_id=user_id,
        provider=provider,
        validation_label=validation.get("label", ""),
    )

    provider_display = PROVIDER_DISPLAY.get(provider, provider)

    return SubmitKeyResponse(
        success=True,
        message=(
            f"{provider_display} conectado com sucesso! "
            "Pode fechar esta página — já estou te mandando um resumo no WhatsApp."
        ),
        provider=provider,
    )


async def _send_first_win_whatsapp(
    user_id: int,
    provider: str,
    validation_label: str,
) -> None:
    """
    Notificação proativa pós-connect: envia dados reais do provider no WhatsApp.

    Cria sua própria sessão de DB (roda em background após o request terminar).
    """
    from app.db.session import SessionLocal
    from app.models.channel import Channel
    from app.api.v1.endpoints.webhooks import get_adapter_for_channel
    from app.channels.base import ChannelResponse

    db = SessionLocal()
    try:
        # Buscar user e número de WhatsApp
        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.whatsapp_phone:
            logger.warning(f"[Connect/FirstWin] User {user_id} has no whatsapp_phone")
            return

        # Buscar o canal owner (is_owner_channel=True)
        owner_channel = db.query(Channel).filter(
            Channel.is_owner_channel == True
        ).first()
        if not owner_channel:
            logger.warning("[Connect/FirstWin] No owner channel found — skipping proactive message")
            return

        # Criar adaptador para o canal owner
        try:
            adapter = get_adapter_for_channel(owner_channel)
        except Exception as e:
            logger.error(f"[Connect/FirstWin] Failed to create adapter: {e}")
            return

        # Montar query contextual por provider para buscar dados reais
        provider_queries = {
            "asaas": "Me mostre: saldo disponível atual, cobranças vencidas (quantidade e valor total) e total de clientes ativos. Formato resumido.",
            "mercadopago": "Me mostre: saldo disponível atual e resumo das cobranças recentes. Formato resumido.",
            "pagseguro": (
                "Me mostre em formato resumido: "
                "1) saldo disponível, "
                "2) total faturado nos últimos 30 dias com quantidade de transações, "
                "3) cobranças com status WAITING e OVERDUE"
            ),
            "contaazul": "Me mostre em formato resumido: 1) saldo das contas financeiras, 2) total de contas a receber pendentes, 3) total de contas a pagar pendentes.",
            "google_calendar": "Quais são meus próximos eventos de hoje e amanhã?",
            "rdstation": "Quantos leads tenho e quais são os mais recentes?",
            "rdstation_crm": "Me mostre um resumo: quantos contatos, oportunidades abertas e tarefas pendentes tenho no CRM?",
            "rdstation_marketing": "Me mostre um resumo do funil de marketing e quantos leads entraram nos últimos 30 dias.",
            "slack": "Confirme que o Slack está conectado e mostre os últimos canais.",
        }
        query = provider_queries.get(
            provider,
            f"Confirme que {provider} está conectado e mostre um resumo dos dados disponíveis."
        )

        # Chamar o orchestrator com o user correto
        try:
            from app.orchestrator.query_orchestrator import QueryOrchestrator
            from app.llm.factory import LLMFactory
            from app.core.config import settings
            from app.agents.registry import get_agent_registry

            try:
                from app.llm.fallback import LLMWithFallback
                providers = LLMFactory.get_fallback_order(settings)
                llm = LLMWithFallback(settings) if len(providers) > 1 else LLMFactory.create_from_config(settings)
            except Exception:
                llm = LLMFactory.create_from_config(settings)

            orchestrator = QueryOrchestrator(
                llm_provider=llm,
                agent_registry=get_agent_registry(),
                db=db,
            )
            result = await orchestrator.process_query_verified(
                user=user,
                query=query,
                conversation_history=[],
                knowledge_context=None,
                timezone="America/Sao_Paulo",
            )
            data_summary = result.content
        except Exception as e:
            logger.error(f"[Connect/FirstWin] Orchestrator failed: {e}")
            # Fallback: mensagem sem dados reais mas ainda WOW
            provider_display = PROVIDER_DISPLAY.get(provider, provider)
            data_summary = (
                f"Sua conta {provider_display} está conectada e pronta!\n\n"
                "Agora você pode me perguntar qualquer coisa sobre seus dados."
            )

        provider_display = PROVIDER_DISPLAY.get(provider, provider)
        message = (
            f"✅ *{provider_display} conectado!*\n\n"
            f"{data_summary}\n\n"
            "🚀 Agora é só perguntar o que quiser aqui no WhatsApp!"
        )

        send_result = await adapter.send_message(
            to=user.whatsapp_phone,
            response=ChannelResponse(content=message),
        )

        if send_result.success:
            logger.info(
                f"[Connect/FirstWin] Proactive message sent to {user.whatsapp_phone} "
                f"(user={user_id}, provider={provider})"
            )
        else:
            logger.error(
                f"[Connect/FirstWin] Failed to send proactive message: {send_result.error}"
            )

    except Exception as e:
        logger.exception(f"[Connect/FirstWin] Unexpected error: {e}")
    finally:
        db.close()


async def _validate_api_key(provider: str, api_key: str) -> dict:
    """
    Valida uma API key com o provider.

    Returns dict com {"valid": bool, "error": str, "label": str}
    """
    import httpx

    if provider == "asaas_sandbox":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api-sandbox.asaas.com/v3/finance/balance",
                    headers={"access_token": api_key}
                )

                if response.status_code == 200:
                    data = response.json()
                    balance = data.get("balance", "N/A")
                    return {
                        "valid": True,
                        "label": f"Asaas Sandbox (saldo: R$ {balance})",
                    }
                elif response.status_code == 401:
                    return {
                        "valid": False,
                        "error": "API key inválida. Verifique no painel do Asaas Sandbox.",
                    }
                else:
                    return {
                        "valid": False,
                        "error": f"Erro ao validar com o Asaas Sandbox (HTTP {response.status_code}). Tente novamente.",
                    }
        except httpx.TimeoutException:
            return {
                "valid": False,
                "error": "Timeout ao conectar com o Asaas Sandbox. Tente novamente.",
            }
        except Exception as e:
            logger.error(f"Asaas Sandbox validation error: {e}")
            return {
                "valid": False,
                "error": "Erro ao validar a key. Tente novamente.",
            }

    elif provider == "asaas":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.asaas.com/v3/finance/balance",
                    headers={"access_token": api_key}
                )

                if response.status_code == 200:
                    data = response.json()
                    balance = data.get("balance", "N/A")
                    return {
                        "valid": True,
                        "label": f"Asaas (saldo: R$ {balance})",
                    }
                elif response.status_code == 401:
                    return {
                        "valid": False,
                        "error": "API key inválida. Verifique no painel do Asaas.",
                    }
                else:
                    return {
                        "valid": False,
                        "error": f"Erro ao validar com o Asaas (HTTP {response.status_code}). Tente novamente.",
                    }
        except httpx.TimeoutException:
            return {
                "valid": False,
                "error": "Timeout ao conectar com o Asaas. Tente novamente.",
            }
        except Exception as e:
            logger.error(f"Asaas validation error: {e}")
            return {
                "valid": False,
                "error": "Erro ao validar a key. Tente novamente.",
            }

    elif provider == "mercadopago":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.mercadopago.com/users/me",
                    headers={"Authorization": f"Bearer {api_key}"}
                )
                if response.status_code == 200:
                    data = response.json()
                    email = data.get("email", "")
                    return {"valid": True, "label": f"Mercado Pago ({email})" if email else "Mercado Pago"}
                else:
                    return {
                        "valid": False,
                        "error": "Access Token inválido. Verifique no painel do MercadoPago.",
                    }
        except Exception as e:
            logger.error(f"MercadoPago validation error: {e}")
            return {"valid": False, "error": "Erro ao validar com o MercadoPago. Tente novamente."}

    elif provider == "mercadopago_sandbox":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.mercadopago.com/users/me",
                    headers={"Authorization": f"Bearer {api_key}"}
                )
                if response.status_code == 200:
                    data = response.json()
                    email = data.get("email", "")
                    return {
                        "valid": True,
                        "label": f"Mercado Pago Sandbox ({email})" if email else "Mercado Pago Sandbox",
                    }
                else:
                    return {
                        "valid": False,
                        "error": "Access Token de teste inválido. Verifique no painel do MercadoPago Developers.",
                    }
        except Exception as e:
            logger.error(f"MercadoPago Sandbox validation error: {e}")
            return {"valid": False, "error": "Erro ao validar com o MercadoPago. Tente novamente."}

    elif provider == "pagseguro":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://api.pagseguro.com/orders",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "x-api-version": "4.0",
                    },
                    params={"limit": 1},
                )
                if response.status_code in [200, 204]:
                    return {"valid": True, "label": "PagBank/PagSeguro"}
                elif response.status_code == 401:
                    return {
                        "valid": False,
                        "error": "Token inválido. Verifique em Vendas → Integrações → Token.",
                    }
                else:
                    return {
                        "valid": False,
                        "error": f"Erro ao validar com o PagBank (HTTP {response.status_code}). Tente novamente.",
                    }
        except httpx.TimeoutException:
            return {"valid": False, "error": "Timeout ao conectar com o PagBank. Tente novamente."}
        except Exception as e:
            logger.error(f"PagSeguro validation error: {e}")
            return {"valid": False, "error": "Erro ao validar o token. Tente novamente."}

    elif provider == "google_calendar":
        # Google Calendar usa OAuth, não API key direta
        return {"valid": True, "label": "Google Calendar"}

    elif provider == "contaazul":
        # Conta Azul usa OAuth, não API key direta
        return {"valid": True, "label": "Conta Azul"}

    elif provider in ("rdstation", "rdstation_crm", "rdstation_marketing", "slack"):
        return {"valid": True, "label": PROVIDER_DISPLAY.get(provider, provider)}

    else:
        logger.warning(f"[Connect] No validation implemented for provider: {provider}")
        return {"valid": True, "label": provider}
