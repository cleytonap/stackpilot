"""
Testes da integração MercadoPago — agente, OAuth helpers e validação.

Verifica:
- Criação do agente e capabilities
- Sandbox agent herança
- OAuth token parsing, resolução e expiração
- Refresh de credenciais (mocked)
- Validação de credenciais (mocked)
- Connect flow: OAuth URL generation
- Connect flow: API key validation para mercadopago/sandbox
"""

import pytest
import json
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock


# ─── MercadoPago Agent ──────────────────────────────────────────

class TestMercadoPagoAgent:
    """Testa o agente MercadoPago e suas capabilities."""

    def test_agent_basic_properties(self):
        """Agent tem nome, display_name e category corretos."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        assert agent.name == "mercadopago"
        assert agent.display_name == "Mercado Pago"
        assert agent.category == "payment"
        assert agent.BASE_URL == "https://api.mercadopago.com"

    def test_capabilities_have_required_actions(self):
        """Agent define todas as actions esperadas."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()
        caps = agent.get_capabilities()

        expected_actions = [
            "get_balance",
            "list_payments",
            "get_payment",
            "list_point_devices",
            "get_point_sales",
            "create_qr_code",
            "list_customers",
            "create_payment_link",
            "get_daily_summary",
            "create_refund",
            "get_account_info",
        ]

        for action in expected_actions:
            assert action in caps["actions"], f"Action '{action}' não encontrada"

    def test_capabilities_have_categories(self):
        """Cada action tem category (read/create/modify)."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()
        caps = agent.get_capabilities()

        for name, action in caps["actions"].items():
            assert "category" in action, f"Action '{name}' sem category"
            assert action["category"] in ("read", "create", "modify"), (
                f"Action '{name}' com category inválida: {action['category']}"
            )

    def test_auth_type_without_client_id(self):
        """Sem CLIENT_ID configurado, auth_type é 'api_key'."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.MERCADOPAGO_CLIENT_ID = ""
            assert agent.auth_type == "api_key"

    def test_auth_type_with_client_id(self):
        """Com CLIENT_ID configurado, auth_type é 'oauth'."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.MERCADOPAGO_CLIENT_ID = "123456"
            assert agent.auth_type == "oauth"

    def test_setup_message_api_key(self):
        """Setup message menciona Access Token quando auth_type é api_key."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        with patch.object(type(agent), "auth_type", new_callable=lambda: property(lambda self: "api_key")):
            msg = agent.get_setup_message("https://example.com/connect/123")
            assert "Access Token" in msg
            assert "https://example.com/connect/123" in msg

    def test_setup_message_oauth(self):
        """Setup message menciona autorização quando auth_type é oauth."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        with patch.object(type(agent), "auth_type", new_callable=lambda: property(lambda self: "oauth")):
            msg = agent.get_setup_message("https://example.com/connect/123")
            assert "autorize" in msg.lower()
            assert "https://example.com/connect/123" in msg


# ─── MercadoPago Sandbox Agent ──────────────────────────────────

class TestMercadoPagoSandboxAgent:
    """Testa o agente MercadoPago Sandbox."""

    def test_sandbox_inherits_mercadopago(self):
        """Sandbox agent herda de MercadoPagoAgent."""
        from app.agents.mercadopago import MercadoPagoAgent
        from app.agents.mercadopago_sandbox import MercadoPagoSandboxAgent

        agent = MercadoPagoSandboxAgent()
        assert isinstance(agent, MercadoPagoAgent)

    def test_sandbox_properties(self):
        """Sandbox tem nome e auth_type distintos."""
        from app.agents.mercadopago_sandbox import MercadoPagoSandboxAgent

        agent = MercadoPagoSandboxAgent()

        assert agent.name == "mercadopago_sandbox"
        assert agent.display_name == "Mercado Pago Sandbox"
        assert agent.auth_type == "api_key"  # Sandbox always uses api_key

    def test_sandbox_shares_capabilities(self):
        """Sandbox tem as mesmas capabilities que produção."""
        from app.agents.mercadopago import MercadoPagoAgent
        from app.agents.mercadopago_sandbox import MercadoPagoSandboxAgent

        prod = MercadoPagoAgent()
        sandbox = MercadoPagoSandboxAgent()

        prod_actions = set(prod.get_capabilities()["actions"].keys())
        sandbox_actions = set(sandbox.get_capabilities()["actions"].keys())

        assert prod_actions == sandbox_actions

    def test_sandbox_same_base_url(self):
        """Sandbox usa mesma BASE_URL (MercadoPago não tem URL sandbox separada)."""
        from app.agents.mercadopago import MercadoPagoAgent
        from app.agents.mercadopago_sandbox import MercadoPagoSandboxAgent

        assert MercadoPagoSandboxAgent().BASE_URL == MercadoPagoAgent().BASE_URL

    def test_sandbox_setup_message(self):
        """Sandbox setup message menciona 'Access Token de teste'."""
        from app.agents.mercadopago_sandbox import MercadoPagoSandboxAgent

        agent = MercadoPagoSandboxAgent()
        msg = agent.get_setup_message("https://example.com/connect/456")

        assert "teste" in msg.lower()
        assert "https://example.com/connect/456" in msg


# ─── OAuth Token Helpers ─────────────────────────────────────────

class TestMercadoPagoOAuthHelpers:
    """Testa os helpers de OAuth token do MercadoPagoAgent."""

    def _make_agent(self):
        from app.agents.mercadopago import MercadoPagoAgent
        return MercadoPagoAgent()

    def _make_oauth_cred(self, **overrides):
        """Cria credencial OAuth em formato JSON."""
        token_data = {
            "access_token": "TEST-access-token-12345",
            "refresh_token": "TG-refresh-token-67890",
            "token_type": "Bearer",
            "expires_at": (datetime.utcnow() + timedelta(hours=6)).isoformat(),
            "scope": "read offline_access write",
            "user_id": 123456,
        }
        token_data.update(overrides)
        return {"api_key": json.dumps(token_data)}

    def test_parse_token_data_from_oauth_json(self):
        """Parse token JSON válido retorna dict com access_token."""
        agent = self._make_agent()
        cred = self._make_oauth_cred()

        token_data = agent._parse_token_data(cred)

        assert token_data is not None
        assert token_data["access_token"] == "TEST-access-token-12345"
        assert token_data["refresh_token"] == "TG-refresh-token-67890"

    def test_parse_token_data_from_plain_key(self):
        """Plain API key (não JSON) retorna None."""
        agent = self._make_agent()
        cred = {"api_key": "APP_USR-12345-plain-token"}

        token_data = agent._parse_token_data(cred)

        assert token_data is None

    def test_resolve_access_token_from_oauth(self):
        """Resolve access_token de credencial OAuth JSON."""
        agent = self._make_agent()
        cred = self._make_oauth_cred(access_token="my-oauth-token")

        token = agent._resolve_access_token(cred)

        assert token == "my-oauth-token"

    def test_resolve_access_token_from_plain(self):
        """Resolve access_token de plain api_key."""
        agent = self._make_agent()
        cred = {"api_key": "APP_USR-plain-token"}

        token = agent._resolve_access_token(cred)

        assert token == "APP_USR-plain-token"

    def test_resolve_access_token_empty(self):
        """Credencial vazia retorna string vazia."""
        agent = self._make_agent()

        token = agent._resolve_access_token({})

        assert token == ""

    def test_token_not_expired_future(self):
        """Token com expires_at no futuro não está expirado."""
        agent = self._make_agent()
        cred = self._make_oauth_cred(
            expires_at=(datetime.utcnow() + timedelta(hours=1)).isoformat()
        )

        assert agent.is_token_expired(cred) is False

    def test_token_expired_past(self):
        """Token com expires_at no passado está expirado."""
        agent = self._make_agent()
        cred = self._make_oauth_cred(
            expires_at=(datetime.utcnow() - timedelta(hours=1)).isoformat()
        )

        assert agent.is_token_expired(cred) is True

    def test_token_expired_within_buffer(self):
        """Token que expira em menos de 5 minutos é considerado expirado."""
        agent = self._make_agent()
        cred = self._make_oauth_cred(
            expires_at=(datetime.utcnow() + timedelta(minutes=3)).isoformat()
        )

        assert agent.is_token_expired(cred) is True

    def test_plain_key_never_expires(self):
        """Plain api_key sempre retorna False para is_token_expired."""
        agent = self._make_agent()
        cred = {"api_key": "APP_USR-plain-token"}

        assert agent.is_token_expired(cred) is False

    def test_token_missing_expires_at_is_expired(self):
        """Token OAuth sem expires_at é considerado expirado."""
        agent = self._make_agent()
        cred = self._make_oauth_cred()
        # Remove expires_at
        data = json.loads(cred["api_key"])
        del data["expires_at"]
        cred["api_key"] = json.dumps(data)

        assert agent.is_token_expired(cred) is True


# ─── Refresh Credentials ─────────────────────────────────────────

class TestMercadoPagoRefreshCredentials:
    """Testa o refresh de credenciais OAuth."""

    def _make_agent(self):
        from app.agents.mercadopago import MercadoPagoAgent
        return MercadoPagoAgent()

    def _make_oauth_cred(self):
        token_data = {
            "access_token": "old-access-token",
            "refresh_token": "valid-refresh-token",
            "expires_at": (datetime.utcnow() - timedelta(hours=1)).isoformat(),
        }
        return {"api_key": json.dumps(token_data)}

    @pytest.mark.asyncio
    async def test_refresh_success(self):
        """Refresh com sucesso retorna novas credenciais."""
        agent = self._make_agent()
        cred = self._make_oauth_cred()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new-access-token",
            "refresh_token": "new-refresh-token",
            "expires_in": 21600,
        }

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient, \
             patch("app.core.config.settings") as mock_settings:
            mock_settings.MERCADOPAGO_CLIENT_ID = "test-client-id"
            mock_settings.MERCADOPAGO_CLIENT_SECRET = "test-client-secret"
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.refresh_credentials(cred)

        assert result is not None
        new_data = json.loads(result["api_key"])
        assert new_data["access_token"] == "new-access-token"
        assert new_data["refresh_token"] == "new-refresh-token"

    @pytest.mark.asyncio
    async def test_refresh_failure_returns_none(self):
        """Refresh com erro retorna None."""
        agent = self._make_agent()
        cred = self._make_oauth_cred()

        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = '{"error": "invalid_grant"}'

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient, \
             patch("app.core.config.settings") as mock_settings:
            mock_settings.MERCADOPAGO_CLIENT_ID = "test-client-id"
            mock_settings.MERCADOPAGO_CLIENT_SECRET = "test-client-secret"
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.refresh_credentials(cred)

        assert result is None

    @pytest.mark.asyncio
    async def test_refresh_plain_key_returns_none(self):
        """Refresh com plain api_key (não OAuth) retorna None."""
        agent = self._make_agent()
        cred = {"api_key": "APP_USR-plain-token"}

        result = await agent.refresh_credentials(cred)

        assert result is None

    @pytest.mark.asyncio
    async def test_refresh_no_refresh_token_returns_none(self):
        """Refresh sem refresh_token retorna None."""
        agent = self._make_agent()
        cred = {"api_key": json.dumps({"access_token": "abc", "expires_at": "2099-01-01"})}

        result = await agent.refresh_credentials(cred)

        assert result is None


# ─── Execute Action ──────────────────────────────────────────────

class TestMercadoPagoExecuteAction:
    """Testa a execução de actions do agente."""

    def _make_agent(self):
        from app.agents.mercadopago import MercadoPagoAgent
        return MercadoPagoAgent()

    @pytest.mark.asyncio
    async def test_execute_unknown_action(self):
        """Action desconhecida retorna erro."""
        agent = self._make_agent()
        cred = {"api_key": "test-token"}

        result = await agent.execute_action("nonexistent_action", {}, cred)

        assert result.success is False
        assert "não suportada" in result.error

    @pytest.mark.asyncio
    async def test_execute_without_token(self):
        """Sem token retorna erro."""
        agent = self._make_agent()

        result = await agent.execute_action("get_balance", {}, {})

        assert result.success is False
        assert "não encontrado" in result.error.lower()

    @pytest.mark.asyncio
    async def test_execute_get_balance_success(self):
        """get_balance com sucesso retorna saldo."""
        agent = self._make_agent()
        cred = {"api_key": "test-token"}

        mock_user_response = MagicMock()
        mock_user_response.status_code = 200
        mock_user_response.json.return_value = {"id": 123, "email": "test@test.com"}

        mock_balance_response = MagicMock()
        mock_balance_response.status_code = 200
        mock_balance_response.json.return_value = {
            "available_balance": 1500.50,
            "unavailable_balance": 200.00,
            "total_amount": 1700.50,
        }

        mock_client = AsyncMock()
        mock_client.get.side_effect = [mock_user_response, mock_balance_response]

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.execute_action("get_balance", {}, cred)

        assert result.success is True
        assert result.data["available_balance"] == 1500.50

    @pytest.mark.asyncio
    async def test_execute_create_refund_requires_payment_id(self):
        """create_refund sem payment_id retorna erro."""
        agent = self._make_agent()
        cred = {"api_key": "test-token"}

        with patch("httpx.AsyncClient") as MockClient:
            mock_client = AsyncMock()
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.execute_action("create_refund", {}, cred)

        assert result.success is False
        assert "payment_id" in result.error.lower()


# ─── Validate Credentials ──────────────────────────────────────

class TestMercadoPagoValidateCredentials:
    """Testa validação de credenciais."""

    def test_validate_valid_token(self):
        """Token válido retorna True."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.get.return_value = mock_response
            MockClient.return_value.__enter__ = MagicMock(return_value=mock_client)
            MockClient.return_value.__exit__ = MagicMock(return_value=False)

            result = agent.validate_credentials({"api_key": "valid-token"})

        assert result is True

    def test_validate_invalid_token(self):
        """Token inválido retorna False."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()

        mock_response = MagicMock()
        mock_response.status_code = 401

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.get.return_value = mock_response
            MockClient.return_value.__enter__ = MagicMock(return_value=mock_client)
            MockClient.return_value.__exit__ = MagicMock(return_value=False)

            result = agent.validate_credentials({"api_key": "invalid-token"})

        assert result is False

    def test_validate_empty_credentials(self):
        """Credencial vazia retorna False."""
        from app.agents.mercadopago import MercadoPagoAgent

        agent = MercadoPagoAgent()
        result = agent.validate_credentials({})
        assert result is False


# ─── Connect Validation ──────────────────────────────────────────

try:
    from fastapi import status as _  # noqa
    _HAS_FASTAPI = True
except ImportError:
    _HAS_FASTAPI = False


@pytest.mark.skipif(not _HAS_FASTAPI, reason="fastapi not installed")
class TestConnectMercadoPagoValidation:
    """Testa a validação de API key no connect endpoint."""

    @pytest.mark.asyncio
    async def test_validate_mercadopago_key_success(self):
        """MercadoPago key válida retorna valid=True com email."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"email": "seller@test.com"}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("mercadopago", "APP_USR-test-token")

        assert result["valid"] is True
        assert "seller@test.com" in result["label"]

    @pytest.mark.asyncio
    async def test_validate_mercadopago_key_unauthorized(self):
        """MercadoPago key inválida retorna valid=False."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 401

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("mercadopago", "invalid-token")

        assert result["valid"] is False
        assert "inválido" in result["error"]

    @pytest.mark.asyncio
    async def test_validate_mercadopago_sandbox_success(self):
        """MercadoPago Sandbox key válida retorna valid=True."""
        from app.api.v1.endpoints.connect import _validate_api_key

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"email": "test_user@testuser.com"}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _validate_api_key("mercadopago_sandbox", "TEST-test-token")

        assert result["valid"] is True
        assert "Sandbox" in result["label"]


# ─── Registry ────────────────────────────────────────────────────

class TestMercadoPagoRegistry:
    """Testa o registro dos agentes MercadoPago no AgentRegistry."""

    def test_mercadopago_registered(self):
        """MercadoPago está registrado no AgentRegistry."""
        from app.agents.registry import AgentRegistry

        registry = AgentRegistry()
        agents = registry.list_agents()

        assert "mercadopago" in agents
        assert "mercadopago_sandbox" in agents

    def test_mercadopago_agent_accessible(self):
        """MercadoPago agent é acessível via get_agent."""
        from app.agents.registry import AgentRegistry

        registry = AgentRegistry()

        mp = registry.get_agent("mercadopago")
        assert mp is not None
        assert mp.name == "mercadopago"

        sb = registry.get_agent("mercadopago_sandbox")
        assert sb is not None
        assert sb.name == "mercadopago_sandbox"


# ─── APIProvider Enum ────────────────────────────────────────────

class TestAPIProviderEnum:
    """Testa o enum APIProvider com novos valores."""

    def test_mercadopago_sandbox_in_enum(self):
        """mercadopago_sandbox existe no enum APIProvider."""
        from app.models.api_credential import APIProvider

        assert APIProvider.MERCADOPAGO.value == "mercadopago"
        assert APIProvider.MERCADOPAGO_SANDBOX.value == "mercadopago_sandbox"


# ─── get_period_metrics ───────────────────────────────────────────

class TestGetPeriodMetrics:
    """Testa a camada de agregação get_period_metrics."""

    def _make_agent(self):
        from app.agents.mercadopago import MercadoPagoAgent
        return MercadoPagoAgent()

    def _make_payment(self, amount=100.0, fee_details=None, net=None, payer_id=1):
        return {
            "id": 1001,
            "transaction_amount": amount,
            "transaction_details": {"net_received_amount": net},
            "fee_details": fee_details,
            "date_created": "2024-03-01T10:00:00-03:00",
            "payment_type_id": "credit_card",
            "payment_method_id": "visa",
            "payer": {"id": payer_id, "email": f"payer{payer_id}@test.com"},
            "description": "venda teste",
            "operation_type": "regular_payment",
            "money_release_date": None,
        }

    @pytest.mark.asyncio
    async def test_missing_dates_returns_error(self):
        """Sem begin_date/end_date retorna erro."""
        agent = self._make_agent()

        result = await agent._get_period_metrics({"Authorization": "Bearer tok"}, {})

        assert result.success is False
        assert "obrigatórios" in result.error

    @pytest.mark.asyncio
    async def test_invalid_status_returns_error(self):
        """Status inválido retorna erro."""
        agent = self._make_agent()
        params = {"begin_date": "2024-03-01", "end_date": "2024-03-31", "status": "cancelled"}

        result = await agent._get_period_metrics({"Authorization": "Bearer tok"}, params)

        assert result.success is False
        assert "inválido" in result.error

    @pytest.mark.asyncio
    async def test_basic_aggregation(self):
        """Agregação básica: gross, net, fees, total_results, pages_fetched."""
        agent = self._make_agent()
        payments = [
            self._make_payment(amount=100.0, fee_details=[{"amount": 5.0}], net=95.0),
            self._make_payment(amount=200.0, fee_details=[{"amount": 10.0}], net=190.0),
        ]
        # api_total=2, pages_fetched=1
        paginate_ret = (payments, True, [], 2, 1)

        with patch.object(agent, "_paginate_all", return_value=paginate_ret):
            result = await agent._get_period_metrics(
                {"Authorization": "Bearer tok"},
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
            )

        assert result.success is True
        d = result.data
        assert d["gross_amount"] == 300.0
        assert d["net_amount"] == 285.0
        assert d["fees_amount"] == 15.0
        assert d["total_results"] == 2
        assert d["pages_fetched"] == 1
        assert d["average_ticket"] == 150.0
        assert d["is_complete"] is True
        assert d["warnings"] == []

    @pytest.mark.asyncio
    async def test_partial_result_uses_api_total(self):
        """Quando is_complete=False, total_results vem de api_total (não len(results))."""
        agent = self._make_agent()
        payments = [self._make_payment(amount=100.0)]
        # Apenas 1 baixado, mas API tem 500 no total
        paginate_ret = (payments, False, ["Resultado parcial: timeout"], 500, 3)

        with patch.object(agent, "_paginate_all", return_value=paginate_ret):
            result = await agent._get_period_metrics(
                {"Authorization": "Bearer tok"},
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
            )

        assert result.success is True
        d = result.data
        assert d["total_results"] == 500   # api_total, não len(results)
        assert d["pages_fetched"] == 3
        assert d["is_complete"] is False
        assert len(d["warnings"]) > 0

    @pytest.mark.asyncio
    async def test_http_error_on_first_page_returns_failure(self):
        """Erro HTTP na primeira página não deve ser mascarado como sucesso."""
        agent = self._make_agent()
        paginate_ret = ([], False, ["Erro HTTP 400 na página 1."], 0, 0)

        with patch.object(agent, "_paginate_all", return_value=paginate_ret):
            result = await agent._get_period_metrics(
                {"Authorization": "Bearer tok"},
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
            )

        assert result.success is False
        assert "Falha ao consultar pagamentos no MercadoPago" in result.error
        assert result.data["is_complete"] is False
        assert result.data["pages_fetched"] == 0

    def test_format_mp_datetime_uses_utc_milliseconds(self):
        """Formato de query para MP deve ficar em UTC com milissegundos."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        agent = self._make_agent()
        dt = datetime(2026, 3, 26, 23, 59, 59, tzinfo=ZoneInfo("America/Sao_Paulo"))
        assert agent._format_mp_datetime(dt) == "2026-03-27T02:59:59.000Z"

    @pytest.mark.asyncio
    async def test_fee_amount_zero_not_null(self):
        """fee_amount deve ser 0.0 quando fee_details presente com valor zero, não None."""
        agent = self._make_agent()
        payments = [self._make_payment(amount=50.0, fee_details=[{"amount": 0.0}], net=50.0)]
        paginate_ret = (payments, True, [], 1, 1)

        # Testar também via _list_payments — cria mock de response
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "results": [self._make_payment(amount=50.0, fee_details=[{"amount": 0.0}], net=50.0)],
            "paging": {"total": 1},
        }

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.execute_action(
                "list_payments",
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
                {"api_key": "tok"},
            )

        assert result.success is True
        payment = result.data["payments"][0]
        # Zero taxa deve ser 0.0, não None
        assert payment["fee_amount"] == 0.0
        assert payment["fee_amount"] is not None

    @pytest.mark.asyncio
    async def test_fee_amount_null_when_fee_details_absent(self):
        """fee_amount deve ser None quando fee_details ausente."""
        agent = self._make_agent()

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        payment_no_fees = self._make_payment(amount=80.0, net=80.0)
        del payment_no_fees["fee_details"]  # ausente, não vazio
        mock_resp.json.return_value = {
            "results": [payment_no_fees],
            "paging": {"total": 1},
        }

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await agent.execute_action(
                "list_payments",
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
                {"api_key": "tok"},
            )

        assert result.success is True
        payment = result.data["payments"][0]
        assert payment["fee_amount"] is None

    @pytest.mark.asyncio
    async def test_fees_missing_fee_details_warning(self):
        """Warning emitido quando pagamentos não têm fee_details."""
        agent = self._make_agent()
        payment = self._make_payment(amount=100.0, net=100.0)
        del payment["fee_details"]
        paginate_ret = ([payment], True, [], 1, 1)

        with patch.object(agent, "_paginate_all", return_value=paginate_ret):
            result = await agent._get_period_metrics(
                {"Authorization": "Bearer tok"},
                {"begin_date": "2024-03-01", "end_date": "2024-03-31"},
            )

        assert result.success is True
        assert any("fee_details" in w for w in result.data["warnings"])

    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached(self):
        """Segunda chamada com mesma chave retorna cache sem chamar _paginate_all."""
        agent = self._make_agent()
        payments = [self._make_payment(amount=100.0, fee_details=[], net=90.0)]
        paginate_ret = (payments, True, [], 1, 1)

        params = {
            "begin_date": "2024-03-01",
            "end_date": "2024-03-31",
            "_workspace_id": "ws-1",
        }

        with patch.object(agent, "_paginate_all", return_value=paginate_ret) as mock_pag:
            await agent._get_period_metrics({"Authorization": "Bearer tok"}, params)
            result2 = await agent._get_period_metrics({"Authorization": "Bearer tok"}, params)

        # _paginate_all chamado apenas uma vez — segunda vem do cache
        assert mock_pag.call_count == 1
        assert result2.success is True

    @pytest.mark.asyncio
    async def test_partial_result_cached_with_short_ttl(self):
        """Resultado parcial é cacheado com TTL curto (30s)."""
        import time as _time

        agent = self._make_agent()
        payments = [self._make_payment(amount=100.0, fee_details=[], net=90.0)]
        paginate_ret = (payments, False, ["parcial"], 500, 2)

        params = {
            "begin_date": "2024-03-01",
            "end_date": "2024-03-31",
            "_workspace_id": "ws-2",
        }

        with patch.object(agent, "_paginate_all", return_value=paginate_ret):
            await agent._get_period_metrics({"Authorization": "Bearer tok"}, params)

        cache_key = ("ws-2", "2024-03-01", "2024-03-31", "approved")
        entry = agent._metrics_cache.get(cache_key)
        assert entry is not None
        expires_in = entry[1] - _time.monotonic()
        # TTL parcial: ~30s, não 300s
        assert expires_in < 60.0
