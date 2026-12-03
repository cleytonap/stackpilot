"""OAuth endpoints for third-party integrations"""
import httpx
import json
import logging
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlencode
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from typing import Optional

from app.core.deps import get_db, get_current_active_user
from app.core.config import settings
from app.core.encryption import encryption_service
from app.models.user import User
from app.models.api_credential import APICredential
from app.models.connect_token import ConnectToken
from app.models.contact import Contact

logger = logging.getLogger(__name__)

router = APIRouter()

# Google OAuth Configuration
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# Scopes for Google Calendar
GOOGLE_CALENDAR_SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly"
]

# In-memory state storage for authenticated app flow (use Redis in production)
oauth_states = {}


@router.get("/google/authorize")
async def google_authorize(
    current_user: User = Depends(get_current_active_user)
):
    """
    Initiate Google OAuth flow (authenticated app flow — requires JWT).

    Returns the authorization URL that the frontend should redirect to.
    For the WhatsApp/connect-page flow, use GET /connect/{token_id}/oauth-url instead.
    """
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google OAuth not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."
        )

    # Generate state token to prevent CSRF
    state = secrets.token_urlsafe(32)

    # Store state with user info (expires in 10 minutes)
    oauth_states[state] = {
        "user_id": current_user.id,
        "created_at": datetime.utcnow(),
        "provider": "google_calendar"
    }

    # Build authorization URL
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GOOGLE_CALENDAR_SCOPES),
        "access_type": "offline",  # Required to get refresh_token
        "prompt": "consent",  # Force consent screen to get refresh_token
        "state": state
    }

    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    return {
        "authorization_url": auth_url,
        "state": state
    }


