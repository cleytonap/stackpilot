"""
Testes do fluxo PagBank/PagSeguro OAuth.

Verifica:
- Alias 'pagbank' / 'pag bank' resolvem para 'pagseguro'
- auth_type dinâmico baseado em PAGSEGURO_CLIENT_ID
- get_setup_message: OAuth vs token dependendo do auth_type
- GET /connect/{token_id}/oauth-url para pagseguro (URL, sandbox, state)
- Callback pagseguro: troca de código, salva credencial, marca token como usado
- _validate_api_key: validação de token no modo API key
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock

from app.models.connect_token import ConnectToken


# ─── Alias 'pagbank' ─────────────────────────────────────────────────────────

class TestPagBankAlias:
    """'pagbank' e 'pag bank' resolvem para o provider 'pagseguro'."""

    def test_provider_aliases_include_pagbank(self):
        """PROVIDER_ALIASES contém 'pagbank' → 'pagseguro'."""
        from app.channels.integration_flow_service import PROVIDER_ALIASES

        assert PROVIDER_ALIASES.get("pagbank") == "pagseguro"
        assert PROVIDER_ALIASES.get("pag bank") == "pagseguro"

    def test_resolve_provider_pagbank_lowercase(self):
        """resolve_provider('pagbank') retorna 'pagseguro'."""
        from app.channels.integration_flow_service import resolve_provider

        assert resolve_provider("pagbank") == "pagseguro"

    def test_resolve_provider_pagbank_mixed_case(self):
        """resolve_provider ignora case: 'PagBank' → 'pagseguro'."""
        from app.channels.integration_flow_service import resolve_provider

        assert resolve_provider("PagBank") == "pagseguro"
        assert resolve_provider("PAG BANK") == "pagseguro"

    def test_pagseguro_alias_still_works(self):
        """Alias original 'pagseguro' continua funcionando."""
        from app.channels.integration_flow_service import resolve_provider

        assert resolve_provider("pagseguro") == "pagseguro"
        assert resolve_provider("PagSeguro") == "pagseguro"


# ─── auth_type dinâmico ──────────────────────────────────────────────────────

class TestPagSeguroAuthType:
    """auth_type retorna 'oauth' ou 'api_key' baseado em PAGSEGURO_CLIENT_ID."""

    def test_auth_type_oauth_when_client_id_set(self, monkeypatch):
        """auth_type == 'oauth' quando PAGSEGURO_CLIENT_ID está preenchido."""
        from app.core.config import settings
        from app.agents.pagseguro import PagSeguroAgent

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        agent = PagSeguroAgent()
        assert agent.auth_type == "oauth"

    def test_auth_type_api_key_when_no_client_id(self, monkeypatch):
        """auth_type == 'api_key' quando PAGSEGURO_CLIENT_ID está vazio."""
        from app.core.config import settings
        from app.agents.pagseguro import PagSeguroAgent

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "")
        agent = PagSeguroAgent()
        assert agent.auth_type == "api_key"

    def test_auth_type_in_registry_reflects_env(self, monkeypatch):
        """Registry retorna auth_type correto para pagseguro."""
        from app.core.config import settings
        from app.agents.registry import get_agent_registry

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        agent = get_agent_registry().get_agent("pagseguro")
        assert agent is not None
        assert agent.auth_type == "oauth"


# ─── get_setup_message ───────────────────────────────────────────────────────

class TestPagSeguroSetupMessage:
    """get_setup_message varia conforme auth_type."""

    def test_oauth_mode_mentions_authorize_not_token(self, monkeypatch):
        """Modo OAuth: mensagem pede autorização, não token."""
        from app.core.config import settings
        from app.agents.pagseguro import PagSeguroAgent

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        agent = PagSeguroAgent()
        link = "https://stackpilot-ai.com/connect/test-uuid"

        msg = agent.get_setup_message(link)

        assert link in msg
        assert "PagBank" in msg
        assert "autorize" in msg.lower() or "autorizar" in msg.lower()
        # Não deve dar instruções de token manual
        assert "Minha Conta" not in msg
        assert "pagseguro.uol.com.br" not in msg

    def test_api_key_mode_gives_token_instructions(self, monkeypatch):
        """Modo token: mensagem explica como obter token."""
        from app.core.config import settings
        from app.agents.pagseguro import PagSeguroAgent

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "")
        agent = PagSeguroAgent()
        link = "https://stackpilot-ai.com/connect/test-uuid"

        msg = agent.get_setup_message(link)

        assert link in msg
        assert "Token" in msg or "token" in msg
        assert "pagseguro.uol.com.br" in msg


# ─── Endpoint GET oauth-url para pagseguro ───────────────────────────────────

class TestPagSeguroOAuthUrl:
    """GET /connect/{token_id}/oauth-url para provider pagseguro."""

    @pytest.mark.asyncio
    async def test_oauth_url_contains_ct_state_prefix(self, db, create_user, monkeypatch):
        """authorization_url contém state=ct_{token_id}."""
        from app.core.config import settings
        from app.api.v1.endpoints.connect import get_oauth_url

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "secret123")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", False)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        result = await get_oauth_url(token_id=token.id, db=db)

        assert f"ct_{token.id}" in result.authorization_url
        assert "pagbank.com.br" in result.authorization_url

    @pytest.mark.asyncio
    async def test_oauth_url_sandbox_uses_sandbox_url(self, db, create_user, monkeypatch):
        """Modo sandbox (DEBUG=True): URL aponta para connect.sandbox.pagbank.com.br."""
        from app.core.config import settings
        from app.api.v1.endpoints.connect import get_oauth_url

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "secret")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", True)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        result = await get_oauth_url(token_id=token.id, db=db)

        assert "sandbox" in result.authorization_url

    @pytest.mark.asyncio
    async def test_oauth_url_production_no_sandbox(self, db, create_user, monkeypatch):
        """Modo produção (DEBUG=False): URL NÃO aponta para sandbox."""
        from app.core.config import settings
        from app.api.v1.endpoints.connect import get_oauth_url

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "secret")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", False)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        result = await get_oauth_url(token_id=token.id, db=db)

        assert "sandbox" not in result.authorization_url

    @pytest.mark.asyncio
    async def test_oauth_url_no_client_id_blocked(self, db, create_user, monkeypatch):
        """Sem PAGSEGURO_CLIENT_ID: auth_type == 'api_key' → 400."""
        from fastapi import HTTPException
        from app.core.config import settings
        from app.api.v1.endpoints.connect import get_oauth_url

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "")

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        with pytest.raises(HTTPException) as exc_info:
            await get_oauth_url(token_id=token.id, db=db)

        # auth_type == 'api_key' quando PAGSEGURO_CLIENT_ID vazio → 400
        assert exc_info.value.status_code == 400
        assert "OAuth" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_oauth_url_includes_payment_scopes(self, db, create_user, monkeypatch):
        """authorization_url inclui escopos de payments."""
        from app.core.config import settings
        from app.api.v1.endpoints.connect import get_oauth_url

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "secret")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", False)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        result = await get_oauth_url(token_id=token.id, db=db)

        assert "payments" in result.authorization_url


# ─── Callback pagseguro ───────────────────────────────────────────────────────

class TestPagSeguroCallback:
    """GET /api/v1/oauth/pagseguro/callback."""

    @pytest.mark.asyncio
    async def test_error_param_redirects_to_connect_page(self, db, create_user, monkeypatch):
        """Parâmetro error= redireciona para /connect/{token_id}?oauth_error=..."""
        from fastapi import BackgroundTasks
        from app.core.config import settings
        from app.api.v1.endpoints.oauth import pagseguro_callback

        monkeypatch.setattr(settings, "FRONTEND_URL", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://stackpilot-ai.com")

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        result = await pagseguro_callback(
            background_tasks=BackgroundTasks(),
            code="ignored",
            state=f"ct_{token.id}",
            error="access_denied",
            db=db,
        )

        assert result.status_code == 307
        location = result.headers["location"]
        assert "oauth_error=access_denied" in location
        assert token.id in location

    @pytest.mark.asyncio
    async def test_invalid_token_redirects_with_error(self, db, monkeypatch):
        """Token inexistente → redireciona com invalid_token."""
        from fastapi import BackgroundTasks
        from app.core.config import settings
        from app.api.v1.endpoints.oauth import pagseguro_callback

        monkeypatch.setattr(settings, "FRONTEND_URL", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://stackpilot-ai.com")

        fake_id = "00000000-0000-0000-0000-000000000000"
        result = await pagseguro_callback(
            background_tasks=BackgroundTasks(),
            code="some_code",
            state=f"ct_{fake_id}",
            error=None,
            db=db,
        )

        assert result.status_code == 307
        assert "invalid_token" in result.headers["location"]

    @pytest.mark.asyncio
    async def test_used_token_redirects_with_error(self, db, create_user, monkeypatch):
        """Token já usado → redireciona com token_already_used."""
        from fastapi import BackgroundTasks
        from app.core.config import settings
        from app.api.v1.endpoints.oauth import pagseguro_callback

        monkeypatch.setattr(settings, "FRONTEND_URL", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://stackpilot-ai.com")

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        token.used = True
        db.add(token)
        db.flush()

        result = await pagseguro_callback(
            background_tasks=BackgroundTasks(),
            code="code",
            state=f"ct_{token.id}",
            error=None,
            db=db,
        )

        assert result.status_code == 307
        assert "token_already_used" in result.headers["location"]

    @pytest.mark.asyncio
    async def test_successful_callback_saves_credential(self, db, create_user, monkeypatch):
        """Callback bem-sucedido salva APICredential e marca token como usado."""
        from fastapi import BackgroundTasks
        from app.core.config import settings
        from app.models.api_credential import APICredential
        from app.api.v1.endpoints.oauth import pagseguro_callback

        monkeypatch.setattr(settings, "FRONTEND_URL", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "secret")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", False)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        mock_token_resp = MagicMock()
        mock_token_resp.status_code = 200
        mock_token_resp.json.return_value = {
            "access_token": "access_abc",
            "refresh_token": "refresh_xyz",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": "payments.read payments.create",
        }
        mock_token_resp.text = '{"access_token":"access_abc"}'

        mock_account_resp = MagicMock()
        mock_account_resp.status_code = 200
        mock_account_resp.json.return_value = {"name": "Empresa Teste"}
        mock_account_resp.text = '{"name":"Empresa Teste"}'

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_token_resp
        mock_client.get.return_value = mock_account_resp

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await pagseguro_callback(
                background_tasks=BackgroundTasks(),
                code="auth_code_123",
                state=f"ct_{token.id}",
                error=None,
                db=db,
            )

        credential = db.query(APICredential).filter(
            APICredential.user_id == user.id,
            APICredential.provider == "pagseguro",
        ).first()

        assert credential is not None
        assert credential.is_active is True
        assert token.used is True
        assert result.status_code == 307
        assert "oauth_success=true" in result.headers["location"]

    @pytest.mark.asyncio
    async def test_token_exchange_failure_redirects_with_error(self, db, create_user, monkeypatch):
        """Falha no token exchange redireciona com mensagem de erro do provider."""
        from fastapi import BackgroundTasks
        from app.core.config import settings
        from app.api.v1.endpoints.oauth import pagseguro_callback

        monkeypatch.setattr(settings, "FRONTEND_URL", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://stackpilot-ai.com")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_SECRET", "bad_secret")
        monkeypatch.setattr(settings, "PAGSEGURO_REDIRECT_URI", "https://api.test.com/callback")
        monkeypatch.setattr(settings, "DEBUG", False)

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="pagseguro")
        db.add(token)
        db.flush()

        mock_token_resp = MagicMock()
        mock_token_resp.status_code = 401
        mock_token_resp.json.return_value = {"error": "invalid_client", "error_description": "Credenciais inválidas"}
        mock_token_resp.text = '{"error":"invalid_client"}'

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_token_resp

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await pagseguro_callback(
                background_tasks=BackgroundTasks(),
                code="bad_code",
                state=f"ct_{token.id}",
                error=None,
                db=db,
            )

        assert result.status_code == 307
        location = result.headers["location"]
        assert "oauth_error=" in location
        assert token.id in location


# ─── _validate_api_key para pagseguro ────────────────────────────────────────

class TestValidatePagSeguroApiKey:
    """_validate_api_key para provider pagseguro (modo token/API key)."""

    @pytest.mark.asyncio
    async def test_valid_token_returns_true(self):
        """Token válido (HTTP 200) retorna valid=True."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 200

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("pagseguro", "A1B2C3D4E5F6G7H8valid")

        assert result["valid"] is True
        label = result.get("label", "")
        assert "PagBank" in label or "PagSeguro" in label

    @pytest.mark.asyncio
    async def test_invalid_token_returns_false(self):
        """Token inválido (HTTP 401) retorna valid=False com mensagem de erro."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 401

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("pagseguro", "invalid_token_abc123")

        assert result["valid"] is False
        assert "inválido" in result["error"].lower() or "erro" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_no_content_204_returns_valid(self):
        """HTTP 204 também é considerado válido."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 204

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("pagseguro", "valid_token_xyz789012")

        assert result["valid"] is True
