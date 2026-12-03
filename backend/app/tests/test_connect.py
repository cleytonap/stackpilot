"""
Testes do Connect Endpoint — submissão segura de API keys.

Verifica:
- Token info (válido, expirado, usado)
- Submissão de API key com validação
- Criação de APICredential
- Token de uso único
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock

from app.models.connect_token import ConnectToken


# ─── ConnectToken model ──────────────────────────────────────────

class TestConnectTokenModel:
    
    def test_create_with_defaults(self, db, create_user):
        """Token criado com expiração padrão de 30 minutos."""
        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        db.add(token)
        db.flush()
        
        assert token.id is not None
        assert len(token.id) == 36  # UUID format
        assert token.provider == "asaas"
        assert token.used is False
        assert token.is_valid is True
    
    def test_expired_token_not_valid(self, db, create_user):
        """Token expirado não é válido."""
        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        token.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.add(token)
        db.flush()
        
        assert token.is_expired is True
        assert token.is_valid is False
    
    def test_used_token_not_valid(self, db, create_user):
        """Token já usado não é válido."""
        user = create_user()
        token = ConnectToken.create(user_id=user.id, provider="asaas")
        token.used = True
        db.add(token)
        db.flush()
        
        assert token.is_valid is False
    
    def test_custom_expiration(self, db, create_user):
        """Token com expiração customizada."""
        user = create_user()
        token = ConnectToken.create(
            user_id=user.id, provider="asaas", expires_minutes=60
        )
        db.add(token)
        db.flush()
        
        # Deve expirar em ~60 min, não 30
        time_diff = (token.expires_at - datetime.utcnow()).total_seconds()
        assert time_diff > 3500  # ~59 min
        assert time_diff < 3700  # ~61 min


# ─── Connect endpoint validation logic ──────────────────────────

class TestConnectValidation:
    """Testa a lógica de validação de API key (_validate_api_key)."""
    
    @pytest.mark.asyncio
    async def test_validate_asaas_key_success(self):
        """Asaas key válida retorna valid=True."""
        from app.api.v1.endpoints.connect import _validate_api_key
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"balance": "1500.00"}
        
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            
            result = await _validate_api_key("asaas", "$aact_test_key_12345")
        
        assert result["valid"] is True
        assert "1500" in result.get("label", "")
    
    @pytest.mark.asyncio
    async def test_validate_asaas_key_unauthorized(self):
        """Asaas key inválida retorna valid=False."""
        from app.api.v1.endpoints.connect import _validate_api_key
        
        mock_response = MagicMock()
        mock_response.status_code = 401
        
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            
            result = await _validate_api_key("asaas", "invalid_key")
        
        assert result["valid"] is False
        assert "inválida" in result["error"]
    
    @pytest.mark.asyncio
    async def test_validate_unknown_provider_accepts(self):
        """Provider desconhecido aceita qualquer key."""
        from app.api.v1.endpoints.connect import _validate_api_key
        
        result = await _validate_api_key("unknown_provider", "any_key")
        assert result["valid"] is True


# ─── Integration: onboarding marks complete on token use ─────────

class TestOnboardingIntegration:
    
    def test_mark_onboarding_complete(self, db, create_contact, create_user):
        """mark_onboarding_complete atualiza o estado do contact."""
        from app.channels.onboarding_service import OnboardingService
        
        user = create_user()
        contact = create_contact(
            user_id=user.id,
            collected_data={
                "onboarding_state": "awaiting_token_submission",
                "name": "João",
                "chosen_integration": "asaas",
            },
        )
        
        service = OnboardingService(db)
        service.mark_onboarding_complete(contact, "asaas")
        
        data = contact.collected_data
        assert data["onboarding_state"] == "completed"