@router.get("/google/callback")
async def google_callback(
    background_tasks: BackgroundTasks,
    code: str = Query(...),
    state: str = Query(...),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Handle Google OAuth callback.

    Supports two flows detected by the state prefix:
    - 'ct_{token_id}': ConnectToken flow (WhatsApp link, unauthenticated)
    - anything else:   Authenticated app flow (IntegrationModal with JWT)
    """
    frontend_url = settings.ALLOWED_ORIGINS.split(",")[0]
    is_connect_token_flow = state.startswith("ct_")

    def _error_redirect(msg: str) -> RedirectResponse:
        if is_connect_token_flow:
            token_id = state[3:]
            return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_error={msg}")
        return RedirectResponse(url=f"{frontend_url}/chat?oauth_error={msg}")

    # --- Handle errors from Google ---
    if error:
        return _error_redirect(error)

    # --- Resolve user_id from state ---
    if is_connect_token_flow:
        token_id = state[3:]
        connect_token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()
        if not connect_token:
            return _error_redirect("invalid_token")
        if connect_token.used:
            return _error_redirect("token_already_used")
        if connect_token.is_expired:
            return _error_redirect("token_expired")
        user_id = connect_token.user_id
    else:
        if state not in oauth_states:
            return _error_redirect("invalid_state")
        state_data = oauth_states.pop(state)
        if datetime.utcnow() - state_data["created_at"] > timedelta(minutes=10):
            return _error_redirect("state_expired")
        user_id = state_data["user_id"]

    # --- Exchange authorization code for tokens ---
    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI
                },
                timeout=30.0
            )

            if token_response.status_code != 200:
                error_data = token_response.json()
                error_msg = error_data.get("error_description", error_data.get("error", "token_exchange_failed"))
                return _error_redirect(error_msg)

            tokens = token_response.json()

    except Exception:
        return _error_redirect("network_error")

    # --- Get user email from Google (for credential nickname) ---
    email = None
    try:
        async with httpx.AsyncClient() as client:
            userinfo_response = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
                timeout=10.0
            )
            if userinfo_response.status_code == 200:
                userinfo = userinfo_response.json()
                email = userinfo.get("email", "")
    except Exception:
        pass

    # --- Store tokens as credential ---
    token_data = {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": (datetime.utcnow() + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat(),
        "scope": tokens.get("scope", "")
    }
    encrypted_token = encryption_service.encrypt(json.dumps(token_data))

    existing = db.query(APICredential).filter(
        APICredential.user_id == user_id,
        APICredential.provider == "google_calendar"
    ).first()

    if existing:
        existing.encrypted_token = encrypted_token
        existing.is_active = True
        existing.nickname = email or existing.nickname
    else:
        user = db.query(User).filter(User.id == user_id).first()
        workspace = user.get_primary_workspace() if user else None
        credential = APICredential(
            user_id=user_id,
            workspace_id=workspace.id if workspace else None,
            provider="google_calendar",
            nickname=email or "Google Calendar",
            encrypted_token=encrypted_token,
            is_active=True
        )
        db.add(credential)

    # --- ConnectToken flow: close the WhatsApp loop ---
    if is_connect_token_flow:
        connect_token.used = True
        connect_token.used_at = datetime.utcnow()

        # Mark onboarding complete for WhatsApp users
        contact = db.query(Contact).filter(
            Contact.user_id == user_id,
            Contact.channel_type == "whatsapp",
        ).first()
        if contact:
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(db)
            onboarding.mark_onboarding_complete(contact, "google_calendar")

        db.commit()

        from app.services.analytics import get_analytics
        get_analytics().track(
            "integration_connected",
            user_id=str(user_id),
            properties={"provider": "google_calendar"},
        )

        # Fire WhatsApp first-win notification (same as API key flow)
        from app.api.v1.endpoints.connect import _send_first_win_whatsapp
        background_tasks.add_task(
            _send_first_win_whatsapp,
            user_id=user_id,
            provider="google_calendar",
            validation_label=email or "Google Calendar",
        )

        logger.info(
            f"[OAuth/ConnectToken] google_calendar connected for user {user_id}, "
            f"token={token_id}, email={email}"
        )
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_success=true")

    # --- Authenticated app flow: redirect to chat ---
    db.commit()

    from app.services.analytics import get_analytics
    get_analytics().track(
        "integration_connected",
        user_id=str(user_id),
        properties={"provider": "google_calendar"},
    )

    logger.info(f"[OAuth/App] google_calendar connected for user {user_id}, email={email}")
    return RedirectResponse(url=f"{frontend_url}/chat?oauth_success=google_calendar")


@router.post("/google/refresh")
async def google_refresh_token(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Refresh Google OAuth token.

    Uses the stored refresh_token to get a new access_token.
    """
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "google_calendar",
        APICredential.is_active == True
    ).first()

    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Google Calendar credential not found"
        )

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token data"
        )

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No refresh token available. Please re-authorize."
        )

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token"
                },
                timeout=30.0
            )

            if response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to refresh token. Please re-authorize."
                )

            new_tokens = response.json()

    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error communicating with Google: {str(e)}"
        )

    token_data["access_token"] = new_tokens["access_token"]
    token_data["expires_at"] = (datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))).isoformat()

    if new_tokens.get("refresh_token"):
        token_data["refresh_token"] = new_tokens["refresh_token"]

    credential.encrypted_token = encryption_service.encrypt(json.dumps(token_data))
    db.commit()

    return {
        "success": True,
        "message": "Token refreshed successfully",
        "expires_at": token_data["expires_at"]
    }


@router.get("/google/status")
async def google_oauth_status(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Check Google OAuth connection status."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "google_calendar"
    ).first()

    if not credential:
        return {"connected": False, "provider": "google_calendar"}

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
        expires_at = datetime.fromisoformat(token_data.get("expires_at", "2000-01-01"))
        is_expired = datetime.utcnow() > expires_at
        has_refresh = bool(token_data.get("refresh_token"))
    except Exception:
        is_expired = True
        has_refresh = False

    return {
        "connected": credential.is_active,
        "provider": "google_calendar",
        "nickname": credential.nickname,
        "is_expired": is_expired,
        "can_refresh": has_refresh,
        "created_at": credential.created_at.isoformat() if credential.created_at else None
    }

# ---------------------------------------------------------------------------
# PagBank / PagSeguro OAuth
# ---------------------------------------------------------------------------

def _pagseguro_token_url() -> str:
    return (
        "https://sandbox.api.pagseguro.com/oauth2/token"
        if settings.DEBUG
        else "https://api.pagseguro.com/oauth2/token"
    )

def _pagseguro_account_url() -> str:
    return (
        "https://sandbox.api.pagseguro.com/accounts/me"
        if settings.DEBUG
        else "https://api.pagseguro.com/accounts/me"
    )


