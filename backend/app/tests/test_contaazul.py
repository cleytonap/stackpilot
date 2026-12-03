"""
Testes da integração Conta Azul — agente, helpers de paginação, cache e analytics.

Verifica:
- Criação do agente e capabilities
- OAuth token parsing e expiração
- _resolve_pagination (3 casos: itens_totais, heurística len, borderline)
- Cache helpers (_cache_get / _cache_set / _invalidate_cache)
- _get_financial_summary (aggregation, cache hit, budget esgotado)
- Handlers corrigidos (D6): list_customers plural params, list_contracts dates,
  list_invoices / list_service_invoices params corretos
- execute_action: dispatch get_financial_summary, action desconhecida
"""

import json
import pytest
import time
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock


# ─── Helpers ─────────────────────────────────────────────────────

def _make_agent():
    from app.agents.contaazul import ContaAzulAgent
    return ContaAzulAgent()


def _make_cred(access_token="test-access-token", **overrides):
    token_data = {
        "access_token": access_token,
        "refresh_token": "test-refresh-token",
        "token_type": "Bearer",
        "expires_at": (datetime.utcnow() + timedelta(hours=1)).isoformat(),
    }
    token_data.update(overrides)
    return {"api_key": json.dumps(token_data)}


# ─── Agent básico ─────────────────────────────────────────────────

class TestContaAzulAgent:
    """Testa propriedades básicas e capabilities."""

    def test_agent_basic_properties(self):
        agent = _make_agent()
        assert agent.name == "contaazul"
        assert agent.display_name == "Conta Azul"
        assert agent.category == "financial"
        assert agent.auth_type == "oauth"
        assert agent.BASE_URL == "https://api-v2.contaazul.com"

    def test_capabilities_have_required_actions(self):
        agent = _make_agent()
        caps = agent.get_capabilities()
        expected = [
            "get_financial_summary",
            "list_customers", "get_customer", "create_customer",
            "list_sales", "get_sale", "create_sale", "get_sale_pdf",
            "list_receivables", "create_receivable",
            "list_payables", "create_payable",
            "get_balance", "list_categories",
            "list_invoices", "list_service_invoices",
            "list_contracts", "list_sellers",
        ]
        for action in expected:
            assert action in caps["actions"], f"Action '{action}' não encontrada"

    def test_capabilities_have_categories(self):
        agent = _make_agent()
        caps = agent.get_capabilities()
        for name, action in caps["actions"].items():
            assert "category" in action, f"Action '{name}' sem category"
            assert action["category"] in ("read", "create", "modify"), (
                f"Action '{name}' com category inválida: {action['category']}"
            )

    def test_get_financial_summary_in_capabilities(self):
        agent = _make_agent()
        caps = agent.get_capabilities()
        gfs = caps["actions"]["get_financial_summary"]
        assert gfs["category"] == "read"
        assert "data_inicio" in gfs["parameters"]
        assert "data_fim" in gfs["parameters"]
        assert "emissão" in gfs["description"].lower()
        assert "vencimento" in gfs["description"].lower()

    def test_list_contracts_has_date_params(self):
        """Parâmetros de data usam nomes nativos da API CA."""
        agent = _make_agent()
        caps = agent.get_capabilities()
        params = caps["actions"]["list_contracts"]["parameters"]
        assert "data_inicio" in params
        assert "data_fim" in params

    def test_page_defaults_are_1(self):
        """D7: pagina default deve ser 1 (não 0) em todas as listagens com pagina param."""
        agent = _make_agent()
        caps = agent.get_capabilities()
        for name, action in caps["actions"].items():
            if "pagina" in action.get("parameters", {}):
                desc = action["parameters"]["pagina"]
                assert "default: 0" not in desc, (
                    f"Action '{name}' ainda usa pagina default 0"
                )

    def test_cache_initialised(self):
        """Agent inicializa com cache vazio."""
        agent = _make_agent()
        assert hasattr(agent, "_summary_cache")
        assert agent._summary_cache == {}

    def test_setup_message_contains_link(self):
        agent = _make_agent()
        msg = agent.get_setup_message("https://example.com/connect/ca")
        assert "https://example.com/connect/ca" in msg


