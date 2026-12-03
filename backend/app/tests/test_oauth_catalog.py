"""
Testes: auth_type no ConnectTokenInfo, endpoint oauth-url, bloqueio submit OAuth, catalog.

Verifica:
- auth_type propagado do registry para ConnectTokenInfo
- GET /connect/{token_id}/oauth-url: state contém ct_{token_id}, rejeita api_key, expirado, usado
- POST /connect/{token_id}/submit bloqueado para providers OAuth
- GET /integrations/catalog: campos, auth_type, providers ocultos excluídos
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch

from app.models.connect_token import ConnectToken


# ─── auth_type no ConnectTokenInfo ───────────────────────────────────────────

class TestAuthTypeInRegistry:
    """auth_type declarado corretamente nos agentes."""

    def test_asaas_is_api_key(self):
        """asaas.auth_type == 'api_key'."""
        from app.agents.registry import get_agent_registry
        agent = get_agent_registry().get_agent("asaas")
        assert agent is not None
        assert agent.auth_type == "api_key"

    def test_google_calendar_is_oauth(self):
        """google_calendar.auth_type == 'oauth'."""
        from app.agents.registry import get_agent_registry
        agent = get_agent_registry().get_agent("google_calendar")
        assert agent is not None
        assert agent.auth_type == "oauth"

    def test_connect_token_info_lookup_api_key(self, db, create_user):
        """ConnectTokenInfo lê auth_type do registry para provider api_key."""
        from app.agents.registry import get_agent_registry

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        db.add(token)
        db.flush()

        agent = get_agent_registry().get_agent(token.provider)
        auth_type = agent.auth_type if agent else "api_key"
        assert auth_type == "api_key"

    def test_connect_token_info_lookup_oauth(self, db, create_user):
        """ConnectTokenInfo lê auth_type do registry para provider oauth."""
        from app.agents.registry import get_agent_registry

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        db.add(token)
        db.flush()

        agent = get_agent_registry().get_agent(token.provider)
        auth_type = agent.auth_type if agent else "api_key"
        assert auth_type == "oauth"

    def test_pagseguro_auth_type_oauth_when_client_id_set(self, monkeypatch):
        """pagseguro.auth_type == 'oauth' quando PAGSEGURO_CLIENT_ID configurado."""
        from app.core.config import settings
        from app.agents.registry import get_agent_registry

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "stackpilot")
        agent = get_agent_registry().get_agent("pagseguro")
        assert agent is not None
        assert agent.auth_type == "oauth"

    def test_pagseguro_auth_type_api_key_when_no_client_id(self, monkeypatch):
        """pagseguro.auth_type == 'api_key' quando PAGSEGURO_CLIENT_ID vazio."""
        from app.core.config import settings
        from app.agents.registry import get_agent_registry

        monkeypatch.setattr(settings, "PAGSEGURO_CLIENT_ID", "")
        agent = get_agent_registry().get_agent("pagseguro")
        assert agent is not None
        assert agent.auth_type == "api_key"


# ─── Endpoint oauth-url ───────────────────────────────────────────────────────

class TestOAuthUrlEndpoint:
    """GET /connect/{token_id}/oauth-url."""

    @pytest.mark.asyncio
    async def test_rejects_api_key_provider(self, db, create_user):
        """Provider api_key → 400."""
        from fastapi import HTTPException
        from app.api.v1.endpoints.connect import get_oauth_url

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        db.add(token)
        db.flush()

        with pytest.raises(HTTPException) as exc_info:
            await get_oauth_url(token_id=token.id, db=db)

        assert exc_info.value.status_code == 400
        assert "OAuth" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_rejects_used_token(self, db, create_user):
        """Token já usado → 410."""
        from fastapi import HTTPException
        from app.api.v1.endpoints.connect import get_oauth_url

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        token.used = True
        db.add(token)
        db.flush()

        with pytest.raises(HTTPException) as exc_info:
            await get_oauth_url(token_id=token.id, db=db)

        assert exc_info.value.status_code == 410

    @pytest.mark.asyncio
    async def test_rejects_expired_token(self, db, create_user):
        """Token expirado → 410."""
        from fastapi import HTTPException
        from app.api.v1.endpoints.connect import get_oauth_url

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        token.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.add(token)
        db.flush()

        with pytest.raises(HTTPException) as exc_info:
            await get_oauth_url(token_id=token.id, db=db)

        assert exc_info.value.status_code == 410

    @pytest.mark.asyncio
    async def test_token_not_found_raises_404(self, db):
        """Token inexistente → 404."""
        from fastapi import HTTPException
        from app.api.v1.endpoints.connect import get_oauth_url

        with pytest.raises(HTTPException) as exc_info:
            await get_oauth_url(token_id="00000000-0000-0000-0000-000000000000", db=db)

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_no_google_client_id_raises_501(self, db, create_user):
        """Sem GOOGLE_CLIENT_ID configurado → 501."""
        from fastapi import HTTPException
        from app.api.v1.endpoints.connect import get_oauth_url

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        db.add(token)
        db.flush()

        with patch("app.api.v1.endpoints.connect.settings") as mock_settings:
            mock_settings.GOOGLE_CLIENT_ID = ""

            with pytest.raises(HTTPException) as exc_info:
                await get_oauth_url(token_id=token.id, db=db)

        assert exc_info.value.status_code == 501

    @pytest.mark.asyncio
    async def test_oauth_url_state_contains_ct_prefix(self, db, create_user):
        """authorization_url contém state=ct_{token_id}."""
        from app.api.v1.endpoints.connect import get_oauth_url

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        db.add(token)
        db.flush()

        with patch("app.api.v1.endpoints.connect.settings") as mock_settings:
            mock_settings.GOOGLE_CLIENT_ID = "test-client-id"
            mock_settings.GOOGLE_REDIRECT_URI = "http://localhost:8000/api/v1/oauth/google/callback"

            result = await get_oauth_url(token_id=token.id, db=db)

        assert f"ct_{token.id}" in result.authorization_url
        assert "accounts.google.com" in result.authorization_url
        assert "access_type=offline" in result.authorization_url


# ─── Submit bloqueado para OAuth ─────────────────────────────────────────────

class TestSubmitBlockedForOAuth:
    """POST /connect/{token_id}/submit bloqueado para providers OAuth."""

    @pytest.mark.asyncio
    async def test_submit_blocked_for_google_calendar(self, db, create_user):
        """Submissão de API key para google_calendar → 400."""
        from fastapi import HTTPException, BackgroundTasks
        from app.api.v1.endpoints.connect import submit_api_key, SubmitKeyRequest

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="google_calendar")
        db.add(token)
        db.flush()

        with pytest.raises(HTTPException) as exc_info:
            await submit_api_key(
                token_id=token.id,
                request=SubmitKeyRequest(api_key="fake-key-longer-than-10-chars"),
                background_tasks=BackgroundTasks(),
                db=db,
            )

        assert exc_info.value.status_code == 400
        assert "OAuth" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_submit_allowed_for_api_key_provider(self, db, create_user):
        """Provider api_key não é bloqueado (passa para validação normal)."""
        from fastapi import HTTPException, BackgroundTasks
        from app.api.v1.endpoints.connect import submit_api_key, SubmitKeyRequest
        from unittest.mock import AsyncMock

        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        db.add(token)
        db.flush()

        # Mockar validação para não chamar API real
        with patch(
            "app.api.v1.endpoints.connect._validate_api_key",
            new=AsyncMock(return_value={"valid": False, "error": "key inválida"}),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await submit_api_key(
                    token_id=token.id,
                    request=SubmitKeyRequest(api_key="fake-key-longer-than-10"),
                    background_tasks=BackgroundTasks(),
                    db=db,
                )

        # Deve falhar na validação da key (400), não no bloqueio OAuth
        assert exc_info.value.status_code == 400
        assert "OAuth" not in exc_info.value.detail


# ─── Catalog endpoint ─────────────────────────────────────────────────────────

class TestIntegrationCatalog:
    """GET /integrations/catalog."""

    @pytest.mark.asyncio
    async def test_catalog_returns_list(self):
        """Catalog retorna lista não vazia."""
        from app.api.v1.endpoints.integrations import get_integration_catalog

        result = await get_integration_catalog()
        assert isinstance(result, list)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_google_calendar_auth_type_is_oauth(self):
        """google_calendar no catalog com auth_type='oauth'."""
        from app.api.v1.endpoints.integrations import get_integration_catalog

        result = await get_integration_catalog()
        google = next((p for p in result if p.id == "google_calendar"), None)

        assert google is not None, "google_calendar não encontrado no catalog"
        assert google.auth_type == "oauth"

    @pytest.mark.asyncio
    async def test_asaas_auth_type_is_api_key(self):
        """asaas no catalog com auth_type='api_key'."""
        from app.api.v1.endpoints.integrations import get_integration_catalog

        result = await get_integration_catalog()
        asaas = next((p for p in result if p.id == "asaas"), None)

        assert asaas is not None, "asaas não encontrado no catalog"
        assert asaas.auth_type == "api_key"

    @pytest.mark.asyncio
    async def test_all_items_have_required_fields(self):
        """Todos os items têm id, display_name e auth_type válidos."""
        from app.api.v1.endpoints.integrations import get_integration_catalog

        result = await get_integration_catalog()
        for item in result:
            assert item.id, f"item sem id: {item}"
            assert item.display_name, f"item sem display_name: {item.id}"
            assert item.auth_type in ("api_key", "oauth"), (
                f"auth_type inválido em {item.id}: {item.auth_type}"
            )

    @pytest.mark.asyncio
    async def test_hidden_providers_excluded(self):
        """Providers ocultos (ex: asaas_sandbox) não aparecem no catalog."""
        from app.api.v1.endpoints.integrations import get_integration_catalog
        from app.channels.integration_flow_service import _HIDDEN_PROVIDERS

        result = await get_integration_catalog()
        catalog_ids = {p.id for p in result}

        for hidden in _HIDDEN_PROVIDERS:
            assert hidden not in catalog_ids, (
                f"Provider oculto '{hidden}' encontrado no catalog"
            )

    @pytest.mark.asyncio
    async def test_catalog_includes_category_and_instructions(self):
        """Todos os items têm category e instructions preenchidos."""
        from app.api.v1.endpoints.integrations import get_integration_catalog

        result = await get_integration_catalog()
        for item in result:
            assert item.category, f"category vazia em {item.id}"
            assert item.instructions, f"instructions vazia em {item.id}"