@router.get("/pagseguro/callback")
async def pagseguro_callback(
    background_tasks: BackgroundTasks,
    code: str = Query(...),
    state: str = Query(...),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Handle PagBank OAuth callback.

    Supports two flows detected by the state prefix:
    - 'ct_{token_id}': ConnectToken flow (WhatsApp link, unauthenticated)
    - anything else:   Authenticated app flow (IntegrationModal with JWT)
    """
    frontend_url = settings.ALLOWED_ORIGINS.split(",")[0]
    is_connect_token_flow = state.startswith("ct_")

    def _error_redirect(msg: str) -> RedirectResponse:
        if is_connect_token_flow:
            token_id = state[3:]
            return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_error={msg}")
        return RedirectResponse(url=f"{frontend_url}/chat?oauth_error={msg}")

    if error:
        return _error_redirect(error)

    # --- Resolve user_id from state ---
    if is_connect_token_flow:
        token_id = state[3:]
        connect_token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()
        if not connect_token:
            return _error_redirect("invalid_token")
        if connect_token.used:
            return _error_redirect("token_already_used")
        if connect_token.is_expired:
            return _error_redirect("token_expired")
        user_id = connect_token.user_id
    else:
        if state not in oauth_states:
            return _error_redirect("invalid_state")
        state_data = oauth_states.pop(state)
        if datetime.utcnow() - state_data["created_at"] > timedelta(minutes=10):
            return _error_redirect("state_expired")
        user_id = state_data["user_id"]

    # --- Exchange authorization code for tokens ---
    token_url = _pagseguro_token_url()
    token_body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.PAGSEGURO_REDIRECT_URI,
    }
    token_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "x-client-id": settings.PAGSEGURO_CLIENT_ID,
        "x-client-secret": settings.PAGSEGURO_CLIENT_SECRET,
    }
    print(f"[PagBank/OAuth] Token exchange → POST {token_url}", flush=True)
    print(f"[PagBank/OAuth] body={token_body}", flush=True)
    print(f"[PagBank/OAuth] redirect_uri={settings.PAGSEGURO_REDIRECT_URI}", flush=True)
    print(f"[PagBank/OAuth] client_id={settings.PAGSEGURO_CLIENT_ID[:8]}...", flush=True)
    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                token_url,
                json=token_body,
                headers=token_headers,
                timeout=30.0,
            )
            print(
                f"[PagBank/OAuth] Token exchange ← status={token_response.status_code} | "
                f"body={token_response.text[:500]}",
                flush=True,
            )
            if token_response.status_code != 200:
                try:
                    error_data = token_response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_exchange_failed"))
                except Exception:
                    error_msg = f"token_exchange_failed_{token_response.status_code}"
                print(f"[PagBank/OAuth] Error: {error_msg}", flush=True)
                return _error_redirect(error_msg)
            tokens = token_response.json()
    except Exception as e:
        print(f"[PagBank/OAuth] Token exchange exception: {e}", flush=True)
        import traceback; traceback.print_exc()
        return _error_redirect("network_error")

    # --- Optionally get account info for credential nickname ---
    account_url = _pagseguro_account_url()
    account_label = None
    try:
        async with httpx.AsyncClient() as client:
            logger.info(f"[PagBank/OAuth] Account info → GET {account_url}")
            account_response = await client.get(
                account_url,
                headers={"Authorization": f"Bearer {tokens['access_token']}", "x-api-version": "4.0"},
                timeout=10.0,
            )
            logger.info(
                f"[PagBank/OAuth] Account info ← status={account_response.status_code} | "
                f"body={account_response.text[:300]}"
            )
            if account_response.status_code == 200:
                account_data = account_response.json()
                account_label = (
                    account_data.get("name")
                    or account_data.get("email")
                    or account_data.get("document")
                )
    except Exception as e:
        logger.warning(f"[PagBank/OAuth] Account info exception: {e}")

    # --- Store tokens as credential ---
    token_data = {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": (datetime.utcnow() + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat(),
        "scope": tokens.get("scope", ""),
    }
    encrypted_token = encryption_service.encrypt(json.dumps(token_data))

    existing = db.query(APICredential).filter(
        APICredential.user_id == user_id,
        APICredential.provider == "pagseguro",
    ).first()

    if existing:
        existing.encrypted_token = encrypted_token
        existing.is_active = True
        existing.nickname = account_label or existing.nickname
    else:
        user = db.query(User).filter(User.id == user_id).first()
        workspace = user.get_primary_workspace() if user else None
        credential = APICredential(
            user_id=user_id,
            workspace_id=workspace.id if workspace else None,
            provider="pagseguro",
            nickname=account_label or "PagBank",
            encrypted_token=encrypted_token,
            is_active=True,
        )
        db.add(credential)

    # --- ConnectToken flow: close the WhatsApp loop ---
    if is_connect_token_flow:
        connect_token.used = True
        connect_token.used_at = datetime.utcnow()

        contact = db.query(Contact).filter(
            Contact.user_id == user_id,
            Contact.channel_type == "whatsapp",
        ).first()
        if contact:
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(db)
            onboarding.mark_onboarding_complete(contact, "pagseguro")

        db.commit()

        from app.services.analytics import get_analytics
        get_analytics().track(
            "integration_connected",
            user_id=str(user_id),
            properties={"provider": "pagseguro"},
        )

        from app.api.v1.endpoints.connect import _send_first_win_whatsapp
        background_tasks.add_task(
            _send_first_win_whatsapp,
            user_id=user_id,
            provider="pagseguro",
            validation_label=account_label or "PagBank",
        )

        logger.info(
            f"[OAuth/ConnectToken] pagseguro connected for user {user_id}, "
            f"token={token_id}, account={account_label}"
        )
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_success=true")

    # --- Authenticated app flow ---
    db.commit()

    from app.services.analytics import get_analytics
    get_analytics().track(
        "integration_connected",
        user_id=str(user_id),
        properties={"provider": "pagseguro"},
    )

    logger.info(f"[OAuth/App] pagseguro connected for user {user_id}, account={account_label}")
    return RedirectResponse(url=f"{frontend_url}/chat?oauth_success=pagseguro")


@router.post("/pagseguro/refresh")
async def pagseguro_refresh_token(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Refresh PagBank OAuth token using the stored refresh_token."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "pagseguro",
        APICredential.is_active == True,
    ).first()

    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PagBank credential not found",
        )

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token data")

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No refresh token available. Please re-authorize.",
        )

    token_url = _pagseguro_token_url()
    token_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X_CLIENT_ID": settings.PAGSEGURO_CLIENT_ID,
        "X_CLIENT_SECRET": settings.PAGSEGURO_CLIENT_SECRET,
    }
    logger.info(f"[PagBank/Refresh] Token refresh → POST {token_url} | user={current_user.id}")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                token_url,
                json={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                headers=token_headers,
                timeout=30.0,
            )
            logger.info(
                f"[PagBank/Refresh] Token refresh ← status={response.status_code} | "
                f"body={response.text[:300]}"
            )
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_refresh_failed"))
                except Exception:
                    error_msg = f"token_refresh_failed_{response.status_code}"
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error_msg,
                )
            new_tokens = response.json()
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error communicating with PagBank: {str(e)}",
        )

    token_data["access_token"] = new_tokens["access_token"]
    token_data["expires_at"] = (
        datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))
    ).isoformat()
    if new_tokens.get("refresh_token"):
        token_data["refresh_token"] = new_tokens["refresh_token"]

    credential.encrypted_token = encryption_service.encrypt(json.dumps(token_data))
    db.commit()

    return {
        "success": True,
        "message": "Token refreshed successfully",
        "expires_at": token_data["expires_at"],
    }


@router.get("/pagseguro/status")
async def pagseguro_oauth_status(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Check PagBank OAuth connection status."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "pagseguro",
    ).first()

    if not credential:
        return {"connected": False, "provider": "pagseguro"}

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
        expires_at = datetime.fromisoformat(token_data.get("expires_at", "2000-01-01"))
        is_expired = datetime.utcnow() > expires_at
        has_refresh = bool(token_data.get("refresh_token"))
    except Exception:
        is_expired = True
        has_refresh = False

    return {
        "connected": credential.is_active,
        "provider": "pagseguro",
        "nickname": credential.nickname,
        "is_expired": is_expired,
        "can_refresh": has_refresh,
        "created_at": credential.created_at.isoformat() if credential.created_at else None,
    }


# ---------------------------------------------------------------------------
# MercadoPago OAuth
# ---------------------------------------------------------------------------

MERCADOPAGO_TOKEN_URL = "https://api.mercadopago.com/oauth/token"


@router.get("/mercadopago/callback")
async def mercadopago_callback(
    background_tasks: BackgroundTasks,
    code: str = Query(...),
    state: str = Query(...),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Handle MercadoPago OAuth callback.

    Supports two flows detected by the state prefix:
    - 'ct_{token_id}': ConnectToken flow (WhatsApp link, unauthenticated)
    - anything else:   Authenticated app flow (IntegrationModal with JWT)
    """
    frontend_url = settings.ALLOWED_ORIGINS.split(",")[0]
    is_connect_token_flow = state.startswith("ct_")

    def _error_redirect(msg: str) -> RedirectResponse:
        if is_connect_token_flow:
            token_id = state[3:]
            return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_error={msg}")
        return RedirectResponse(url=f"{frontend_url}/chat?oauth_error={msg}")

    if error:
        return _error_redirect(error)

    # --- Resolve user_id from state ---
    if is_connect_token_flow:
        token_id = state[3:]
        connect_token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()
        if not connect_token:
            return _error_redirect("invalid_token")
        if connect_token.used:
            return _error_redirect("token_already_used")
        if connect_token.is_expired:
            return _error_redirect("token_expired")
        user_id = connect_token.user_id
    else:
        if state not in oauth_states:
            return _error_redirect("invalid_state")
        state_data = oauth_states.pop(state)
        if datetime.utcnow() - state_data["created_at"] > timedelta(minutes=10):
            return _error_redirect("state_expired")
        user_id = state_data["user_id"]

    # --- Exchange authorization code for tokens ---
    token_body = {
        "grant_type": "authorization_code",
        "client_id": settings.MERCADOPAGO_CLIENT_ID,
        "client_secret": settings.MERCADOPAGO_CLIENT_SECRET,
        "code": code,
        "redirect_uri": settings.MERCADOPAGO_REDIRECT_URI,
    }
    logger.info(f"[MercadoPago/OAuth] Token exchange → POST {MERCADOPAGO_TOKEN_URL}")
    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                MERCADOPAGO_TOKEN_URL,
                json=token_body,
                timeout=30.0,
            )
            logger.info(
                f"[MercadoPago/OAuth] Token exchange ← status={token_response.status_code} | "
                f"body={token_response.text[:500]}"
            )
            if token_response.status_code != 200:
                try:
                    error_data = token_response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_exchange_failed"))
                except Exception:
                    error_msg = f"token_exchange_failed_{token_response.status_code}"
                logger.error(f"[MercadoPago/OAuth] Error: {error_msg}")
                return _error_redirect(error_msg)
            tokens = token_response.json()
    except Exception as e:
        logger.error(f"[MercadoPago/OAuth] Token exchange exception: {e}", exc_info=True)
        return _error_redirect("network_error")

    # --- Optionally get account info for credential nickname ---
    account_label = None
    try:
        async with httpx.AsyncClient() as client:
            account_response = await client.get(
                "https://api.mercadopago.com/users/me",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
                timeout=10.0,
            )
            if account_response.status_code == 200:
                account_data = account_response.json()
                account_label = (
                    account_data.get("nickname")
                    or account_data.get("email")
                    or account_data.get("first_name")
                )
    except Exception as e:
        logger.warning(f"[MercadoPago/OAuth] Account info exception: {e}")

    # --- Store tokens as credential ---
    token_data = {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": (datetime.utcnow() + timedelta(seconds=tokens.get("expires_in", 21600))).isoformat(),
        "scope": tokens.get("scope", ""),
        "user_id": tokens.get("user_id"),
    }
    encrypted_token = encryption_service.encrypt(json.dumps(token_data))

    existing = db.query(APICredential).filter(
        APICredential.user_id == user_id,
        APICredential.provider == "mercadopago",
    ).first()

    if existing:
        existing.encrypted_token = encrypted_token
        existing.is_active = True
        existing.nickname = account_label or existing.nickname
    else:
        user = db.query(User).filter(User.id == user_id).first()
        workspace = user.get_primary_workspace() if user else None
        credential = APICredential(
            user_id=user_id,
            workspace_id=workspace.id if workspace else None,
            provider="mercadopago",
            nickname=account_label or "Mercado Pago",
            encrypted_token=encrypted_token,
            is_active=True,
        )
        db.add(credential)

    # --- ConnectToken flow: close the WhatsApp loop ---
    if is_connect_token_flow:
        connect_token.used = True
        connect_token.used_at = datetime.utcnow()

        contact = db.query(Contact).filter(
            Contact.user_id == user_id,
            Contact.channel_type == "whatsapp",
        ).first()
        if contact:
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(db)
            onboarding.mark_onboarding_complete(contact, "mercadopago")

        db.commit()

        from app.services.analytics import get_analytics
        get_analytics().track(
            "integration_connected",
            user_id=str(user_id),
            properties={"provider": "mercadopago"},
        )

        from app.api.v1.endpoints.connect import _send_first_win_whatsapp
        background_tasks.add_task(
            _send_first_win_whatsapp,
            user_id=user_id,
            provider="mercadopago",
            validation_label=account_label or "Mercado Pago",
        )

        logger.info(
            f"[OAuth/ConnectToken] mercadopago connected for user {user_id}, "
            f"token={token_id}, account={account_label}"
        )
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_success=true")

    # --- Authenticated app flow ---
    db.commit()

    from app.services.analytics import get_analytics
    get_analytics().track(
        "integration_connected",
        user_id=str(user_id),
        properties={"provider": "mercadopago"},
    )

    logger.info(f"[OAuth/App] mercadopago connected for user {user_id}, account={account_label}")
    return RedirectResponse(url=f"{frontend_url}/chat?oauth_success=mercadopago")