# ─── OAuth helpers ────────────────────────────────────────────────

class TestContaAzulOAuth:
    """Testa parsing de token e expiração."""

    def test_parse_oauth_json(self):
        agent = _make_agent()
        cred = _make_cred(access_token="my-token")
        data = agent._parse_token_data(cred)
        assert data["access_token"] == "my-token"
        assert "refresh_token" in data

    def test_parse_plain_string(self):
        agent = _make_agent()
        cred = {"api_key": "plain-jwt-token"}
        data = agent._parse_token_data(cred)
        assert data["access_token"] == "plain-jwt-token"

    def test_not_expired_future(self):
        agent = _make_agent()
        # Usa datetime.now() (local) para alinhar com a implementação que
        # compara via datetime.now(expiry.tzinfo) onde tzinfo=None → local.
        cred = _make_cred(expires_at=(datetime.now() + timedelta(hours=1)).isoformat())
        assert agent.is_token_expired(cred) is False

    def test_expired_past(self):
        agent = _make_agent()
        cred = _make_cred(expires_at=(datetime.now() - timedelta(hours=1)).isoformat())
        assert agent.is_token_expired(cred) is True

    def test_expired_within_buffer(self):
        """Token que expira em menos de 5 minutos é considerado expirado."""
        agent = _make_agent()
        cred = _make_cred(expires_at=(datetime.now() + timedelta(minutes=3)).isoformat())
        assert agent.is_token_expired(cred) is True

    def test_plain_key_never_expires(self):
        agent = _make_agent()
        cred = {"api_key": "plain-token-no-json"}
        assert agent.is_token_expired(cred) is False

    def test_missing_expires_at_assumes_valid(self):
        """Quando expires_at está ausente, assume que o token não expira (retorna False).
        Tokens sem campo de expiração são tratados como não-OAuth (ex: API keys fixas).
        """
        agent = _make_agent()
        data = {"access_token": "tok", "refresh_token": "ref"}
        cred = {"api_key": json.dumps(data)}
        assert agent.is_token_expired(cred) is False


# ─── _resolve_pagination ─────────────────────────────────────────

class TestResolvePagination:
    """Testa os 3 casos da lógica de is_complete (D4)."""

    def test_case1_itens_totais_complete(self):
        """Caso 1: API retornou itens_totais e cumulative count >= total."""
        agent = _make_agent()
        data = {"itens_totais": 50}
        items = list(range(50))  # 50 items, página 1, size 100 → completo
        total_results, is_complete, next_page = agent._resolve_pagination(data, items, page=1, size=100)
        assert total_results == 50
        assert is_complete is True
        assert next_page is None

    def test_case1_itens_totais_incomplete(self):
        """Caso 1: Apenas primeira página de muitas."""
        agent = _make_agent()
        data = {"itens_totais": 250}
        items = list(range(100))  # page=1, size=100, cumulative=100 < 250
        total_results, is_complete, next_page = agent._resolve_pagination(data, items, page=1, size=100)
        assert total_results == 250
        assert is_complete is False
        assert next_page == 2

    def test_case1_formula_correct_page2(self):
        """Caso 1 na página 2: (2-1)*100 + 80 = 180 >= 180 → completo."""
        agent = _make_agent()
        data = {"itens_totais": 180}
        items = list(range(80))  # page=2, size=100, cumulative=(1)*100+80=180
        total_results, is_complete, next_page = agent._resolve_pagination(data, items, page=2, size=100)
        assert is_complete is True
        assert next_page is None

    def test_case1_formula_no_overflow(self):
        """Regressão D4: page=1, size=100, len=100, total=200 → NÃO deve ser complete."""
        agent = _make_agent()
        data = {"itens_totais": 200}
        items = list(range(100))  # page=1, fórmula errada antiga daria 200>=200→True
        _, is_complete, next_page = agent._resolve_pagination(data, items, page=1, size=100)
        assert is_complete is False  # (1-1)*100 + 100 = 100 < 200
        assert next_page == 2

    def test_case2_heuristica_len_lt_size(self):
        """Caso 2: len(items) < size → completo sem itens_totais."""
        agent = _make_agent()
        data = {}  # sem itens_totais
        items = list(range(17))  # 17 < 20 = size
        total_results, is_complete, next_page = agent._resolve_pagination(data, items, page=1, size=20)
        assert total_results is None
        assert is_complete is True
        assert next_page is None

    def test_case3_borderline_len_eq_size(self):
        """Caso 3: len(items) == size sem itens_totais → assume incomplete (sem peek)."""
        agent = _make_agent()
        data = {}
        items = list(range(20))  # 20 == 20 = size
        total_results, is_complete, next_page = agent._resolve_pagination(data, items, page=1, size=20)
        assert total_results is None
        assert is_complete is False
        assert next_page == 2

    def test_non_list_items_treated_as_1(self):
        """Items não-lista (fallback de shape inesperado) contado como 1."""
        agent = _make_agent()
        data = {}
        _, is_complete, _ = agent._resolve_pagination(data, "not-a-list", page=1, size=20)
        # 1 < 20 → complete
        assert is_complete is True


