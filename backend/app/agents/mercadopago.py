"""
MercadoPago Agent - Integração com API do MercadoPago

Documentação oficial: https://www.mercadopago.com.br/developers/pt/reference

Suporta autenticação via OAuth 2.0 (Authorization Code) quando
MERCADOPAGO_CLIENT_ID está configurado, ou via Access Token direto (api_key).
"""

import asyncio
import heapq
import httpx
import json
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta, date as date_class, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from .base import BaseAgent, AgentResponse

logger = logging.getLogger(__name__)

# MercadoPago OAuth2 token endpoint (same for sandbox and production)
MERCADOPAGO_TOKEN_URL = "https://api.mercadopago.com/oauth/token"


class MercadoPagoAgent(BaseAgent):
    """
    Agent especializado na API do MercadoPago.

    Suporta operações de:
    - Consulta de saldo
    - Histórico de vendas e pagamentos
    - Métricas consolidadas de período (get_period_metrics)
    - Maquininhas Point
    - QR Code de pagamento
    - Listar clientes
    - Reembolsos
    """

    name = "mercadopago"
    display_name = "Mercado Pago"
    description = "Pagamentos, maquininhas Point, QR Code, clientes e reembolsos"
    version = "1.2.0"
    category = "payment"
    docs_url = "https://www.mercadopago.com.br/developers/pt/reference"

    BASE_URL = "https://api.mercadopago.com"

    @property
    def auth_type(self) -> str:
        from app.core.config import settings
        if getattr(settings, "MERCADOPAGO_CLIENT_ID", None):
            return "oauth"
        return "api_key"

    @property
    def instructions(self) -> str:
        if self.auth_type == "oauth":
            return (
                "Clique em 'Conectar' para autorizar o acesso via Mercado Pago. "
                "Você será redirecionado para a página de autorização."
            )
        return (
            "Acesse mercadopago.com.br → Seu negócio → Configurações → Credenciais "
            "e copie o Access Token de produção."
        )

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # In-memory cache for get_period_metrics results.
        # key: (workspace_id, begin_date, end_date, status)
        # value: (result_dict, expires_at_monotonic)
        self._metrics_cache: dict = {}

    # -------------------------------------------------------------------------
    # Cache helpers
    # -------------------------------------------------------------------------

    def _cache_get(self, key: tuple) -> Optional[dict]:
        entry = self._metrics_cache.get(key)
        if entry and time.monotonic() < entry[1]:
            return entry[0]
        if entry:
            del self._metrics_cache[key]
        return None

    def _cache_set(self, key: tuple, data: dict, ttl: float = 300.0):
        MAX_SIZE = 200
        if len(self._metrics_cache) >= MAX_SIZE:
            oldest = min(self._metrics_cache, key=lambda k: self._metrics_cache[k][1])
            del self._metrics_cache[oldest]
        self._metrics_cache[key] = (data, time.monotonic() + ttl)

    def _invalidate_cache(self, workspace_id: Any):
        keys = [k for k in self._metrics_cache if k[0] == workspace_id]
        for k in keys:
            del self._metrics_cache[k]

    def _format_mp_datetime(self, dt: datetime) -> str:
        """
        Mercado Pago search is sensitive to datetime serialization.
        Keep a stable wire format in UTC with milliseconds.
        """
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    @staticmethod
    def _has_http_error_warning(warnings: List[str]) -> bool:
        return any(w.startswith("Erro HTTP ") for w in warnings)

    # -------------------------------------------------------------------------
    # OAuth helpers
    # -------------------------------------------------------------------------

    def _parse_token_data(self, credentials: Dict[str, str]) -> Optional[Dict]:
        """Parse OAuth token JSON stored in api_key field."""
        raw = credentials.get("api_key", "")
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and "access_token" in data:
                return data
        except (json.JSONDecodeError, TypeError):
            pass
        return None

    def _resolve_access_token(self, credentials: Dict[str, str]) -> str:
        """Resolve access token from OAuth JSON or plain api_key."""
        token_data = self._parse_token_data(credentials)
        if token_data:
            return token_data["access_token"]
        return credentials.get("api_key") or credentials.get("access_token", "")

    def is_token_expired(self, credentials: Dict[str, str]) -> bool:
        token_data = self._parse_token_data(credentials)
        if not token_data:
            return False  # Plain API key — expiry not applicable
        expires_at_str = token_data.get("expires_at")
        if not expires_at_str:
            return True
        try:
            expires_at = datetime.fromisoformat(expires_at_str)
            return datetime.utcnow() >= expires_at - timedelta(minutes=5)
        except ValueError:
            return True

    async def refresh_credentials(self, credentials: Dict[str, str]) -> Optional[Dict]:
        """Refresh MercadoPago OAuth token. Returns updated credentials dict or None on failure."""
        from app.core.config import settings
        token_data = self._parse_token_data(credentials)
        if not token_data:
            return None

        refresh_token = token_data.get("refresh_token")
        if not refresh_token:
            return None

        logger.info(f"[MercadoPago/Agent] Token refresh → POST {MERCADOPAGO_TOKEN_URL}")
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    MERCADOPAGO_TOKEN_URL,
                    json={
                        "grant_type": "refresh_token",
                        "client_id": settings.MERCADOPAGO_CLIENT_ID,
                        "client_secret": settings.MERCADOPAGO_CLIENT_SECRET,
                        "refresh_token": refresh_token,
                    },
                )
                logger.info(
                    f"[MercadoPago/Agent] Token refresh ← status={response.status_code} | "
                    f"body={response.text[:300]}"
                )
                if response.status_code != 200:
                    return None
                new_tokens = response.json()

            token_data["access_token"] = new_tokens["access_token"]
            token_data["expires_at"] = (
                datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 21600))
            ).isoformat()
            if new_tokens.get("refresh_token"):
                token_data["refresh_token"] = new_tokens["refresh_token"]

            return {"api_key": json.dumps(token_data)}
        except Exception as e:
            logger.error(f"[MercadoPago/Agent] Token refresh exception: {e}", exc_info=True)
            return None

    # -------------------------------------------------------------------------
    # Capabilities
    # -------------------------------------------------------------------------

    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente MercadoPago"""
        return {
            "actions": {
                "get_balance": {
                    "category": "read",
                    "description": "Retorna saldo disponível na conta",
                    "parameters": {},
                    "returns": "Saldo disponível e total",
                    "examples": [
                        "Qual meu saldo no MercadoPago?",
                        "Quanto tenho disponível no MP?",
                        "Saldo Mercado Pago"
                    ]
                },
                "get_period_metrics": {
                    "category": "read",
                    "description": (
                        "Métricas consolidadas de um período (faturamento total, líquido, taxas, "
                        "top pagamentos, top clientes, breakdown por tipo/método, breakdown diário). "
                        "Agrega TODOS os pagamentos do período internamente — uma única chamada retorna "
                        "dados completos. Use para perguntas sobre totais, rankings e breakdowns. "
                        "Para listar pagamentos individuais, use list_payments."
                    ),
                    "parameters": {
                        "begin_date": "Data início YYYY-MM-DD (obrigatório)",
                        "end_date": "Data fim YYYY-MM-DD (obrigatório)",
                        "status": "approved | pending | rejected | refunded (default: approved — retorna APENAS transações aprovadas)"
                    },
                    "returns": "gross_amount, net_amount, fees_amount, average_ticket, daily_breakdown, top_payments, top_payers, breakdown_by_type, breakdown_by_method",
                    "examples": [
                        "Quanto faturei esse mês?",
                        "Qual meu faturamento líquido em março?",
                        "Quais os 5 maiores pagamentos recebidos?",
                        "Quem são meus maiores clientes?",
                        "Quanto veio de PIX vs cartão?"
                    ]
                },
                "list_payments": {
                    "category": "read",
                    "description": (
                        "Lista pagamentos individuais com detalhes completos. "
                        "Use para consultar registros específicos, filtrar por status/período, "
                        "ou paginar resultados. Ordenação interna fixa por date_created desc "
                        "(mais recentes primeiro). Para totais, rankings e métricas de período, "
                        "use get_period_metrics."
                    ),
                    "parameters": {
                        "status": "approved | pending | rejected | refunded (opcional)",
                        "begin_date": "Data início YYYY-MM-DD (opcional)",
                        "end_date": "Data fim YYYY-MM-DD (opcional)",
                        "limit": "Limite de resultados (default: 10)",
                        "offset": "Offset para paginação (default: 0)",
                        "external_reference": "Filtrar por referência externa (opcional)"
                    },
                    "returns": "Lista de pagamentos com schema enriquecido, is_complete, next_offset",
                    "examples": [
                        "Liste os pagamentos de hoje",
                        "Pagamentos aprovados desta semana",
                        "Mostre as vendas do MercadoPago"
                    ]
                },
                "get_payment": {
                    "category": "read",
                    "description": "Busca detalhes completos de um pagamento específico",
                    "parameters": {
                        "payment_id": "ID do pagamento (obrigatório)",
                        "include_raw": "true para incluir JSON completo da API (opcional, default: false)"
                    },
                    "returns": "Dados completos do pagamento com refunds, fee_details, point_of_interaction",
                    "examples": [
                        "Detalhes do pagamento 12345",
                        "Mostre o pagamento XYZ",
                        "Por que o pagamento 99999 foi recusado?"
                    ]
                },
                "list_point_devices": {
                    "category": "read",
                    "description": "Lista maquininhas Point vinculadas",
                    "parameters": {},
                    "returns": "Lista de dispositivos Point",
                    "examples": [
                        "Quais maquininhas Point tenho?",
                        "Liste meus dispositivos",
                        "Maquininhas vinculadas"
                    ]
                },
                "get_point_sales": {
                    "category": "read",
                    "description": "Lista vendas realizadas via maquininha Point",
                    "parameters": {
                        "begin_date": "Data início YYYY-MM-DD",
                        "end_date": "Data fim YYYY-MM-DD",
                        "device_id": "ID do dispositivo (opcional)"
                    },
                    "returns": "Vendas da maquininha Point. Nota: best-effort — em volumes altos, retorna warning se dados são parciais",
                    "examples": [
                        "Vendas na maquininha hoje",
                        "Quanto vendi no Point esta semana?",
                        "Faturamento da maquininha"
                    ]
                },
                "create_point_payment": {
                    "category": "create",
                    "description": "Envia cobrança para maquininha Point. O terminal exibe o valor e aguarda pagamento do cliente.",
                    "parameters": {
                        "device_id": "ID da maquininha (obrigatório — use list_point_devices para obter)",
                        "amount": "Valor em reais (ex: 15.50). Obrigatório",
                        "description": "Descrição da cobrança (opcional)",
                        "external_reference": "Referência externa, ex: número do pedido (opcional)",
                    },
                    "returns": "ID da order e status (created = aguardando envio ao terminal)",
                    "examples": [
                        "Cobrar R$50 na maquininha",
                        "Passar R$120 no Point",
                        "Enviar cobrança de R$35 para a maquininha",
                    ]
                },
                "get_payment_intent": {
                    "category": "read",
                    "description": "Consulta status de uma cobrança enviada para a maquininha Point",
                    "parameters": {
                        "payment_intent_id": "ID da order/cobrança (obrigatório)",
                    },
                    "returns": "Estado: created (aguardando), at_terminal (no terminal), processed (pago), canceled, expired, failed",
                    "examples": [
                        "Status do pagamento na maquininha",
                        "O cliente já pagou?",
                    ]
                },
                "cancel_payment_intent": {
                    "category": "modify",
                    "description": "Cancela cobrança pendente na maquininha Point (só funciona se status = created)",
                    "parameters": {
                        "payment_intent_id": "ID da order/cobrança (obrigatório)",
                    },
                    "returns": "Confirmação do cancelamento",
                    "examples": [
                        "Cancelar cobrança na maquininha",
                        "Desistir do pagamento no Point",
                    ]
                },
                "change_device_mode": {
                    "category": "modify",
                    "description": "Altera modo da maquininha Point: PDV (integrado, recebe cobranças via API) ou STANDALONE (independente)",
                    "parameters": {
                        "device_id": "ID da maquininha (obrigatório)",
                        "mode": "PDV ou STANDALONE (obrigatório)",
                    },
                    "returns": "Confirmação da mudança. Nota: dispositivo precisa ser reiniciado após.",
                    "examples": [
                        "Colocar maquininha em modo integrado",
                        "Mudar Point para modo PDV",
                    ]
                },
                "create_qr_code": {
                    "category": "create",
                    "description": "Cria um QR Code para pagamento",
                    "parameters": {
                        "amount": "Valor do pagamento (obrigatório)",
                        "description": "Descrição do pagamento",
                        "external_reference": "Referência externa (opcional)"
                    },
                    "returns": "QR Code e link de pagamento",
                    "examples": [
                        "Crie um QR Code de R$50",
                        "Gere QR para pagamento de R$100",
                        "QR Code para venda de R$75"
                    ]
                },
                "list_customers": {
                    "category": "read",
                    "description": "Lista clientes cadastrados",
                    "parameters": {
                        "email": "Filtrar por e-mail (opcional)",
                        "limit": "Limite de resultados (default: 10)",
                        "offset": "Offset para paginação (default: 0)"
                    },
                    "returns": "Lista de clientes",
                    "examples": [
                        "Liste meus clientes do MercadoPago",
                        "Busque cliente joao@email.com"
                    ]
                },
                "create_payment_link": {
                    "category": "create",
                    "description": "Cria link de pagamento (checkout)",
                    "parameters": {
                        "title": "Título do produto/serviço",
                        "amount": "Valor do pagamento",
                        "description": "Descrição (opcional)"
                    },
                    "returns": "Link de pagamento",
                    "examples": [
                        "Crie link de pagamento de R$200",
                        "Gere checkout para serviço X"
                    ]
                },
                "get_daily_summary": {
                    "category": "read",
                    "description": (
                        "Resumo de vendas do dia (best-effort). "
                        "Para dias com mais de 100 vendas, o total pode ser parcial — "
                        "use get_period_metrics para dados completos."
                    ),
                    "parameters": {
                        "date": "Data YYYY-MM-DD (default: hoje)"
                    },
                    "returns": "Total de vendas, quantidade, ticket médio",
                    "examples": [
                        "Resumo de vendas de hoje",
                        "Como foram as vendas ontem?",
                        "Faturamento do dia"
                    ]
                },
                "create_refund": {
                    "category": "modify",
                    "description": "Reembolsa um pagamento (total ou parcial)",
                    "parameters": {
                        "payment_id": "ID do pagamento (obrigatório)",
                        "amount": "Valor do reembolso — opcional para reembolso total"
                    },
                    "returns": "Status do reembolso",
                    "examples": [
                        "Reembolsa o pagamento 12345",
                        "Estorna R$50 do pagamento 67890",
                        "Devolve pagamento 11111"
                    ]
                },
                "get_account_info": {
                    "category": "read",
                    "description": "Retorna informações da conta MercadoPago",
                    "parameters": {},
                    "returns": "Dados cadastrais da conta",
                    "examples": [
                        "Dados da minha conta MercadoPago",
                        "Informações da minha conta MP"
                    ]
                }
            },
            "features": [
                "Consulta de saldo",
                "Histórico de pagamentos",
                "Métricas consolidadas de período com paginação automática",
                "Maquininhas Point",
                "QR Code dinâmico",
                "Links de pagamento",
                "Listar clientes",
                "Reembolsos",
                "Informações da conta"
            ]
        }

    # -------------------------------------------------------------------------
    # Action dispatcher
    # -------------------------------------------------------------------------

    async def execute_action(self, action: str, params: Dict[str, Any], credentials: Dict[str, str]) -> AgentResponse:
        """Executa uma ação do agente MercadoPago"""
        logger.info(f"[{self.name}] Executing action: {action}")
        logger.info(f"[{self.name}] Params: {params}")

        access_token = self._resolve_access_token(credentials)

        if not access_token:
            return AgentResponse(
                success=False,
                error="Access Token do MercadoPago não encontrado. Configure em Credenciais.",
                agent_name=self.name
            )

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        # get_period_metrics manages its own per-request clients (dynamic timeout budget).
        # Must be dispatched BEFORE the outer AsyncClient(timeout=30s) context.
        if action == "get_period_metrics":
            try:
                return await self._get_period_metrics(headers, params)
            except Exception as e:
                logger.error(f"[{self.name}] get_period_metrics exception: {e}", exc_info=True)
                return AgentResponse(
                    success=False,
                    error=f"Erro ao calcular métricas: {str(e)}",
                    agent_name=self.name
                )

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if action == "get_balance":
                    result = await self._get_balance(client, headers)
                elif action == "list_payments":
                    result = await self._list_payments(client, headers, params)
                elif action == "get_payment":
                    result = await self._get_payment(client, headers, params)
                elif action == "list_point_devices":
                    result = await self._list_point_devices(client, headers)
                elif action == "get_point_sales":
                    result = await self._get_point_sales(client, headers, params)
                elif action == "create_point_payment":
                    result = await self._create_point_payment(client, headers, params)
                elif action == "get_payment_intent":
                    result = await self._get_payment_intent(client, headers, params)
                elif action == "cancel_payment_intent":
                    result = await self._cancel_payment_intent(client, headers, params)
                elif action == "change_device_mode":
                    result = await self._change_device_mode(client, headers, params)
                elif action == "create_qr_code":
                    result = await self._create_qr_code(client, headers, params)
                elif action == "list_customers":
                    result = await self._list_customers(client, headers, params)
                elif action == "create_payment_link":
                    result = await self._create_payment_link(client, headers, params)
                elif action == "get_daily_summary":
                    result = await self._get_daily_summary(client, headers, params)
                elif action == "create_refund":
                    result = await self._create_refund(client, headers, params)
                elif action == "get_account_info":
                    result = await self._get_account_info(client, headers)
                else:
                    return AgentResponse(
                        success=False,
                        data=None,
                        error=f"Ação '{action}' não suportada",
                        agent_name=self.name
                    )

                # Invalidate metrics cache after mutating actions
                workspace_id = params.get("_workspace_id")
                action_category = self.get_capabilities()["actions"].get(action, {}).get("category")
                if workspace_id and action_category == "modify":
                    self._invalidate_cache(workspace_id)

                return result

        except httpx.HTTPStatusError as e:
            logger.error(
                f"[{self.name}] HTTP error ← status={e.response.status_code} | "
                f"url={e.request.url} | body={e.response.text[:500]}"
            )
            error_msg = f"Erro HTTP {e.response.status_code}"
            try:
                error_data = e.response.json()
                error_msg += f": {error_data.get('message', str(error_data))}"
            except Exception:
                error_msg += f": {e.response.text}"
            return AgentResponse(
                success=False,
                data=None,
                error=error_msg,
                agent_name=self.name,
                metadata={"status_code": e.response.status_code}
            )

        except httpx.TimeoutException:
            logger.error(f"[{self.name}] Timeout error")
            return AgentResponse(
                success=False,
                error="Timeout ao conectar com a API do MercadoPago. Tente novamente.",
                agent_name=self.name
            )

        except Exception as e:
            logger.error(f"[{self.name}] Exception: {str(e)}", exc_info=True)
            return AgentResponse(
                success=False,
                data=None,
                error=f"Erro: {str(e)}",
                agent_name=self.name
            )

    # -------------------------------------------------------------------------
    # Payer name extraction helper
    # -------------------------------------------------------------------------

    def _extract_payer_name(self, p: dict) -> Optional[str]:
        """Extract payer name from payment data. Returns None if not available."""
        payment_type = p.get("payment_type_id", "")
        payment_method = p.get("payment_method_id", "")

        # PIX: long_name from bank_info
        if payment_type == "account_money" or payment_method == "pix":
            poi = p.get("point_of_interaction") or {}
            td = poi.get("transaction_data") or {}
            bi = td.get("bank_info") or {}
            payer_info = bi.get("payer") or {}
            n = payer_info.get("long_name")
            if n:
                return n

        # Card: cardholder name
        card = p.get("card") or {}
        n = (card.get("cardholder") or {}).get("name")
        if n:
            return n

        # Others: additional_info.payer first/last name
        ai = p.get("additional_info") or {}
        ai_payer = ai.get("payer") or {}
        first = ai_payer.get("first_name", "")
        last = ai_payer.get("last_name", "")
        if first or last:
            if first and last:
                return f"{first} {last}"
            return first or last

        return None

    # -------------------------------------------------------------------------
    # Pagination engine (for get_period_metrics)
    # -------------------------------------------------------------------------

    async def _paginate_all(
        self,
        headers: Dict,
        query_params: Dict,
        max_pages: int = 50,
        max_seconds: float = 10.0,
    ) -> tuple:
        """
        Iterate all pages from MP payments search.

        Returns:
            (results: list, is_complete: bool, warnings: list[str], api_total: int, pages_fetched: int)
        """
        results: List[dict] = []
        warnings: List[str] = []
        budget_start = time.monotonic()
        offset = int(query_params.get("offset", 0))
        limit = int(query_params.get("limit", 100))
        api_total = 0
        pages_fetched = 0
        url = f"{self.BASE_URL}/v1/payments/search"

        async with httpx.AsyncClient() as client:
            for page in range(max_pages):
                elapsed = time.monotonic() - budget_start
                budget_remaining = max_seconds - elapsed

                if budget_remaining <= 0:
                    warnings.append(
                        f"Resultado parcial: timeout de {int(max_seconds)}s atingido após {page} páginas."
                    )
                    return results, False, warnings, api_total, pages_fetched

                q = {**query_params, "offset": offset}
                per_req_timeout = min(5.0, budget_remaining)

                try:
                    response = await client.get(url, headers=headers, params=q, timeout=per_req_timeout)
                except Exception as exc:
                    # Retry once with remaining budget
                    budget_rem2 = max_seconds - (time.monotonic() - budget_start)
                    if budget_rem2 > 0.5:
                        await asyncio.sleep(min(1.0, max(0.0, budget_rem2 - 0.1)))
                        try:
                            response = await client.get(
                                url, headers=headers, params=q, timeout=min(5.0, budget_rem2)
                            )
                        except Exception:
                            warnings.append(f"Falha na página {page + 1}: {exc}. Retornando parcial.")
                            return results, False, warnings, api_total, pages_fetched
                    else:
                        warnings.append(f"Timeout na página {page + 1}. Retornando parcial.")
                        return results, False, warnings, api_total, pages_fetched

                if response.status_code != 200:
                    warnings.append(f"Erro HTTP {response.status_code} na página {page + 1}.")
                    return results, False, warnings, api_total, pages_fetched

                data = response.json()
                page_results = data.get("results", [])
                api_total = data.get("paging", {}).get("total", api_total)
                pages_fetched += 1
                results.extend(page_results)

                if len(results) >= 5000:
                    warnings.append(
                        "Resultado parcial: limite de 5.000 registros atingido. Use um período menor."
                    )
                    return results, False, warnings, api_total, pages_fetched

                if not page_results or len(results) >= api_total:
                    return results, True, warnings, api_total, pages_fetched

                offset += limit

        warnings.append(f"Resultado parcial: limite de {max_pages} páginas atingido.")
        return results, False, warnings, api_total, pages_fetched

    # -------------------------------------------------------------------------
    # get_period_metrics (aggregation engine)
    # -------------------------------------------------------------------------

    async def _get_period_metrics(self, headers: Dict, params: Dict) -> AgentResponse:
        """Aggregate metrics for a date range. Paginates internally."""
        tz_str = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_str)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")

        workspace_id = params.get("_workspace_id")
        begin_date = params.get("begin_date")
        end_date = params.get("end_date")
        status = params.get("status", "approved")

        if not begin_date or not end_date:
            return AgentResponse(
                success=False,
                error="begin_date e end_date são obrigatórios",
                agent_name=self.name
            )

        _valid_statuses = {"approved", "pending", "rejected", "refunded"}
        if status not in _valid_statuses:
            return AgentResponse(
                success=False,
                error=f"Status inválido: '{status}'. Use: approved, pending, rejected ou refunded",
                agent_name=self.name
            )

        # Cache lookup
        cache_key = (workspace_id, begin_date, end_date, status)
        cached = self._cache_get(cache_key)
        if cached is not None:
            logger.info(f"[{self.name}] Cache hit for {cache_key}")
            return AgentResponse(success=True, data=cached, agent_name=self.name)

        # Build timezone-aware date range
        begin_dt = datetime.fromisoformat(begin_date)
        end_dt = datetime.fromisoformat(end_date)
        begin_tz = datetime(begin_dt.year, begin_dt.month, begin_dt.day, 0, 0, 0, tzinfo=tz)
        end_tz = datetime(end_dt.year, end_dt.month, end_dt.day, 23, 59, 59, tzinfo=tz)

        query_params = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "begin_date": self._format_mp_datetime(begin_tz),
            "end_date": self._format_mp_datetime(end_tz),
            "status": status,
            "limit": 50,
        }

        all_results, is_complete, warnings, api_total, pages_fetched = await self._paginate_all(headers, query_params)

        # Aggregation
        gross_amount = 0.0
        net_amount = 0.0
        fees_amount = 0.0
        net_null_count = 0
        fees_missing_count = 0
        daily: Dict[str, float] = defaultdict(float)
        by_type: Dict[str, int] = defaultdict(int)
        by_method: Dict[str, int] = defaultdict(int)
        payers: Dict[Any, dict] = {}
        top_heap: List = []
        ungrouped = 0

        for p in all_results:
            ta = float(p.get("transaction_amount") or 0)
            gross_amount += ta

            net_val = (p.get("transaction_details") or {}).get("net_received_amount")
            if net_val is not None:
                net_amount += float(net_val)
            else:
                net_null_count += 1

            fd = p.get("fee_details")
            if fd is None:
                fees_missing_count += 1
            else:
                fees_amount += sum(float(f.get("amount") or 0) for f in fd)

            # daily_breakdown: convert date_created to workspace timezone
            dc = p.get("date_created", "")
            if dc:
                try:
                    dt = datetime.fromisoformat(dc.replace("Z", "+00:00"))
                    local_date = dt.astimezone(tz).strftime("%Y-%m-%d")
                except Exception:
                    local_date = dc[:10]
                daily[local_date] += ta

            by_type[p.get("payment_type_id") or "unknown"] += 1
            by_method[p.get("payment_method_id") or "unknown"] += 1

            # top_payers grouping by payer.id, fallback payer.email
            payer = p.get("payer") or {}
            pid = payer.get("id")
            pemail = payer.get("email")
            gkey = pid if pid is not None else (pemail if pemail else None)
            pname = self._extract_payer_name(p)

            if gkey is not None:
                if gkey not in payers:
                    payers[gkey] = {
                        "payer_id": pid,
                        "payer_email": pemail,
                        "payer_name": pname,
                        "total_transaction_amount": 0.0,
                        "payment_count": 0,
                    }
                else:
                    if pname is not None:
                        payers[gkey]["payer_name"] = pname
                    if not payers[gkey]["payer_email"] and pemail:
                        payers[gkey]["payer_email"] = pemail
                payers[gkey]["total_transaction_amount"] += ta
                payers[gkey]["payment_count"] += 1
            else:
                ungrouped += 1

            # top_payments heap — (amount, tie_breaker, entry)
            heapq.heappush(top_heap, (ta, len(top_heap), {
                "id": p.get("id"),
                "transaction_amount": ta,
                "net_received_amount": (p.get("transaction_details") or {}).get("net_received_amount"),
                "date_created": p.get("date_created"),
                "description": p.get("description", ""),
                "payer_email": payer.get("email"),
                "payer_name": pname,
                "payment_type_id": p.get("payment_type_id"),
                "operation_type": p.get("operation_type"),
                "money_release_date": p.get("money_release_date"),
            }))

        fetched_count = len(all_results)
        total_results = api_total if api_total > 0 else fetched_count
        top_payments = [
            entry
            for _, _, entry in heapq.nlargest(10, top_heap, key=lambda x: x[0])
        ]
        top_payers = sorted(
            payers.values(),
            key=lambda x: x["total_transaction_amount"],
            reverse=True
        )[:5]

        if fetched_count > 0 and net_null_count > fetched_count * 0.1:
            warnings.append(
                f"{net_null_count} pagamentos sem net_received_amount. net_amount pode ser parcial."
            )

        if fees_missing_count > 0:
            warnings.append(
                f"{fees_missing_count} pagamentos sem fee_details. fees_amount pode estar subestimado."
            )

        # daily_breakdown: fill zeros for every day in range
        begin_d = date_class.fromisoformat(begin_date)
        end_d = date_class.fromisoformat(end_date)
        daily_out: Dict[str, float] = {}
        cur = begin_d
        while cur <= end_d:
            ds = cur.strftime("%Y-%m-%d")
            daily_out[ds] = round(daily.get(ds, 0.0), 2)
            cur += timedelta(days=1)

        result_data = {
            "period": {"begin": begin_date, "end": end_date},
            "status_filter": status,
            "is_complete": is_complete,
            "pages_fetched": pages_fetched,
            "total_results": total_results,
            "warnings": warnings,
            "gross_amount": round(gross_amount, 2),
            "net_amount": round(net_amount, 2),
            "fees_amount": round(fees_amount, 2),
            "average_ticket": round(gross_amount / fetched_count, 2) if fetched_count > 0 else None,
            "daily_breakdown": daily_out,
            "top_payments": top_payments,
            "top_payers": top_payers,
            "top_payers_ungrouped_count": ungrouped,
            "breakdown_by_type": dict(by_type),
            "breakdown_by_method": dict(by_method),
        }

        # If the first page already failed with HTTP error, do not mask this
        # as a successful "zero sales" response.
        if pages_fetched == 0 and self._has_http_error_warning(warnings):
            first_http_warning = next((w for w in warnings if w.startswith("Erro HTTP ")), warnings[0])
            return AgentResponse(
                success=False,
                data=result_data,
                error=f"Falha ao consultar pagamentos no MercadoPago: {first_http_warning}",
                agent_name=self.name,
                metadata={"pages_fetched": pages_fetched, "has_partial_data": True},
            )

        if workspace_id is not None:
            cache_ttl = 300.0 if is_complete else 30.0
            self._cache_set(cache_key, result_data, ttl=cache_ttl)

        return AgentResponse(success=True, data=result_data, agent_name=self.name)

    # -------------------------------------------------------------------------
    # Balance
    # -------------------------------------------------------------------------

    async def _get_balance(self, client: httpx.AsyncClient, headers: Dict) -> AgentResponse:
        """Consulta saldo da conta"""
        response = await client.get(
            f"{self.BASE_URL}/users/me",
            headers=headers,
        )

        if response.status_code != 200:
            return self._error_response(response)

        user_data = response.json()
        user_id = user_data.get("id")

        balance_response = await client.get(
            f"{self.BASE_URL}/users/{user_id}/mercadopago_account/balance",
            headers=headers,
        )

        if balance_response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao consultar saldo: HTTP {balance_response.status_code}",
                agent_name=self.name,
                metadata={"status_code": balance_response.status_code}
            )

        balance_data = balance_response.json()

        return AgentResponse(
            success=True,
            data={
                "available_balance": balance_data.get("available_balance", 0),
                "unavailable_balance": balance_data.get("unavailable_balance", 0),
                "total_amount": balance_data.get("total_amount", 0),
                "currency": "BRL"
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # List payments (enriched schema)
    # -------------------------------------------------------------------------

    async def _list_payments(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Lista pagamentos com schema enriquecido"""
        tz_str = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_str)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")

        today = datetime.now(tz).strftime("%Y-%m-%d")
        default_begin = (datetime.now(tz) - timedelta(days=30)).strftime("%Y-%m-%d")

        begin_date = params.get("begin_date") or default_begin
        end_date = params.get("end_date") or today

        begin_dt = datetime.fromisoformat(begin_date)
        end_dt = datetime.fromisoformat(end_date)
        begin_tz = datetime(begin_dt.year, begin_dt.month, begin_dt.day, 0, 0, 0, tzinfo=tz)
        end_tz = datetime(end_dt.year, end_dt.month, end_dt.day, 23, 59, 59, tzinfo=tz)

        limit = int(params.get("limit", 10))
        offset = int(params.get("offset", 0))

        query_params: Dict[str, Any] = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "limit": limit,
            "offset": offset,
            "begin_date": self._format_mp_datetime(begin_tz),
            "end_date": self._format_mp_datetime(end_tz),
        }

        if params.get("status"):
            query_params["status"] = params["status"]
        if params.get("external_reference"):
            query_params["external_reference"] = params["external_reference"]

        response = await client.get(
            f"{self.BASE_URL}/v1/payments/search",
            headers=headers,
            params=query_params,
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        payments = data.get("results", [])
        paging = data.get("paging", {})
        total_results = paging.get("total", len(payments))

        enriched = []
        for p in payments:
            fee_list = p.get("fee_details")
            fee_total = sum(float(f.get("amount") or 0) for f in fee_list) if fee_list is not None else None

            net_val = (p.get("transaction_details") or {}).get("net_received_amount")

            enriched.append({
                "id": p.get("id"),
                "date_created": p.get("date_created"),
                "status": p.get("status"),
                "status_detail": p.get("status_detail"),
                "transaction_amount": p.get("transaction_amount"),
                "net_received_amount": net_val,
                "fee_amount": fee_total,
                "description": p.get("description", ""),
                "payment_method_id": p.get("payment_method_id"),
                "payment_type_id": p.get("payment_type_id"),
                "installments": p.get("installments"),
                "money_release_date": p.get("money_release_date"),
                "external_reference": p.get("external_reference"),
                "operation_type": p.get("operation_type"),
                "payer_email": (p.get("payer") or {}).get("email"),
                "payer_name": self._extract_payer_name(p),
            })

        next_offset_val = offset + len(payments)
        is_complete = next_offset_val >= total_results

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "showing": len(payments),
                "offset": offset,
                "is_complete": is_complete,
                "next_offset": next_offset_val if not is_complete else None,
                "payments": enriched,
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Get payment (structured schema)
    # -------------------------------------------------------------------------

    async def _get_payment(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Busca detalhes de um pagamento com schema estruturado"""
        payment_id = params.get("payment_id") if isinstance(params, dict) else params
        if not payment_id:
            return AgentResponse(
                success=False,
                data=None,
                error="ID do pagamento é obrigatório",
                agent_name=self.name
            )

        response = await client.get(
            f"{self.BASE_URL}/v1/payments/{payment_id}",
            headers=headers,
        )

        if response.status_code != 200:
            return self._error_response(response)

        p = response.json()

        fee_list = p.get("fee_details")
        fee_total = sum(float(f.get("amount") or 0) for f in fee_list) if fee_list is not None else None

        structured: Dict[str, Any] = {
            "id": p.get("id"),
            "date_created": p.get("date_created"),
            "date_approved": p.get("date_approved"),
            "status": p.get("status"),
            "status_detail": p.get("status_detail"),
            "transaction_amount": p.get("transaction_amount"),
            "net_received_amount": (p.get("transaction_details") or {}).get("net_received_amount"),
            "fee_amount": fee_total,
            "description": p.get("description", ""),
            "payment_method_id": p.get("payment_method_id"),
            "payment_type_id": p.get("payment_type_id"),
            "installments": p.get("installments"),
            "money_release_date": p.get("money_release_date"),
            "external_reference": p.get("external_reference"),
            "operation_type": p.get("operation_type"),
            "payer_email": (p.get("payer") or {}).get("email"),
            "payer_name": self._extract_payer_name(p),
            # Extended fields for get_payment
            "refunds": p.get("refunds", []),
            "fee_details": fee_list,
            "point_of_interaction": p.get("point_of_interaction"),
            "acquirer_reconciliation": p.get("acquirer_reconciliation"),
        }

        # Optional raw payload for debugging
        if isinstance(params, dict) and params.get("include_raw"):
            structured["_raw"] = p

        return AgentResponse(
            success=True,
            data=structured,
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Point devices
    # -------------------------------------------------------------------------

    async def _list_point_devices(self, client: httpx.AsyncClient, headers: Dict) -> AgentResponse:
        """Lista dispositivos Point (nova API /terminals/v1)"""
        response = await client.get(
            f"{self.BASE_URL}/terminals/v1/list",
            headers=headers,
            params={"limit": 50, "offset": 0},
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        terminals = data.get("data", {}).get("terminals", data.get("devices", []))

        simplified = [
            {
                "id": t.get("id"),
                "pos_id": t.get("pos_id"),
                "store_id": t.get("store_id"),
                "external_pos_id": t.get("external_pos_id"),
                "operating_mode": t.get("operating_mode"),
            }
            for t in terminals
        ]

        return AgentResponse(
            success=True,
            data={
                "total": len(simplified),
                "devices": simplified
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Point sales
    # -------------------------------------------------------------------------

    async def _get_point_sales(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Vendas da maquininha Point (best-effort com warning se parcial)"""
        tz_str = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_str)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")

        today = datetime.now(tz).strftime("%Y-%m-%d")
        begin_str = params.get("begin_date", today)
        end_str = params.get("end_date", today)

        begin_dt = datetime.fromisoformat(begin_str)
        end_dt = datetime.fromisoformat(end_str)
        begin_tz = datetime(begin_dt.year, begin_dt.month, begin_dt.day, 0, 0, 0, tzinfo=tz)
        end_tz = datetime(end_dt.year, end_dt.month, end_dt.day, 23, 59, 59, tzinfo=tz)

        query_params: Dict[str, Any] = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "begin_date": self._format_mp_datetime(begin_tz),
            "end_date": self._format_mp_datetime(end_tz),
            "status": "approved",
            "limit": 50,
        }

        if params.get("device_id"):
            query_params["device_id"] = params["device_id"]

        response = await client.get(
            f"{self.BASE_URL}/v1/payments/search",
            headers=headers,
            params=query_params,
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        payments = data.get("results", [])
        paging_total = data.get("paging", {}).get("total", 0)

        # Filter to Point sales by operation_type
        point_payments = [
            p for p in payments
            if p.get("operation_type") == "pos_payment"
        ]

        total = sum(float(p.get("transaction_amount") or 0) for p in point_payments)

        warnings = []
        is_partial = paging_total > len(payments)
        if is_partial:
            warnings.append(
                f"Resultado parcial: {paging_total} pagamentos no período, apenas {len(payments)} buscados. "
                "Para totais completos, use get_period_metrics."
            )

        return AgentResponse(
            success=True,
            data={
                "period": f"{begin_str} a {end_str}",
                "total_sales": round(total, 2),
                "quantity": len(point_payments),
                "average_ticket": round(total / len(point_payments), 2) if point_payments else 0,
                "is_complete": not is_partial,
                "warnings": warnings,
                "sales": [
                    {
                        "id": p.get("id"),
                        "transaction_amount": p.get("transaction_amount"),
                        "payment_method_id": p.get("payment_method_id"),
                        "date_created": p.get("date_created"),
                        "payer_name": self._extract_payer_name(p),
                    }
                    for p in point_payments[:20]
                ],
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Point: create payment intent
    # -------------------------------------------------------------------------

    async def _create_point_payment(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Envia cobrança para maquininha Point (nova API /v1/orders)"""
        device_id = params.get("device_id")
        amount = params.get("amount")

        if not device_id:
            return AgentResponse(success=False, data=None, error="device_id é obrigatório. Use list_point_devices para obter o ID.", agent_name=self.name)
        if not amount:
            return AgentResponse(success=False, data=None, error="amount (valor) é obrigatório.", agent_name=self.name)

        try:
            amount_decimal = float(amount)
        except (ValueError, TypeError):
            return AgentResponse(success=False, data=None, error=f"Valor inválido: {amount}", agent_name=self.name)

        if amount_decimal <= 0:
            return AgentResponse(success=False, data=None, error="Valor deve ser maior que zero.", agent_name=self.name)

        # Nova API Orders: amount em reais como string com 2 decimais
        amount_str = f"{amount_decimal:.2f}"

        body: Dict[str, Any] = {
            "type": "point",
            "transactions": {
                "payments": [
                    {"amount": amount_str}
                ]
            },
            "config": {
                "point": {
                    "terminal_id": device_id,
                    "print_on_terminal": "no_ticket",
                },
            },
        }

        if params.get("description"):
            body["description"] = params["description"]
        if params.get("external_reference"):
            body["external_reference"] = params["external_reference"]

        # Idempotency key para evitar cobranças duplicadas
        import uuid
        idempotency_headers = {**headers, "X-Idempotency-Key": str(uuid.uuid4())}

        response = await client.post(
            f"{self.BASE_URL}/v1/orders",
            headers=idempotency_headers,
            json=body,
        )

        if response.status_code not in (200, 201):
            return self._error_response(response)

        data = response.json()
        return AgentResponse(
            success=True,
            data={
                "order_id": data.get("id"),
                "status": data.get("status"),
                "amount": f"R$ {amount_str}",
                "device_id": device_id,
                "message": "Cobrança enviada para a maquininha. Aguardando pagamento do cliente.",
            },
            error=None,
            agent_name=self.name,
        )

    # -------------------------------------------------------------------------
    # Point: get payment intent status
    # -------------------------------------------------------------------------

    async def _get_payment_intent(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Consulta status de cobrança na maquininha (nova API /v1/orders)"""
        order_id = params.get("payment_intent_id") or params.get("order_id")
        if not order_id:
            return AgentResponse(success=False, data=None, error="order_id (ou payment_intent_id) é obrigatório.", agent_name=self.name)

        response = await client.get(
            f"{self.BASE_URL}/v1/orders/{order_id}",
            headers=headers,
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        status = data.get("status", "unknown")
        status_detail = data.get("status_detail", "")
        status_labels = {
            "created": "Aguardando envio ao terminal",
            "at_terminal": "Aguardando pagamento no terminal",
            "processed": "Pagamento concluído",
            "canceled": "Cancelado",
            "expired": "Expirado",
            "failed": "Falha no processamento",
            "refunded": "Reembolsado",
        }

        result: Dict[str, Any] = {
            "order_id": data.get("id"),
            "status": status,
            "status_detail": status_detail,
            "status_description": status_labels.get(status, status),
            "external_reference": data.get("external_reference"),
        }

        # Extrair payment info das transactions
        transactions = data.get("transactions", {})
        payments = transactions.get("payments", [])
        if payments:
            p = payments[0]
            result["amount"] = p.get("amount")
            result["payment_id"] = p.get("id")

        return AgentResponse(success=True, data=result, error=None, agent_name=self.name)

    # -------------------------------------------------------------------------
    # Point: cancel payment intent
    # -------------------------------------------------------------------------

    async def _cancel_payment_intent(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Cancela cobrança pendente na maquininha (nova API POST /v1/orders/{id}/cancel)"""
        order_id = params.get("payment_intent_id") or params.get("order_id")

        if not order_id:
            return AgentResponse(success=False, data=None, error="order_id (ou payment_intent_id) é obrigatório.", agent_name=self.name)

        import uuid
        idempotency_headers = {**headers, "X-Idempotency-Key": str(uuid.uuid4())}

        response = await client.post(
            f"{self.BASE_URL}/v1/orders/{order_id}/cancel",
            headers=idempotency_headers,
        )

        if response.status_code not in (200, 201):
            return self._error_response(response)

        return AgentResponse(
            success=True,
            data={"order_id": order_id, "message": "Cobrança cancelada com sucesso."},
            error=None,
            agent_name=self.name,
        )

    # -------------------------------------------------------------------------
    # Point: change device operating mode
    # -------------------------------------------------------------------------

    async def _change_device_mode(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Altera modo de operação da maquininha (nova API PATCH /terminals/v1/setup)"""
        device_id = params.get("device_id")
        mode = (params.get("mode") or "").upper()

        if not device_id:
            return AgentResponse(success=False, data=None, error="device_id é obrigatório.", agent_name=self.name)
        if mode not in ("PDV", "STANDALONE"):
            return AgentResponse(success=False, data=None, error="mode deve ser PDV ou STANDALONE.", agent_name=self.name)

        response = await client.patch(
            f"{self.BASE_URL}/terminals/v1/setup",
            headers=headers,
            json={"terminals": [{"id": device_id, "operating_mode": mode}]},
        )

        if response.status_code != 200:
            return self._error_response(response)

        mode_labels = {"PDV": "integrado (recebe cobranças via API)", "STANDALONE": "independente"}
        return AgentResponse(
            success=True,
            data={
                "device_id": device_id,
                "operating_mode": mode,
                "message": f"Modo alterado para {mode} ({mode_labels[mode]}). Reinicie o dispositivo para aplicar.",
            },
            error=None,
            agent_name=self.name,
        )

    # -------------------------------------------------------------------------
    # QR Code
    # -------------------------------------------------------------------------

    async def _create_qr_code(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Cria QR Code para pagamento"""
        amount = params.get("amount")
        if not amount:
            return AgentResponse(
                success=False,
                data=None,
                error="Valor é obrigatório",
                agent_name=self.name
            )

        preference_payload = {
            "items": [
                {
                    "title": params.get("description", "Pagamento via QR"),
                    "quantity": 1,
                    "unit_price": float(amount)
                }
            ],
            "external_reference": params.get("external_reference", "")
        }

        response = await client.post(
            f"{self.BASE_URL}/checkout/preferences",
            headers=headers,
            json=preference_payload,
        )

        if response.status_code not in [200, 201]:
            return self._error_response(response)

        data = response.json()

        return AgentResponse(
            success=True,
            data={
                "id": data.get("id"),
                "init_point": data.get("init_point"),
                "sandbox_init_point": data.get("sandbox_init_point"),
                "amount": amount,
                "message": "QR/Link de pagamento criado com sucesso"
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Customers
    # -------------------------------------------------------------------------

    async def _list_customers(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Lista clientes"""
        limit = int(params.get("limit", 10))
        offset = int(params.get("offset", 0))
        query_params: Dict[str, Any] = {"limit": limit, "offset": offset}

        if params.get("email"):
            query_params["email"] = params["email"]

        response = await client.get(
            f"{self.BASE_URL}/v1/customers/search",
            headers=headers,
            params=query_params,
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        paging = data.get("paging", {})
        total = paging.get("total", 0)
        customers = data.get("results", [])
        next_offset = offset + len(customers)

        return AgentResponse(
            success=True,
            data={
                "total": total,
                "offset": offset,
                "next_offset": next_offset if next_offset < total else None,
                "customers": customers,
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Payment link
    # -------------------------------------------------------------------------

    async def _create_payment_link(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Cria link de pagamento"""
        title = params.get("title")
        amount = params.get("amount")

        if not title or not amount:
            return AgentResponse(
                success=False,
                data=None,
                error="Título e valor são obrigatórios",
                agent_name=self.name
            )

        payload = {
            "items": [
                {
                    "title": title,
                    "quantity": 1,
                    "unit_price": float(amount),
                    "description": params.get("description", "")
                }
            ]
        }

        response = await client.post(
            f"{self.BASE_URL}/checkout/preferences",
            headers=headers,
            json=payload,
        )

        if response.status_code not in [200, 201]:
            return self._error_response(response)

        data = response.json()

        return AgentResponse(
            success=True,
            data={
                "id": data.get("id"),
                "payment_link": data.get("init_point"),
                "title": title,
                "amount": amount
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Daily summary (best-effort with timezone fix)
    # -------------------------------------------------------------------------

    async def _get_daily_summary(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Resumo de vendas do dia (best-effort — warning se >100 vendas)"""
        tz_str = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_str)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")

        date = params.get("date", datetime.now(tz).strftime("%Y-%m-%d"))

        date_dt = datetime.fromisoformat(date)
        begin_tz = datetime(date_dt.year, date_dt.month, date_dt.day, 0, 0, 0, tzinfo=tz)
        end_tz = datetime(date_dt.year, date_dt.month, date_dt.day, 23, 59, 59, tzinfo=tz)

        query_params = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "begin_date": self._format_mp_datetime(begin_tz),
            "end_date": self._format_mp_datetime(end_tz),
            "status": "approved",
            "limit": 100
        }

        response = await client.get(
            f"{self.BASE_URL}/v1/payments/search",
            headers=headers,
            params=query_params,
        )

        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        payments = data.get("results", [])
        paging_total = data.get("paging", {}).get("total", 0)

        total = sum(float(p.get("transaction_amount") or 0) for p in payments)
        quantity = len(payments)

        by_method: Dict[str, Dict[str, Any]] = {}
        for p in payments:
            method = p.get("payment_method_id", "other")
            if method not in by_method:
                by_method[method] = {"count": 0, "total": 0}
            by_method[method]["count"] += 1
            by_method[method]["total"] += float(p.get("transaction_amount") or 0)

        warnings = []
        is_partial = paging_total > len(payments)
        if is_partial:
            warnings.append(
                f"Resultado parcial: {paging_total} pagamentos no dia, apenas {len(payments)} buscados. "
                "Para total correto, use get_period_metrics."
            )

        return AgentResponse(
            success=True,
            data={
                "date": date,
                "total_sales": round(total, 2),
                "quantity": quantity,
                "average_ticket": round(total / quantity, 2) if quantity > 0 else 0,
                "is_complete": not is_partial,
                "warnings": warnings,
                "by_payment_method": by_method
            },
            error=None,
            agent_name=self.name
        )

    # -------------------------------------------------------------------------
    # Refund
    # -------------------------------------------------------------------------

    async def _create_refund(self, client: httpx.AsyncClient, headers: Dict, params: Dict) -> AgentResponse:
        """Reembolsa um pagamento"""
        payment_id = params.get("payment_id")
        if not payment_id:
            return AgentResponse(
                success=False,
                error="Parâmetro 'payment_id' é obrigatório para create_refund",
                agent_name=self.name
            )

        url = f"{self.BASE_URL}/v1/payments/{payment_id}/refunds"
        payload: Dict[str, Any] = {}
        if params.get("amount"):
            payload["amount"] = float(params["amount"])

        import uuid
        refund_headers = {
            **headers,
            "X-Idempotency-Key": str(uuid.uuid4()),
            "X-Render-In-Process-Refunds": "true",
        }

        response = await client.post(url, headers=refund_headers, json=payload if payload else None)

        if response.status_code not in [200, 201]:
            return self._error_response(response)

        return AgentResponse(
            success=True,
            data=response.json(),
            agent_name=self.name,
            metadata={"action": "create_refund"}
        )

    # -------------------------------------------------------------------------
    # Account info
    # -------------------------------------------------------------------------

    async def _get_account_info(self, client: httpx.AsyncClient, headers: Dict) -> AgentResponse:
        """Retorna informações da conta"""
        response = await client.get(
            f"{self.BASE_URL}/users/me",
            headers=headers,
        )

        if response.status_code != 200:
            return self._error_response(response)

        return AgentResponse(
            success=True,
            data=response.json(),
            agent_name=self.name,
            metadata={"action": "get_account_info"}
        )

    # -------------------------------------------------------------------------
    # Error helper
    # -------------------------------------------------------------------------

    def _error_response(self, response: httpx.Response) -> AgentResponse:
        """Cria resposta de erro padrão"""
        try:
            error_data = response.json()
            error_msg = error_data.get("message", str(error_data))
        except Exception:
            error_msg = f"HTTP {response.status_code}"

        return AgentResponse(
            success=False,
            data=None,
            error=f"Erro MercadoPago: {error_msg}",
            agent_name=self.name,
            metadata={"status_code": response.status_code}
        )

    # -------------------------------------------------------------------------
    # Setup / validation
    # -------------------------------------------------------------------------

    def get_setup_message(self, link: str) -> str:
        if self.auth_type == "oauth":
            return (
                f"Para conectar o *Mercado Pago*, acesse o link abaixo e autorize o acesso:\n\n"
                f"🔗 {link}\n\n"
                f"_(Link seguro, válido por 30 min)_"
            )
        return (
            f"Para conectar o *Mercado Pago*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter o Access Token:*\n"
            f"1. Entre em mercadopago.com.br\n"
            f"2. Seu negócio → Configurações → Credenciais\n"
            f"3. Copie o *Access Token de produção*\n"
            f"4. Cole no link acima"
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida o Access Token do MercadoPago"""
        access_token = self._resolve_access_token(credentials)
        if not access_token:
            return False

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(
                    f"{self.BASE_URL}/users/me",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                return response.status_code == 200
        except Exception:
            return False

    def get_rate_limits(self) -> Dict[str, int]:
        """Rate limits do MercadoPago"""
        return {
            "requests_per_minute": 60,
            "requests_per_hour": 1000
        }