@router.post("/mercadopago/refresh")
async def mercadopago_refresh_token(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Refresh MercadoPago OAuth token using the stored refresh_token."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "mercadopago",
        APICredential.is_active == True,
    ).first()

    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MercadoPago credential not found",
        )

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token data")

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No refresh token available. Please re-authorize.",
        )

    logger.info(f"[MercadoPago/Refresh] Token refresh → POST {MERCADOPAGO_TOKEN_URL} | user={current_user.id}")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                MERCADOPAGO_TOKEN_URL,
                json={
                    "grant_type": "refresh_token",
                    "client_id": settings.MERCADOPAGO_CLIENT_ID,
                    "client_secret": settings.MERCADOPAGO_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                },
                timeout=30.0,
            )
            logger.info(
                f"[MercadoPago/Refresh] Token refresh ← status={response.status_code} | "
                f"body={response.text[:300]}"
            )
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_refresh_failed"))
                except Exception:
                    error_msg = f"token_refresh_failed_{response.status_code}"
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error_msg,
                )
            new_tokens = response.json()
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error communicating with MercadoPago: {str(e)}",
        )

    token_data["access_token"] = new_tokens["access_token"]
    token_data["expires_at"] = (
        datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 21600))
    ).isoformat()
    if new_tokens.get("refresh_token"):
        token_data["refresh_token"] = new_tokens["refresh_token"]

    credential.encrypted_token = encryption_service.encrypt(json.dumps(token_data))
    db.commit()

    return {
        "success": True,
        "message": "Token refreshed successfully",
        "expires_at": token_data["expires_at"],
    }