# ─── Cache helpers ────────────────────────────────────────────────

class TestCacheHelpers:
    """Testa _cache_get, _cache_set, _invalidate_cache."""

    def test_cache_set_and_get(self):
        agent = _make_agent()
        key = ("ws-1", "2026-03-01", "2026-03-31")
        data = {"gross_total": 5000.0}
        agent._cache_set(key, data, ttl=300.0)
        result = agent._cache_get(key)
        assert result == data

    def test_cache_miss_returns_none(self):
        agent = _make_agent()
        result = agent._cache_get(("ws-x", "2026-01-01", "2026-01-31"))
        assert result is None

    def test_cache_expired_returns_none(self):
        agent = _make_agent()
        key = ("ws-2", "2026-03-01", "2026-03-31")
        agent._cache_set(key, {"x": 1}, ttl=0.001)
        time.sleep(0.05)
        assert agent._cache_get(key) is None

    def test_invalidate_clears_workspace(self):
        agent = _make_agent()
        agent._cache_set(("ws-A", "2026-03-01", "2026-03-31"), {"a": 1})
        agent._cache_set(("ws-A", "2026-02-01", "2026-02-28"), {"b": 2})
        agent._cache_set(("ws-B", "2026-03-01", "2026-03-31"), {"c": 3})
        agent._invalidate_cache("ws-A")
        assert agent._cache_get(("ws-A", "2026-03-01", "2026-03-31")) is None
        assert agent._cache_get(("ws-A", "2026-02-01", "2026-02-28")) is None
        # ws-B intacto
        assert agent._cache_get(("ws-B", "2026-03-01", "2026-03-31")) is not None

    def test_cache_max_size_evicts_oldest(self):
        agent = _make_agent()
        # Preenche até MAX_SIZE (200)
        for i in range(200):
            agent._cache_set((f"ws-{i}", "2026-01-01", "2026-01-31"), {"i": i}, ttl=9999.0)
        # Adiciona mais um → eviction
        agent._cache_set(("ws-new", "2026-01-01", "2026-01-31"), {"new": True}, ttl=9999.0)
        assert len(agent._summary_cache) == 200
        assert agent._cache_get(("ws-new", "2026-01-01", "2026-01-31")) is not None


# ─── _get_financial_summary ──────────────────────────────────────