@router.get("/mercadopago/status")
async def mercadopago_oauth_status(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Check MercadoPago OAuth connection status."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "mercadopago",
    ).first()

    if not credential:
        return {"connected": False, "provider": "mercadopago"}

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
        expires_at = datetime.fromisoformat(token_data.get("expires_at", "2000-01-01"))
        is_expired = datetime.utcnow() > expires_at
        has_refresh = bool(token_data.get("refresh_token"))
    except Exception:
        is_expired = True
        has_refresh = False

    return {
        "connected": credential.is_active,
        "provider": "mercadopago",
        "nickname": credential.nickname,
        "is_expired": is_expired,
        "can_refresh": has_refresh,
        "created_at": credential.created_at.isoformat() if credential.created_at else None,
    }


# ---------------------------------------------------------------------------
# Conta Azul OAuth
# ---------------------------------------------------------------------------

CONTAAZUL_TOKEN_URL = "https://auth.contaazul.com/oauth2/token"


@router.get("/contaazul/callback")
async def contaazul_callback(
    background_tasks: BackgroundTasks,
    code: str = Query(...),
    state: str = Query(...),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Handle Conta Azul OAuth callback.

    Supports two flows detected by the state prefix:
    - 'ct_{token_id}': ConnectToken flow (WhatsApp link, unauthenticated)
    - anything else:   Authenticated app flow (IntegrationModal with JWT)
    """
    frontend_url = settings.ALLOWED_ORIGINS.split(",")[0]
    is_connect_token_flow = state.startswith("ct_")

    def _error_redirect(msg: str) -> RedirectResponse:
        if is_connect_token_flow:
            token_id = state[3:]
            return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_error={msg}")
        return RedirectResponse(url=f"{frontend_url}/chat?oauth_error={msg}")

    if error:
        return _error_redirect(error)

    # --- Resolve user_id from state ---
    if is_connect_token_flow:
        token_id = state[3:]
        connect_token = db.query(ConnectToken).filter(ConnectToken.id == token_id).first()
        if not connect_token:
            return _error_redirect("invalid_token")
        if connect_token.used:
            return _error_redirect("token_already_used")
        if connect_token.is_expired:
            return _error_redirect("token_expired")
        user_id = connect_token.user_id
    else:
        if state not in oauth_states:
            return _error_redirect("invalid_state")
        state_data = oauth_states.pop(state)
        if datetime.utcnow() - state_data["created_at"] > timedelta(minutes=10):
            return _error_redirect("state_expired")
        user_id = state_data["user_id"]

    # --- Exchange authorization code for tokens ---
    # Conta Azul uses Basic auth (base64 of client_id:client_secret)
    import base64
    basic_creds = base64.b64encode(
        f"{settings.CONTAAZUL_CLIENT_ID}:{settings.CONTAAZUL_CLIENT_SECRET}".encode()
    ).decode()

    logger.info(f"[ContaAzul/OAuth] Token exchange → POST {CONTAAZUL_TOKEN_URL}")
    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                CONTAAZUL_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.CONTAAZUL_REDIRECT_URI,
                    "client_id": settings.CONTAAZUL_CLIENT_ID,
                    "client_secret": settings.CONTAAZUL_CLIENT_SECRET,
                },
                headers={
                    "Authorization": f"Basic {basic_creds}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=30.0,
            )
            logger.info(
                f"[ContaAzul/OAuth] Token exchange ← status={token_response.status_code} | "
                f"body={token_response.text[:500]}"
            )
            if token_response.status_code != 200:
                try:
                    error_data = token_response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_exchange_failed"))
                except Exception:
                    error_msg = f"token_exchange_failed_{token_response.status_code}"
                logger.error(f"[ContaAzul/OAuth] Error: {error_msg}")
                return _error_redirect(error_msg)
            tokens = token_response.json()
    except Exception as e:
        logger.error(f"[ContaAzul/OAuth] Token exchange exception: {e}", exc_info=True)
        return _error_redirect("network_error")

    # --- Store tokens as credential ---
    # Log full token response keys for debugging (Cognito may use non-standard fields)
    logger.info(
        f"[ContaAzul/OAuth] Token response keys: {list(tokens.keys())} | "
        f"has access_token: {'access_token' in tokens} | "
        f"has refresh_token: {'refresh_token' in tokens} | "
        f"has id_token: {'id_token' in tokens} | "
        f"expires_in: {tokens.get('expires_in', 'NOT_SET')}"
    )
    token_data = {
        "access_token": tokens.get("access_token") or tokens.get("id_token", ""),
        "refresh_token": tokens.get("refresh_token"),
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": (datetime.utcnow() + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat(),
        "scope": tokens.get("scope", ""),
    }
    encrypted_token = encryption_service.encrypt(json.dumps(token_data))

    existing = db.query(APICredential).filter(
        APICredential.user_id == user_id,
        APICredential.provider == "contaazul",
    ).first()

    if existing:
        existing.encrypted_token = encrypted_token
        existing.is_active = True
    else:
        user = db.query(User).filter(User.id == user_id).first()
        workspace = user.get_primary_workspace() if user else None
        credential = APICredential(
            user_id=user_id,
            workspace_id=workspace.id if workspace else None,
            provider="contaazul",
            nickname="Conta Azul",
            encrypted_token=encrypted_token,
            is_active=True,
        )
        db.add(credential)

    # --- ConnectToken flow: close the WhatsApp loop ---
    if is_connect_token_flow:
        connect_token.used = True
        connect_token.used_at = datetime.utcnow()

        contact = db.query(Contact).filter(
            Contact.user_id == user_id,
            Contact.channel_type == "whatsapp",
        ).first()
        if contact:
            from app.channels.onboarding_service import OnboardingService
            onboarding = OnboardingService(db)
            onboarding.mark_onboarding_complete(contact, "contaazul")

        db.commit()

        from app.services.analytics import get_analytics
        get_analytics().track(
            "integration_connected",
            user_id=str(user_id),
            properties={"provider": "contaazul"},
        )

        from app.api.v1.endpoints.connect import _send_first_win_whatsapp
        background_tasks.add_task(
            _send_first_win_whatsapp,
            user_id=user_id,
            provider="contaazul",
            validation_label="Conta Azul",
        )

        logger.info(
            f"[OAuth/ConnectToken] contaazul connected for user {user_id}, token={token_id}"
        )
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/connect/{token_id}?oauth_success=true")

    # --- Authenticated app flow ---
    db.commit()

    from app.services.analytics import get_analytics
    get_analytics().track(
        "integration_connected",
        user_id=str(user_id),
        properties={"provider": "contaazul"},
    )

    logger.info(f"[OAuth/App] contaazul connected for user {user_id}")
    return RedirectResponse(url=f"{frontend_url}/chat?oauth_success=contaazul")


@router.post("/contaazul/refresh")
async def contaazul_refresh_token(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Refresh Conta Azul OAuth token using the stored refresh_token."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "contaazul",
        APICredential.is_active == True,
    ).first()

    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta Azul credential not found",
        )

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token data")

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No refresh token available. Please re-authorize.",
        )

    import base64
    basic_creds = base64.b64encode(
        f"{settings.CONTAAZUL_CLIENT_ID}:{settings.CONTAAZUL_CLIENT_SECRET}".encode()
    ).decode()

    logger.info(f"[ContaAzul/Refresh] Token refresh → POST {CONTAAZUL_TOKEN_URL} | user={current_user.id}")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                CONTAAZUL_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                headers={
                    "Authorization": f"Basic {basic_creds}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=30.0,
            )
            logger.info(
                f"[ContaAzul/Refresh] Token refresh ← status={response.status_code} | "
                f"body={response.text[:300]}"
            )
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get("error_description", error_data.get("error", "token_refresh_failed"))
                except Exception:
                    error_msg = f"token_refresh_failed_{response.status_code}"
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error_msg,
                )
            new_tokens = response.json()
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error communicating with Conta Azul: {str(e)}",
        )

    token_data["access_token"] = new_tokens["access_token"]
    token_data["expires_at"] = (
        datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))
    ).isoformat()
    if new_tokens.get("refresh_token"):
        token_data["refresh_token"] = new_tokens["refresh_token"]

    credential.encrypted_token = encryption_service.encrypt(json.dumps(token_data))
    db.commit()

    return {
        "success": True,
        "message": "Token refreshed successfully",
        "expires_at": token_data["expires_at"],
    }


@router.get("/contaazul/status")
async def contaazul_oauth_status(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Check Conta Azul OAuth connection status."""
    credential = db.query(APICredential).filter(
        APICredential.user_id == current_user.id,
        APICredential.provider == "contaazul",
    ).first()

    if not credential:
        return {"connected": False, "provider": "contaazul"}

    try:
        token_json = encryption_service.decrypt(credential.encrypted_token)
        token_data = json.loads(token_json)
        expires_at = datetime.fromisoformat(token_data.get("expires_at", "2000-01-01"))
        is_expired = datetime.utcnow() > expires_at
        has_refresh = bool(token_data.get("refresh_token"))
    except Exception:
        is_expired = True
        has_refresh = False

    return {
        "connected": credential.is_active,
        "provider": "contaazul",
        "nickname": credential.nickname,
        "is_expired": is_expired,
        "can_refresh": has_refresh,
        "created_at": credential.created_at.isoformat() if credential.created_at else None,
    }


# TODO: Implementar /slack/authorize e /slack/callback seguindo o padrão do Google