class TestGetFinancialSummary:
    """Testa a action de agregação financeira."""

    def _make_sales(self, n=5, base_value=1000.0):
        return [
            {
                "id": f"sale-{i}",
                "numero": i,
                "data": "2026-03-15",
                "valorTotal": base_value,
                "status": "APPROVED",
                "nomeContato": f"Cliente {i}",
                "idContato": f"cid-{i % 3}",
            }
            for i in range(n)
        ]

    def _make_receivables(self, n=5, value=500.0, status="EM_ABERTO"):
        return [{"id": f"rec-{i}", "valor": value, "status": status} for i in range(n)]

    def _make_payables(self, n=3, value=300.0, status="EM_ABERTO"):
        return [{"id": f"pay-{i}", "valor": value, "status": status} for i in range(n)]

    @pytest.mark.asyncio
    async def test_basic_aggregation(self):
        """Agregação básica: gross_total, count, average_ticket, receivables, payables."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {
            "data_inicio": "2026-03-01",
            "data_fim": "2026-03-31",
            "_workspace_id": "ws-test",
            "_timezone": "America/Sao_Paulo",
        }

        sales = self._make_sales(n=4, base_value=1000.0)        # 4 × 1000 = 4000
        recs = self._make_receivables(n=3, value=500.0)          # 3 × 500 = 1500
        pays = self._make_payables(n=2, value=300.0)             # 2 × 300 = 600

        paginate_returns = [
            (sales, True, [], 4, 1),   # vendas
            (recs, True, [], 3, 1),    # recebíveis
            (pays, True, [], 2, 1),    # pagáveis
        ]

        with patch.object(agent, "_paginate_ca", side_effect=paginate_returns):
            result = await agent._get_financial_summary(headers, params)

        assert result.success is True
        d = result.data
        assert d["sales"]["gross_total"] == 4000.0
        assert d["sales"]["count"] == 4
        assert d["sales"]["average_ticket"] == 1000.0
        assert d["receivables"]["total_amount"] == 1500.0
        assert d["payables"]["total_amount"] == 600.0
        assert d["is_complete"] is True
        assert d["warnings"] == []

    @pytest.mark.asyncio
    async def test_top_sales_sorted_desc(self):
        """top_sales deve estar em ordem decrescente de valor."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {"data_inicio": "2026-03-01", "data_fim": "2026-03-31"}

        sales = [
            {"id": "s1", "numero": 1, "data": "2026-03-01", "valorTotal": 100.0, "status": "APPROVED", "nomeContato": "A", "idContato": "c1"},
            {"id": "s2", "numero": 2, "data": "2026-03-02", "valorTotal": 500.0, "status": "APPROVED", "nomeContato": "B", "idContato": "c2"},
            {"id": "s3", "numero": 3, "data": "2026-03-03", "valorTotal": 300.0, "status": "APPROVED", "nomeContato": "C", "idContato": "c3"},
        ]

        with patch.object(agent, "_paginate_ca", side_effect=[
            (sales, True, [], 3, 1),
            ([], True, [], 0, 1),
            ([], True, [], 0, 1),
        ]):
            result = await agent._get_financial_summary(headers, params)

        top = result.data["sales"]["top_sales"]
        assert top[0]["total"] == 500.0
        assert top[1]["total"] == 300.0
        assert top[2]["total"] == 100.0

    @pytest.mark.asyncio
    async def test_top_customers_aggregated(self):
        """top_customers agrega por idContato, soma valorTotal."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {"data_inicio": "2026-03-01", "data_fim": "2026-03-31"}

        sales = [
            {"id": "s1", "valorTotal": 1000.0, "status": "APPROVED", "nomeContato": "Cliente A", "idContato": "cA"},
            {"id": "s2", "valorTotal": 2000.0, "status": "APPROVED", "nomeContato": "Cliente A", "idContato": "cA"},
            {"id": "s3", "valorTotal": 500.0, "status": "APPROVED", "nomeContato": "Cliente B", "idContato": "cB"},
        ]

        with patch.object(agent, "_paginate_ca", side_effect=[
            (sales, True, [], 3, 1),
            ([], True, [], 0, 1),
            ([], True, [], 0, 1),
        ]):
            result = await agent._get_financial_summary(headers, params)

        top_customers = result.data["sales"]["top_customers"]
        assert top_customers[0]["customer_id"] == "cA"
        assert top_customers[0]["total"] == 3000.0
        assert top_customers[0]["sale_count"] == 2
        assert top_customers[1]["customer_id"] == "cB"

    @pytest.mark.asyncio
    async def test_is_complete_false_when_any_section_partial(self):
        """is_complete global é False se qualquer seção for parcial."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {"data_inicio": "2026-03-01", "data_fim": "2026-03-31"}

        with patch.object(agent, "_paginate_ca", side_effect=[
            ([{"id": "s1", "valorTotal": 100.0, "status": "A", "nomeContato": "X", "idContato": "c1"}], False, ["parcial"], 500, 3),
            ([], True, [], 0, 1),
            ([], True, [], 0, 1),
        ]):
            result = await agent._get_financial_summary(headers, params)

        assert result.data["is_complete"] is False
        assert result.data["sales"]["is_complete"] is False
        assert len(result.data["warnings"]) > 0

    @pytest.mark.asyncio
    async def test_cache_hit_skips_paginate(self):
        """Segunda chamada idêntica deve vir do cache sem chamar _paginate_ca."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {
            "data_inicio": "2026-03-01",
            "data_fim": "2026-03-31",
            "_workspace_id": "ws-cache",
        }

        with patch.object(agent, "_paginate_ca", side_effect=[
            ([], True, [], 0, 1),
            ([], True, [], 0, 1),
            ([], True, [], 0, 1),
        ]) as mock_pag:
            await agent._get_financial_summary(headers, params)
            result2 = await agent._get_financial_summary(headers, params)

        assert mock_pag.call_count == 3  # apenas na primeira chamada
        assert result2.success is True

    @pytest.mark.asyncio
    async def test_default_dates_use_current_month(self):
        """Sem date_start/date_end, usa 1º do mês / hoje baseado em _timezone."""
        agent = _make_agent()
        headers = {"Authorization": "Bearer tok"}
        params = {"_timezone": "America/Sao_Paulo"}

        captured_queries = []

        async def mock_paginate(client, url, headers, base_query, budget_start, **kwargs):
            captured_queries.append(base_query)
            return [], True, [], 0, 0

        with patch.object(agent, "_paginate_ca", side_effect=mock_paginate):
            await agent._get_financial_summary(headers, params)

        assert len(captured_queries) >= 1
        first_query = captured_queries[0]
        # date_start deve ser o 1º do mês corrente
        from datetime import date
        today = date.today()
        expected_start = today.replace(day=1).isoformat()
        assert first_query.get("data_inicio") == expected_start


# ─── Handlers corrigidos (D6) ────────────────────────────────────

class TestD6Fixes:
    """Valida que os handlers enviam os params corretos para a CA API."""

    def _mock_response(self, json_data, status=200):
        mock_resp = MagicMock()
        mock_resp.status_code = status
        mock_resp.json.return_value = json_data
        return mock_resp

    @pytest.mark.asyncio
    async def test_list_customers_uses_plural_params(self):
        """Filtros de clientes usam nomes nativos da API CA: busca, documentos, emails."""
        agent = _make_agent()
        cred = _make_cred()

        captured_params = {}

        async def mock_get(url, headers=None, params=None, timeout=None, **kwargs):
            captured_params.update(params or {})
            return self._mock_response({"content": [], "itens_totais": 0})

        mock_client = AsyncMock()
        mock_client.get = mock_get

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action(
                "list_customers",
                {"busca": "João", "documentos": "123", "emails": "joao@test.com"},
                cred,
            )

        assert "busca" in captured_params, "Deve usar 'busca' para filtro de nome"
        assert "documentos" in captured_params, "Deve usar 'documentos'"
        assert "emails" in captured_params, "Deve usar 'emails'"

    @pytest.mark.asyncio
    async def test_list_invoices_uses_correct_date_params(self):
        """D6: list_invoices deve usar data_inicial/data_final."""
        agent = _make_agent()
        cred = _make_cred()
        captured_params = {}

        async def mock_get(url, headers=None, params=None, timeout=None, **kwargs):
            captured_params.update(params or {})
            return self._mock_response([])

        mock_client = AsyncMock()
        mock_client.get = mock_get

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action(
                "list_invoices",
                {"data_inicial": "2026-03-01", "data_final": "2026-03-31"},
                cred,
            )

        assert "data_inicial" in captured_params, "Deve usar 'data_inicial'"
        assert "data_final" in captured_params, "Deve usar 'data_final'"
        assert "data_emissao_de" not in captured_params, "Não deve usar 'data_emissao_de' (bug antigo)"

    @pytest.mark.asyncio
    async def test_list_service_invoices_uses_correct_date_params(self):
        """D6: list_service_invoices deve usar data_competencia_de/ate."""
        agent = _make_agent()
        cred = _make_cred()
        captured_params = {}

        async def mock_get(url, headers=None, params=None, timeout=None, **kwargs):
            captured_params.update(params or {})
            return self._mock_response([])

        mock_client = AsyncMock()
        mock_client.get = mock_get

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action(
                "list_service_invoices",
                {"data_competencia_de": "2026-03-01", "data_competencia_ate": "2026-03-31"},
                cred,
            )

        assert "data_competencia_de" in captured_params
        assert "data_competencia_ate" in captured_params
        assert "data_emissao_de" not in captured_params

    @pytest.mark.asyncio
    async def test_list_contracts_sends_date_params(self):
        """D6: list_contracts deve enviar data_inicio e data_fim (obrigatórios pela API)."""
        agent = _make_agent()
        cred = _make_cred()
        captured_params = {}

        async def mock_get(url, headers=None, params=None, timeout=None, **kwargs):
            captured_params.update(params or {})
            return self._mock_response([])

        mock_client = AsyncMock()
        mock_client.get = mock_get

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action("list_contracts", {}, cred)

        assert "data_inicio" in captured_params, "Deve enviar data_inicio"
        assert "data_fim" in captured_params, "Deve enviar data_fim"

    @pytest.mark.asyncio
    async def test_list_contracts_uses_provided_dates(self):
        """list_contracts usa as datas fornecidas (não sobrescreve com defaults)."""
        agent = _make_agent()
        cred = _make_cred()
        captured_params = {}

        async def mock_get(url, headers=None, params=None, timeout=None, **kwargs):
            captured_params.update(params or {})
            return self._mock_response([])

        mock_client = AsyncMock()
        mock_client.get = mock_get

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action(
                "list_contracts",
                {"data_inicio": "2026-01-01", "data_fim": "2026-01-31"},
                cred,
            )

        assert captured_params["data_inicio"] == "2026-01-01"
        assert captured_params["data_fim"] == "2026-01-31"


# ─── is_complete nos retornos das listagens ───────────────────────

class TestListingsReturnIsComplete:
    """Valida que todas as listagens retornam is_complete, total_results, next_page."""

    def _mock_response_with_items(self, items, itens_totais=None):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        data = {"itens": items}
        if itens_totais is not None:
            data["itens_totais"] = itens_totais
        mock_resp.json.return_value = data
        return mock_resp

    @pytest.mark.asyncio
    async def test_list_sales_has_is_complete(self):
        agent = _make_agent()
        cred = _make_cred()

        mock_client = AsyncMock()
        mock_client.get.return_value = self._mock_response_with_items(
            [{"id": "s1", "valorTotal": 100, "status": "APPROVED"}],
            itens_totais=1,
        )

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            result = await agent.execute_action("list_sales", {}, cred)

        assert result.success is True
        assert "is_complete" in result.data
        assert "total_results" in result.data
        assert "next_page" in result.data

    @pytest.mark.asyncio
    async def test_list_customers_has_is_complete(self):
        agent = _make_agent()
        cred = _make_cred()

        mock_client = AsyncMock()
        mock_client.get.return_value = self._mock_response_with_items(
            [{"id": "c1", "name": "João"}]
        )

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            result = await agent.execute_action("list_customers", {}, cred)

        assert "is_complete" in result.data

    @pytest.mark.asyncio
    async def test_list_receivables_has_is_complete(self):
        agent = _make_agent()
        cred = _make_cred()

        mock_client = AsyncMock()
        mock_client.get.return_value = self._mock_response_with_items(
            [{"id": "r1", "valor": 500}], itens_totais=1
        )

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            result = await agent.execute_action("list_receivables", {}, cred)

        assert "is_complete" in result.data
        assert result.data["is_complete"] is True


# ─── execute_action dispatch ─────────────────────────────────────

class TestExecuteAction:
    """Testa o dispatcher principal."""

    @pytest.mark.asyncio
    async def test_unknown_action_returns_error(self):
        agent = _make_agent()
        result = await agent.execute_action("nonexistent_action", {}, _make_cred())
        assert result.success is False
        assert "não suportada" in result.error

    @pytest.mark.asyncio
    async def test_get_financial_summary_dispatched_before_client(self):
        """get_financial_summary é roteado antes do bloco httpx.AsyncClient."""
        agent = _make_agent()
        cred = _make_cred()
        params = {"data_inicio": "2026-03-01", "data_fim": "2026-03-31"}

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.data = {"sales": {}, "receivables": {}, "payables": {}}

        with patch.object(agent, "_get_financial_summary", return_value=mock_result) as mock_gfs, \
             patch("httpx.AsyncClient") as MockClient:
            await agent.execute_action("get_financial_summary", params, cred)

        mock_gfs.assert_called_once()
        MockClient.assert_not_called()  # não deve abrir client externo

    @pytest.mark.asyncio
    async def test_create_sale_invalidates_cache(self):
        """create_sale bem-sucedido invalida o cache do workspace."""
        agent = _make_agent()
        cred = _make_cred()
        ws_id = "ws-inv-test"
        cache_key = (ws_id, "2026-03-01", "2026-03-31")
        agent._cache_set(cache_key, {"cached": True})

        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_resp.text = '{"id": "sale-123"}'
        mock_resp.json.return_value = {"id": "sale-123"}
        mock_resp.url = MagicMock()
        mock_resp.url.__str__ = lambda s: "https://api-v2.contaazul.com/v1/venda"

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp

        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)
            await agent.execute_action(
                "create_sale",
                {
                    "id_cliente": "cust-123",
                    "itens": [{"descricao": "X", "quantidade": 1, "valor": 100}],
                    "_workspace_id": ws_id,
                },
                cred,
            )

        assert agent._cache_get(cache_key) is None, "Cache deve ser invalidado após create"


# ─── _persist_refreshed_credentials ─────────────────────────────

class TestPersistRefreshedCredentials:
    """Token renovado deve ser salvo no DB via _persist_refreshed_credentials."""

    @pytest.mark.asyncio
    async def test_persist_writes_to_db(self):
        """Credencial renovada é criptografada e gravada na linha existente do DB."""
        agent = _make_agent()
        new_creds = {"api_key": json.dumps({"access_token": "new-tok", "refresh_token": "new-rt", "expires_at": "2099-01-01"})}

        mock_cred_row = MagicMock()
        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = mock_cred_row

        with patch("app.db.session.SessionLocal", return_value=mock_session), \
             patch("app.core.encryption.encryption_service") as mock_enc, \
             patch("app.models.api_credential.APICredential"):
            mock_enc.encrypt.return_value = "encrypted-blob"
            await agent._persist_refreshed_credentials("ws-123", new_creds)

        mock_enc.encrypt.assert_called_once_with(new_creds["api_key"])
        assert mock_cred_row.encrypted_token == "encrypted-blob"
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_persist_skips_when_no_api_key(self):
        """Sem api_key nos novos creds, não toca o DB."""
        agent = _make_agent()
        with patch("app.db.session.SessionLocal") as mock_sl:
            await agent._persist_refreshed_credentials("ws-123", {})
        mock_sl.assert_not_called()

    @pytest.mark.asyncio
    async def test_persist_called_after_refresh_in_execute_action(self):
        """execute_action chama _persist_refreshed_credentials quando o token renova."""
        agent = _make_agent()
        # Credencial expirada
        expired_cred = _make_cred(expires_at=(datetime.now() - timedelta(hours=1)).isoformat())

        new_creds = {"api_key": json.dumps({"access_token": "refreshed", "refresh_token": "rt", "expires_at": "2099-01-01"})}

        with patch.object(agent, "refresh_credentials", return_value=new_creds) as mock_refresh, \
             patch.object(agent, "_persist_refreshed_credentials") as mock_persist, \
             patch.object(agent, "_get_financial_summary", new_callable=AsyncMock) as mock_gfs:
            mock_gfs.return_value = MagicMock(success=True, data={})
            await agent.execute_action(
                "get_financial_summary",
                {"_workspace_id": "ws-abc"},
                expired_cred,
            )

        mock_refresh.assert_called_once()
        mock_persist.assert_called_once_with("ws-abc", new_creds)
