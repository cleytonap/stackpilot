"""
Conta Azul Agent - Integração com API do ERP Conta Azul

Documentação oficial: https://developers.contaazul.com/
Base URL: https://api-v2.contaazul.com

OAuth 2.0 Authorization Code Flow (AWS Cognito):
- Auth URL: https://auth.contaazul.com/login
- Token URL: https://auth.contaazul.com/oauth2/token
- Scopes: openid profile aws.cognito.signin.user.admin
- Token expira em 1h, refresh via refresh_token

Rate limits: 600 req/min, 10 req/s por conta conectada.
"""

import asyncio
import base64
import httpx
import json
import logging
import time
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .base import BaseAgent, AgentResponse

logger = logging.getLogger(__name__)


class ContaAzulAgent(BaseAgent):
    """
    Agent especializado na API do Conta Azul (ERP financeiro para PMEs).

    Suporta operações de:
    - Gestão de pessoas (clientes, fornecedores, transportadores)
    - Vendas (criar, consultar, PDF)
    - Financeiro (contas a receber/pagar, saldo, categorias)
    - Notas fiscais (consulta NF-e e NFS-e)
    - Contratos recorrentes
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # In-memory cache for get_financial_summary results.
        # key: (workspace_id, date_start, date_end)
        # value: (result_dict, expires_at_monotonic)
        self._summary_cache: dict = {}

    name = "contaazul"
    display_name = "Conta Azul"
    description = "ERP de gestão financeira, vendas, notas fiscais, clientes e contratos"
    version = "1.0.0"
    auth_type = "oauth"
    category = "financial"
    instructions = 'Clique em "Autorizar com Conta Azul" para conectar seu ERP'
    docs_url = "https://developers.contaazul.com/"

    BASE_URL = "https://api-v2.contaazul.com"
    AUTH_URL = "https://auth.contaazul.com/login"
    TOKEN_URL = "https://auth.contaazul.com/oauth2/token"
    SCOPES = "openid profile aws.cognito.signin.user.admin"
    _ALLOWED_PAGE_SIZES = {10, 20, 50, 100, 200, 500, 1000}
    _ALLOWED_PAGE_SIZES_INVOICES = {10, 20, 50, 100}
    _ALLOWED_PAGE_SIZES_CONTRACTS = {10, 20, 50}

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "actions": {
                # --- Analytics ---
                "get_financial_summary": {
                    "category": "read",
                    "description": (
                        "Resumo financeiro consolidado de um período: vendas (total, contagem, "
                        "ticket médio, top 10 vendas, top 10 clientes por volume), contas a receber "
                        "(total por status, top devedores em aberto/atrasados) e contas a pagar (total por status). "
                        "Agrega TODOS os registros do período internamente — uma única chamada "
                        "retorna dados completos. "
                        "Use para perguntas sobre totais, faturamento, rankings de vendas, "
                        "maiores clientes, devedores e resumos gerais. "
                        "Para listar registros individuais, use list_sales, list_receivables ou list_payables. "
                        "IMPORTANTE: As datas filtram Vendas pela data de EMISSÃO (quando a venda foi criada) e "
                        "Contas a Receber/Pagar pela data de VENCIMENTO (não pela data de pagamento efetivo). "
                        "Se o usuário perguntar o que foi efetivamente recebido ou pago (entrada/saída real de caixa), "
                        "informe que os dados mostram vencimentos do período — o status RECEBIDO/PAGO indica "
                        "que foi quitado, mas pode ter vencido fora do período consultado."
                    ),
                    "parameters": {
                        "data_inicio": "Data início (YYYY-MM-DD, default: 1º dia do mês corrente)",
                        "data_fim": "Data fim (YYYY-MM-DD, default: hoje)",
                    },
                    "returns": (
                        "Objeto com sales {gross_total, count, average_ticket, by_status, "
                        "top_sales, top_customers, api_total_results, is_complete}, "
                        "receivables {total_amount, by_status, count, top_debtors, api_total_results, is_complete}, "
                        "payables {total_amount, by_status, count, api_total_results, is_complete}, "
                        "is_complete, warnings"
                    ),
                    "examples": [
                        "Quanto vendi esse mês?",
                        "Quais minhas maiores vendas do mês?",
                        "Quem são meus maiores clientes?",
                        "Resumo financeiro de março",
                        "Qual meu ticket médio de vendas?",
                        "Quanto tenho de recebíveis vencidos?",
                    ],
                },
                # --- Pessoas ---
                "list_customers": {
                    "category": "read",
                    "description": "Lista/busca clientes, fornecedores ou transportadores cadastrados",
                    "parameters": {
                        "busca": "Filtrar por nome (busca textual, opcional)",
                        "documentos": "Filtrar por CPF/CNPJ (opcional)",
                        "emails": "Filtrar por e-mail (opcional)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página (default: 20)",
                    },
                    "returns": (
                        "Lista de pessoas com nome, documento, e-mail, telefone — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Quais são meus clientes?",
                        "Buscar cliente João Silva",
                        "Quantos clientes tenho cadastrados?",
                    ],
                },
                "get_customer": {
                    "category": "read",
                    "description": "Busca detalhes de um cliente específico pelo ID",
                    "parameters": {
                        "customer_id": "UUID do cliente (obrigatório)",
                    },
                    "returns": "Dados completos do cliente",
                    "examples": ["Detalhes do cliente X"],
                },
                "create_customer": {
                    "category": "create",
                    "description": "Cadastra um novo cliente/fornecedor",
                    "parameters": {
                        "nome": "Nome completo (obrigatório)",
                        "documento": "CPF ou CNPJ (opcional)",
                        "email": "E-mail (opcional)",
                        "telefone": "Telefone (opcional)",
                        "tipo_pessoa": "Física, Jurídica ou Estrangeira (default: Física)",
                    },
                    "returns": "Cliente criado com ID",
                    "examples": [
                        "Cadastrar cliente Maria Souza, CPF 123.456.789-00",
                        "Criar fornecedor ACME Ltda",
                    ],
                },
                # --- Vendas ---
                "list_sales": {
                    "category": "read",
                    "description": (
                        "Lista registros individuais de vendas, um por um, com filtros de data, cliente e status. "
                        "Use quando o usuário quer ver os lançamentos detalhados de cada venda. "
                        "Para totais, faturamento agregado e rankings use get_financial_summary."
                    ),
                    "parameters": {
                        "data_inicio": "Data início (YYYY-MM-DD)",
                        "data_fim": "Data fim (YYYY-MM-DD)",
                        "situacoes": "APROVADO, EM_ANDAMENTO ou ALL (opcional)",
                        "ids_clientes": "UUID do cliente (opcional)",
                        "termo_busca": "Termo de busca (opcional)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página: 10, 20, 50, 100 (default: 100)",
                    },
                    "returns": (
                        "Lista de vendas com número, data, total, status (situacao), cliente — "
                        "ordenada por data de emissão decrescente (mais recente primeiro). "
                        "Com tamanho_pagina=1 e pagina=1 retorna a venda mais recente. "
                        "Mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Lista as vendas de março",
                        "Me mostra cada venda do cliente João",
                        "Histórico de vendas desta semana",
                    ],
                },
                "get_sale": {
                    "category": "read",
                    "description": "Busca detalhes de uma venda específica",
                    "parameters": {
                        "sale_id": "UUID ou ID legado da venda (obrigatório)",
                    },
                    "returns": "Dados completos da venda com itens e pagamentos",
                    "examples": ["Detalhes da venda #123"],
                },
                "create_sale": {
                    "category": "create",
                    "description": "Registra uma nova venda no Conta Azul",
                    "parameters": {
                        "id_cliente": "UUID do cliente (obrigatório)",
                        "itens": "Lista de itens [{id, quantidade, valor}] (obrigatório)",
                        "observacoes": "Observações da venda (opcional)",
                    },
                    "returns": "Venda criada com ID e número",
                    "examples": [
                        "Criar venda de 10 camisetas a R$50 cada para o cliente X",
                    ],
                },
                "get_sale_pdf": {
                    "category": "read",
                    "description": "Gera e retorna o link do PDF de uma venda",
                    "parameters": {
                        "sale_id": "UUID da venda (obrigatório)",
                    },
                    "returns": "URL do PDF da venda",
                    "examples": ["PDF da venda #123", "Imprimir venda"],
                },
                # --- Financeiro ---
                "list_receivables": {
                    "category": "read",
                    "description": (
                        "Lista parcelas individuais de contas a receber, uma por uma, com filtros de vencimento e status. "
                        "Use quando o usuário quer ver os lançamentos detalhados de cada recebível. "
                        "Para totais e resumo agregado use get_financial_summary."
                    ),
                    "parameters": {
                        "data_vencimento_de": "Vencimento início (YYYY-MM-DD, default: 1o dia do mês)",
                        "data_vencimento_ate": "Vencimento fim (YYYY-MM-DD, default: hoje)",
                        "status": "EM_ABERTO, RECEBIDO, ATRASADO, PERDIDO, RENEGOCIADO (opcional)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página: 10, 20, 50, 100 (default: 100)",
                    },
                    "returns": (
                        "Lista de contas a receber com nao_pago (valor a receber), vencimento, situacao, cliente — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Lista as parcelas a receber do mês",
                        "Me mostra os recebíveis vencidos individualmente",
                        "Quais clientes têm parcelas em aberto?",
                    ],
                },
                "create_receivable": {
                    "category": "create",
                    "description": "Cria um novo evento financeiro de conta a receber",
                    "parameters": {
                        "descricao": "Descrição (obrigatório)",
                        "valor": "Valor (obrigatório)",
                        "data_vencimento": "Data de vencimento YYYY-MM-DD (obrigatório)",
                        "id_contato": "UUID do cliente (obrigatório)",
                        "id_categoria": "UUID da categoria (opcional)",
                        "id_conta_financeira": "UUID da conta financeira (obrigatório)",
                    },
                    "returns": "Conta a receber criada com ID",
                    "examples": [
                        "Criar conta a receber de R$500 para dia 15",
                    ],
                },
                "list_payables": {
                    "category": "read",
                    "description": (
                        "Lista parcelas individuais de contas a pagar, uma por uma, com filtros de vencimento e status. "
                        "Use quando o usuário quer ver os lançamentos detalhados de cada despesa. "
                        "Para totais e resumo agregado use get_financial_summary."
                    ),
                    "parameters": {
                        "data_vencimento_de": "Vencimento início (YYYY-MM-DD, default: 1o dia do mês)",
                        "data_vencimento_ate": "Vencimento fim (YYYY-MM-DD, default: hoje)",
                        "status": "EM_ABERTO, RECEBIDO, ATRASADO, PERDIDO, RENEGOCIADO (opcional)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página: 10, 20, 50, 100 (default: 100)",
                    },
                    "returns": (
                        "Lista de contas a pagar com nao_pago (valor a pagar), vencimento, situacao, fornecedor — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Lista os lançamentos de contas a pagar do mês",
                        "Quais despesas vencem essa semana?",
                        "Me mostra cada conta a pagar em aberto",
                    ],
                },
                "create_payable": {
                    "category": "create",
                    "description": "Cria um novo evento financeiro de conta a pagar",
                    "parameters": {
                        "descricao": "Descrição (obrigatório)",
                        "valor": "Valor (obrigatório)",
                        "data_vencimento": "Data de vencimento YYYY-MM-DD (obrigatório)",
                        "id_contato": "UUID do fornecedor (obrigatório)",
                        "id_categoria": "UUID da categoria (opcional)",
                        "id_conta_financeira": "UUID da conta financeira (obrigatório)",
                    },
                    "returns": "Conta a pagar criada com ID",
                    "examples": [
                        "Criar conta a pagar de R$200 para dia 20",
                    ],
                },
                "get_balance": {
                    "category": "read",
                    "description": "Consulta saldo atual de uma conta financeira",
                    "parameters": {
                        "id_conta_financeira": "UUID da conta financeira (opcional, lista contas se omitido)",
                    },
                    "returns": "Saldo atual da conta ou lista de contas com saldo",
                    "examples": [
                        "Qual meu saldo?",
                        "Saldo da conta bancária",
                        "Minhas contas financeiras",
                    ],
                },
                "list_categories": {
                    "category": "read",
                    "description": "Lista categorias financeiras com filtros opcionais por tipo e nome",
                    "parameters": {
                        "busca": "Busca textual por nome ou código da categoria (opcional)",
                        "tipo": "Tipo: RECEITA ou DESPESA (opcional, omitir retorna ambos)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página: 10, 20, 50, 100 (default: 100)",
                    },
                    "returns": (
                        "Lista de categorias com id, nome, tipo (RECEITA/DESPESA), categoria_pai — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais categorias: chame novamente com page+1."
                    ),
                    "examples": [
                        "Quais categorias tenho?",
                        "Categorias de despesa",
                        "Categorias de receita de serviços",
                    ],
                },
                # --- Notas Fiscais ---
                "list_invoices": {
                    "category": "read",
                    "description": "Busca notas fiscais de produto (NF-e) emitidas",
                    "parameters": {
                        "data_inicial": "Data início (YYYY-MM-DD)",
                        "data_final": "Data fim (YYYY-MM-DD)",
                        "numero_nota": "Número da nota (opcional)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página (default: 20)",
                    },
                    "returns": (
                        "Lista de NF-e com número, data, valor, status — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Minhas notas fiscais do mês",
                        "Buscar NF número 1234",
                    ],
                },
                "list_service_invoices": {
                    "category": "read",
                    "description": "Busca notas fiscais de serviço (NFS-e) emitidas",
                    "parameters": {
                        "data_competencia_de": "Data início (YYYY-MM-DD)",
                        "data_competencia_ate": "Data fim (YYYY-MM-DD)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página (default: 20)",
                    },
                    "returns": (
                        "Lista de NFS-e com número, data, valor, status — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Minhas notas de serviço do mês",
                    ],
                },
                # --- Contratos ---
                "list_contracts": {
                    "category": "read",
                    "description": "Lista contratos recorrentes",
                    "parameters": {
                        "data_inicio": "Data início (YYYY-MM-DD, default: 1º dia do mês corrente)",
                        "data_fim": "Data fim (YYYY-MM-DD, default: hoje)",
                        "pagina": "Página (default: 1)",
                        "tamanho_pagina": "Itens por página (default: 20)",
                    },
                    "returns": (
                        "Lista de contratos com cliente, valor, periodicidade — "
                        "mais is_complete (bool), next_page (int ou null), total_results (int ou null). "
                        "Se is_complete=false, há mais registros: chame novamente com page+1."
                    ),
                    "examples": [
                        "Quais contratos recorrentes tenho?",
                        "Listar contratos ativos",
                    ],
                },
                "list_sellers": {
                    "category": "read",
                    "description": "Lista vendedores cadastrados",
                    "parameters": {},
                    "returns": "Lista de vendedores",
                    "examples": ["Quais vendedores tenho?"],
                },
            },
            "features": [
                "Resumo financeiro consolidado (get_financial_summary): faturamento, recebíveis, pagáveis, top clientes",
                "Gestão de clientes e fornecedores",
                "Vendas com geração de PDF",
                "Contas a receber e a pagar",
                "Saldo de contas financeiras",
                "Consulta de notas fiscais (NF-e e NFS-e)",
                "Contratos recorrentes",
            ],
            "auth_note": "Requer OAuth2 — o usuário autoriza via Conta Azul",
        }

    def _parse_token_data(self, credentials: Dict[str, str]) -> Dict[str, Any]:
        """Parse OAuth token data from credentials."""
        token = credentials.get("api_key") or credentials.get("access_token", "")
        try:
            return json.loads(token)
        except (json.JSONDecodeError, TypeError):
            return {"access_token": token}

    def _get_headers(self, credentials: Dict[str, str], with_content_type: bool = False) -> Dict[str, str]:
        """Return Authorization headers from credentials.

        Only include Content-Type for POST/PUT requests (with_content_type=True).
        Sending Content-Type: application/json on GET requests causes the Conta Azul
        gateway to try parsing an empty body, resulting in 400/500 HTML errors.
        """
        token_data = self._parse_token_data(credentials)
        access_token = token_data.get("access_token", "")
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if with_content_type:
            headers["Content-Type"] = "application/json"
        return headers

    def is_token_expired(self, credentials: Dict[str, str]) -> bool:
        """Check if the OAuth token is expired."""
        token_data = self._parse_token_data(credentials)
        expires_at = token_data.get("expires_at")
        if not expires_at:
            return False
        try:
            expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            return datetime.now(expiry.tzinfo) > expiry - timedelta(minutes=5)
        except Exception:
            return False

    async def refresh_credentials(
        self, credentials: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Refresh the Conta Azul OAuth access token using the refresh token."""
        token_data = self._parse_token_data(credentials)
        refresh_token = token_data.get("refresh_token")
        if not refresh_token:
            logger.warning(
                f"[ContaAzul] No refresh_token available. "
                f"Token keys: {list(token_data.keys())}. "
                f"Has access_token: {'access_token' in token_data}"
            )
            return None

        from app.core.config import settings

        # Prefer credentials embedded in the token JSON (dev portal / eval flow),
        # fall back to global settings (production app).
        client_id = token_data.get("client_id") or settings.CONTAAZUL_CLIENT_ID
        client_secret = token_data.get("client_secret") or settings.CONTAAZUL_CLIENT_SECRET

        if not client_id or not client_secret:
            logger.error("[ContaAzul] CONTAAZUL_CLIENT_ID or CONTAAZUL_CLIENT_SECRET not configured")
            return None

        # Conta Azul uses Basic auth for token endpoint
        basic_creds = base64.b64encode(
            f"{client_id}:{client_secret}".encode()
        ).decode()

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.TOKEN_URL,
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

                if response.status_code != 200:
                    logger.error(f"[ContaAzul] Token refresh failed: {response.text}")
                    return None

                new_tokens = response.json()
                token_data["access_token"] = new_tokens["access_token"]
                token_data["expires_at"] = (
                    datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))
                ).isoformat()

                if new_tokens.get("refresh_token"):
                    token_data["refresh_token"] = new_tokens["refresh_token"]

                # Preserve embedded client credentials so future refreshes work
                # without relying on global settings (e.g. dev portal / eval flow).
                if client_id != settings.CONTAAZUL_CLIENT_ID:
                    token_data["client_id"] = client_id
                    token_data["client_secret"] = client_secret

                logger.info("[ContaAzul] Token refreshed successfully")
                return {"api_key": json.dumps(token_data)}

        except Exception as e:
            logger.error(f"[ContaAzul] Error refreshing token: {e}")
            return None

    async def _persist_refreshed_credentials(
        self, workspace_id: Any, new_creds: Dict[str, Any]
    ) -> None:
        """Write the refreshed OAuth token back to DB.

        Called after a successful token refresh so the next eval/request starts
        with a valid access_token — and, if CA rotates refresh_tokens, the new
        refresh_token is also saved.  Failures are non-fatal (logged as warning).
        """
        api_key_json = new_creds.get("api_key", "")
        if not api_key_json:
            return
        try:
            from app.core.encryption import encryption_service
            from app.db.session import SessionLocal
            from app.models.api_credential import APICredential

            db = SessionLocal()
            try:
                cred = (
                    db.query(APICredential)
                    .filter(
                        APICredential.workspace_id == workspace_id,
                        APICredential.provider == self.name,
                        APICredential.is_active == True,
                    )
                    .first()
                )
                if cred:
                    cred.encrypted_token = encryption_service.encrypt(api_key_json)
                    db.commit()
                    logger.info(
                        "[ContaAzul] Refreshed credentials persisted (workspace=%s)",
                        workspace_id,
                    )
            finally:
                db.close()
        except Exception as exc:
            logger.warning("[ContaAzul] Could not persist refreshed credentials: %s", exc)

    def get_rate_limits(self) -> Dict[str, int]:
        return {"requests_per_minute": 600, "requests_per_second": 10}

    async def execute_action(
        self, action: str, params: Dict[str, Any], credentials: Dict[str, str]
    ) -> AgentResponse:
        """Execute a Conta Azul API action."""
        logger.info(f"[ContaAzul] Executing action: {action}")
        logger.info(f"[ContaAzul] Params: {params}")

        if self.is_token_expired(credentials):
            new_creds = await self.refresh_credentials(credentials)
            if new_creds:
                credentials = new_creds
                workspace_id = params.get("_workspace_id")
                if workspace_id:
                    await self._persist_refreshed_credentials(workspace_id, new_creds)
            else:
                logger.warning("[ContaAzul] Token expired and refresh failed")

        headers = self._get_headers(credentials)

        # get_financial_summary manages its own httpx client (dynamic budget timeout)
        if action == "get_financial_summary":
            try:
                return await self._get_financial_summary(headers, params)
            except Exception as e:
                logger.error(f"[ContaAzul] get_financial_summary exception: {e}", exc_info=True)
                return AgentResponse(
                    success=False,
                    error=f"Erro ao calcular resumo financeiro: {str(e)}",
                    agent_name=self.name,
                )

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                handler = {
                    "list_customers": self._list_customers,
                    "get_customer": self._get_customer,
                    "create_customer": self._create_customer,
                    "list_sales": self._list_sales,
                    "get_sale": self._get_sale,
                    "create_sale": self._create_sale,
                    "get_sale_pdf": self._get_sale_pdf,
                    "list_receivables": self._list_receivables,
                    "create_receivable": self._create_receivable,
                    "list_payables": self._list_payables,
                    "create_payable": self._create_payable,
                    "get_balance": self._get_balance,
                    "list_categories": self._list_categories,
                    "list_invoices": self._list_invoices,
                    "list_service_invoices": self._list_service_invoices,
                    "list_contracts": self._list_contracts,
                    "list_sellers": self._list_sellers,
                }.get(action)

                if not handler:
                    return AgentResponse(
                        success=False,
                        data=None,
                        error=f"Ação '{action}' não suportada",
                        agent_name=self.name,
                    )

                # Wrap client to capture last request URL for trace
                _last_url = []

                async def _get_with_tracking(url, **kwargs):
                    _last_url.clear()
                    _last_url.append(str(url).split("?")[0])
                    return await original_get(url, **kwargs)

                async def _post_with_tracking(url, **kwargs):
                    _last_url.clear()
                    _last_url.append(str(url).split("?")[0])
                    return await original_post(url, **kwargs)

                original_get = client.get
                original_post = client.post
                client.get = _get_with_tracking  # type: ignore
                client.post = _post_with_tracking  # type: ignore

                result = await handler(client, headers, params)

                # Inject captured URL into result metadata
                if _last_url:
                    if not result.metadata:
                        result.metadata = {}
                    result.metadata["url"] = _last_url[-1]

                # Invalidate summary cache on any create action (D5)
                if result.success:
                    action_meta = self.get_capabilities()["actions"].get(action, {})
                    if action_meta.get("category") == "create":
                        workspace_id = params.get("_workspace_id")
                        if workspace_id:
                            self._invalidate_cache(workspace_id)

                return result

        except httpx.HTTPError as e:
            logger.error(f"[ContaAzul] HTTP Error: {e}")
            return AgentResponse(
                success=False, data=None,
                error=f"Erro de conexão com Conta Azul: {e}",
                agent_name=self.name,
            )
        except Exception as e:
            logger.error(f"[ContaAzul] Exception: {e}", exc_info=True)
            return AgentResponse(
                success=False, data=None,
                error=f"Erro: {e}",
                agent_name=self.name,
            )

    # ─── Analytics ─────────────────────────────────────────────

    async def _get_financial_summary(
        self, headers: Dict, params: Dict
    ) -> AgentResponse:
        """Aggregate sales + receivables + payables for a period.

        Paginates all three endpoints internally (sequentially, D3) so the LLM
        receives complete data in a single call.  Budget: 15s shared across the
        three paginators.  Cache TTL: 5 minutes per (workspace_id, date_start, date_end).
        """
        workspace_id = params.get("_workspace_id")
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")

        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        date_start = params.get("data_inicio", default_start)
        date_end = params.get("data_fim", default_end)

        # Cache lookup
        cache_key = (workspace_id, date_start, date_end)
        cached = self._cache_get(cache_key)
        if cached:
            logger.info(f"[ContaAzul] get_financial_summary cache hit: {cache_key}")
            return AgentResponse(success=True, data=cached, error=None, agent_name=self.name)

        budget_start = time.monotonic()
        warnings: List[str] = []
        TOTAL_BUDGET = 15.0

        async with httpx.AsyncClient(timeout=30.0) as client:
            # ── 1. Sales — fair share: up to 1/3 of total budget ─────────
            dim1_start = time.monotonic()
            sales_items, sales_complete, sales_warns, sales_api_total, sales_pages = await self._paginate_ca(
                client=client,
                url=f"{self.BASE_URL}/v1/venda/busca",
                headers=headers,
                base_query={"data_inicio": date_start, "data_fim": date_end},
                budget_start=dim1_start,
                max_seconds=TOTAL_BUDGET / 3,
            )
            warnings.extend(sales_warns)

            # Aggregate sales
            gross_total = 0.0
            by_status: Dict[str, int] = {}
            top_sales: List[dict] = []
            customers_vol: Dict[str, dict] = {}  # customer_id → {name, total, count}

            for s in sales_items:
                val = float(s.get("valorTotal") or s.get("total") or 0)
                gross_total += val
                status = self._extract_status_name(
                    s.get("situacao") or s.get("status"),
                    default="UNKNOWN",
                )
                by_status[status] = by_status.get(status, 0) + 1

                cid = str(
                    s.get("idContato")
                    or s.get("id_contato")
                    or s.get("idCliente")
                    or s.get("id_cliente")
                    or (
                        s.get("cliente", {}).get("id")
                        if isinstance(s.get("cliente"), dict)
                        else None
                    )
                    or (
                        s.get("contato", {}).get("id")
                        if isinstance(s.get("contato"), dict)
                        else None
                    )
                    or ""
                )
                cname = (
                    s.get("nomeContato")
                    or s.get("nome_contato")
                    or (s.get("contato", {}).get("nome") if isinstance(s.get("contato"), dict) else None)
                    or (s.get("cliente", {}).get("nome") if isinstance(s.get("cliente"), dict) else None)
                    or s.get("contato")
                    or "Desconhecido"
                )
                if cid:
                    if cid not in customers_vol:
                        customers_vol[cid] = {"customer_id": cid, "customer_name": cname, "total": 0.0, "sale_count": 0}
                    customers_vol[cid]["total"] += val
                    customers_vol[cid]["sale_count"] += 1

                top_sales.append({
                    "id": s.get("id"),
                    "number": s.get("numero"),
                    "date": s.get("data") or s.get("dataEmissao"),
                    "total": val,
                    "status": status,
                    "customer": cname,
                })

            top_sales.sort(key=lambda x: x["total"], reverse=True)
            top_sales = top_sales[:10]

            top_customers = sorted(customers_vol.values(), key=lambda x: x["total"], reverse=True)[:10]

            count = len(sales_items)
            average_ticket = round(gross_total / count, 2) if count > 0 else 0.0

            sales_result = {
                "gross_total": round(gross_total, 2),
                "count": count,
                "average_ticket": average_ticket,
                "by_status": by_status,
                "top_sales": top_sales,
                "top_customers": top_customers,
                "is_complete": sales_complete,
                "api_total_results": sales_api_total,
                "pages_fetched": sales_pages,
            }

            # ── 2. Receivables — fair share: up to 1/2 of remaining ──────
            elapsed = time.monotonic() - budget_start
            remaining = max(0.0, TOTAL_BUDGET - elapsed)
            if remaining < 1.0:
                warnings.append("Budget esgotado antes de paginar contas a receber.")
                rec_result = {"total_amount": None, "by_status": {}, "count": 0, "is_complete": False, "api_total_results": None, "pages_fetched": 0, "top_debtors": []}
            else:
                dim2_start = time.monotonic()
                rec_items, rec_complete, rec_warns, rec_api_total, rec_pages = await self._paginate_ca(
                    client=client,
                    url=f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-receber/buscar",
                    headers=headers,
                    base_query={"data_vencimento_de": date_start, "data_vencimento_ate": date_end},
                    budget_start=dim2_start,
                    max_seconds=remaining / 2,
                )
                warnings.extend(rec_warns)

                rec_total = 0.0
                rec_by_status: Dict[str, float] = {}
                debtors_vol: Dict[str, dict] = {}  # key → {customer_id, customer_name, total_open, count}
                for r in rec_items:
                    val = float(r.get("nao_pago") or r.get("total") or r.get("valor") or r.get("value") or 0)
                    rec_total += val
                    st = self._normalize_financial_status(
                        self._extract_status_name(
                            r.get("status_traduzido") or r.get("situacao") or r.get("status"),
                            default="UNKNOWN",
                        )
                    )
                    rec_by_status[st] = round(rec_by_status.get(st, 0.0) + val, 2)

                    # Track open/overdue receivables by customer for debtors ranking
                    if st in ("ATRASADO", "EM_ABERTO", "RECEBIDO_PARCIAL") and val > 0:
                        cid = str(
                            r.get("idContato")
                            or r.get("id_contato")
                            or (
                                r.get("cliente", {}).get("id")
                                if isinstance(r.get("cliente"), dict)
                                else None
                            )
                            or (
                                r.get("contato", {}).get("id")
                                if isinstance(r.get("contato"), dict)
                                else None
                            )
                            or ""
                        )
                        cname = (
                            r.get("nomeContato")
                            or r.get("nome_contato")
                            or (r.get("cliente", {}).get("nome") if isinstance(r.get("cliente"), dict) else None)
                            or (r.get("contato", {}).get("nome") if isinstance(r.get("contato"), dict) else None)
                            or r.get("contato")
                            or "Desconhecido"
                        )
                        key = cid or cname
                        if key:
                            if key not in debtors_vol:
                                debtors_vol[key] = {"customer_id": cid, "customer_name": cname, "total_open": 0.0, "count": 0}
                            debtors_vol[key]["total_open"] = round(debtors_vol[key]["total_open"] + val, 2)
                            debtors_vol[key]["count"] += 1

                top_debtors = sorted(debtors_vol.values(), key=lambda x: x["total_open"], reverse=True)[:10]

                rec_result = {
                    "total_amount": round(rec_total, 2),
                    "by_status": rec_by_status,
                    "count": len(rec_items),
                    "is_complete": rec_complete,
                    "api_total_results": rec_api_total,
                    "pages_fetched": rec_pages,
                    "top_debtors": top_debtors,
                }

            # ── 3. Payables — fair share: remaining budget ────────────────
            elapsed = time.monotonic() - budget_start
            remaining = max(0.0, TOTAL_BUDGET - elapsed)
            if remaining < 1.0:
                warnings.append("Budget esgotado antes de paginar contas a pagar.")
                pay_result = {"total_amount": None, "by_status": {}, "count": 0, "is_complete": False, "api_total_results": None, "pages_fetched": 0}
            else:
                dim3_start = time.monotonic()
                pay_items, pay_complete, pay_warns, pay_api_total, pay_pages = await self._paginate_ca(
                    client=client,
                    url=f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-pagar/buscar",
                    headers=headers,
                    base_query={"data_vencimento_de": date_start, "data_vencimento_ate": date_end},
                    budget_start=dim3_start,
                    max_seconds=remaining,
                )
                warnings.extend(pay_warns)

                pay_total = 0.0
                pay_by_status: Dict[str, float] = {}
                for p in pay_items:
                    val = float(p.get("nao_pago") or p.get("total") or p.get("valor") or p.get("value") or 0)
                    pay_total += val
                    st = self._normalize_financial_status(
                        self._extract_status_name(
                            p.get("status_traduzido") or p.get("situacao") or p.get("status"),
                            default="UNKNOWN",
                        )
                    )
                    pay_by_status[st] = round(pay_by_status.get(st, 0.0) + val, 2)

                pay_result = {
                    "total_amount": round(pay_total, 2),
                    "by_status": pay_by_status,
                    "count": len(pay_items),
                    "is_complete": pay_complete,
                    "api_total_results": pay_api_total,
                    "pages_fetched": pay_pages,
                }

        all_complete = sales_result["is_complete"] and rec_result["is_complete"] and pay_result["is_complete"]

        result = {
            "period": {"begin": date_start, "end": date_end},
            "is_complete": all_complete,
            "warnings": warnings,
            "sales": sales_result,
            "receivables": rec_result,
            "payables": pay_result,
        }

        self._cache_set(cache_key, result)
        return AgentResponse(success=True, data=result, error=None, agent_name=self.name)

    # ─── Pessoas ───────────────────────────────────────────────

    async def _list_customers(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_page_size(params.get("tamanho_pagina"), 20)
        query = {
            "pagina": page,
            "tamanho_pagina": size,
        }
        if params.get("busca"):
            query["busca"] = params["busca"]
        if params.get("documentos"):
            query["documentos"] = params["documentos"]
        if params.get("emails"):
            query["emails"] = params["emails"]

        response = await client.get(
            f"{self.BASE_URL}/v1/pessoas", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        if isinstance(data, dict):
            # CA API may return null (not []) for items when filter finds no match.
            # Use `or` chain so null values are treated as falsy — unlike .get(key, fallback)
            # which returns None when the key exists but its value is null.
            raw = data.get("itens") or data.get("content") or data.get("items")
            if isinstance(raw, list):
                items = raw
            elif isinstance(raw, dict):
                items = [raw]
            else:
                items = []
        else:
            items = data if isinstance(data, list) else []

        simplified = [
            {
                "id": p.get("id"),
                "name": p.get("name") or p.get("nome"),
                "document": p.get("document") or p.get("documento"),
                "email": p.get("email"),
                "phone": p.get("phone") or p.get("telefone"),
            }
            for p in (items if isinstance(items, list) else [items])
        ]

        total_results, is_complete, next_page = self._resolve_pagination(data, simplified, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "customers": simplified,
            },
            error=None,
            agent_name=self.name,
        )

    async def _get_customer(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        customer_id = params.get("customer_id")
        if not customer_id:
            return AgentResponse(
                success=False, data=None,
                error="ID do cliente é obrigatório",
                agent_name=self.name,
            )

        response = await client.get(
            f"{self.BASE_URL}/v1/pessoas/{customer_id}", headers=headers,
        )
        if response.status_code != 200:
            return self._error_response(response)

        return AgentResponse(
            success=True, data=response.json(), error=None, agent_name=self.name,
        )

    async def _create_customer(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        name = params.get("nome")
        if not name:
            return AgentResponse(
                success=False, data=None,
                error="Nome é obrigatório",
                agent_name=self.name,
            )

        body: Dict[str, Any] = {
            "nome": name,
            "tipo_pessoa": self._normalize_person_type(params.get("tipo_pessoa")),
            "perfis": [{"tipo_perfil": "Cliente"}],
        }
        if params.get("documento"):
            cpf, cnpj = self._split_document(params.get("documento"))
            if cpf:
                body["cpf"] = cpf
            if cnpj:
                body["cnpj"] = cnpj
        if params.get("email"):
            body["email"] = params["email"]
        if params.get("telefone"):
            body["telefone_comercial"] = params["telefone"]

        response = await client.post(
            f"{self.BASE_URL}/v1/pessoas", headers=headers, json=body,
        )
        if response.status_code not in (200, 201, 204):
            return self._error_response(response)

        data = response.json() if response.text else {}
        return AgentResponse(
            success=True,
            data={
                **data,
                "id": data.get("id"),
                "name": data.get("nome") or name,
                "email": data.get("email"),
                "document": data.get("cpf") or data.get("cnpj"),
                "message": f"Cliente '{name}' criado com sucesso!",
            },
            error=None,
            agent_name=self.name,
        )

    # ─── Vendas ────────────────────────────────────────────────

    async def _list_sales(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_page_size(params.get("tamanho_pagina"), 100)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "campo_ordenado_descendente": "DATA",
        }
        if params.get("data_inicio"):
            query["data_inicio"] = params["data_inicio"]
        if params.get("data_fim"):
            query["data_fim"] = params["data_fim"]
        if params.get("situacoes"):
            normalized_statuses = self._normalize_sales_status_filter(params.get("situacoes"))
            if normalized_statuses:
                query["situacoes"] = normalized_statuses
        if params.get("ids_clientes"):
            ids = params["ids_clientes"]
            query["ids_clientes"] = ids if isinstance(ids, list) else [ids]
        if params.get("termo_busca"):
            query["termo_busca"] = params["termo_busca"]

        response = await client.get(
            f"{self.BASE_URL}/v1/venda/busca", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))

        simplified = [
            {
                "id": s.get("id"),
                "number": s.get("numero"),
                "date": s.get("data") or s.get("dataEmissao"),
                "total": s.get("valorTotal") or s.get("total"),
                "status": s.get("situacao") or s.get("status"),
                "customer": (
                    s.get("nomeContato")
                    or s.get("nome_contato")
                    or (s.get("contato", {}).get("nome") if isinstance(s.get("contato"), dict) else None)
                    or s.get("contato")
                ),
            }
            for s in (items if isinstance(items, list) else [items])
        ]

        total_results, is_complete, next_page = self._resolve_pagination(data, simplified, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "showing": len(simplified),
                "sales": simplified,
            },
            error=None,
            agent_name=self.name,
        )

    async def _get_sale(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        sale_id = params.get("sale_id")
        if not sale_id:
            return AgentResponse(
                success=False, data=None,
                error="ID da venda é obrigatório",
                agent_name=self.name,
            )

        response = await client.get(
            f"{self.BASE_URL}/v1/venda/{sale_id}", headers=headers,
        )
        if response.status_code != 200:
            return self._error_response(response)

        return AgentResponse(
            success=True, data=response.json(), error=None, agent_name=self.name,
        )

    async def _create_sale(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        customer_id = params.get("id_cliente")
        items = params.get("itens")
        if not customer_id or not items:
            return AgentResponse(
                success=False, data=None,
                error="id_cliente e itens são obrigatórios",
                agent_name=self.name,
            )

        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        sale_date = params.get("data_venda") or datetime.now(tz).strftime("%Y-%m-%d")
        status = self._normalize_sale_status_for_create(params.get("situacao"))

        normalized_items: List[Dict[str, Any]] = []
        total_value = 0.0
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id") or item.get("product_id") or item.get("id_produto")
            try:
                quantidade = float(item.get("quantidade", item.get("quantity", 1)))
                valor = float(
                    item.get(
                        "valor",
                        item.get("valor_unitario", item.get("unit_value", item.get("value", 0))),
                    )
                )
            except (TypeError, ValueError):
                continue
            if quantidade <= 0 or valor <= 0:
                continue
            total_value += quantidade * valor
            normalized_item: Dict[str, Any] = {
                "quantidade": quantidade,
                "valor": valor,
            }
            if item_id:
                normalized_item["id"] = item_id
            if item.get("description") or item.get("descricao"):
                normalized_item["descricao"] = item.get("description") or item.get("descricao")
            normalized_items.append(normalized_item)

        if not normalized_items:
            return AgentResponse(
                success=False,
                data=None,
                error="items inválidos: cada item precisa de id, quantidade e valor",
                agent_name=self.name,
            )

        number = self._coerce_positive_int(params.get("number") or params.get("numero"), 0)
        if number <= 0:
            try:
                number_resp = await client.get(
                    f"{self.BASE_URL}/v1/venda/proximo-numero", headers=headers,
                )
                if number_resp.status_code == 200:
                    raw_number = number_resp.json()
                    if isinstance(raw_number, int) and raw_number > 0:
                        number = raw_number
            except Exception:
                pass
        if number <= 0:
            number = int(time.time()) % 1000000000

        default_payment = {
            "opcao_condicao_pagamento": "À vista",
            "parcelas": [
                {
                    "data_vencimento": sale_date,
                    "valor": round(total_value, 2),
                    "descricao": "Parcela única",
                }
            ],
        }

        body: Dict[str, Any] = {
            "id_cliente": customer_id,
            "numero": number,
            "situacao": status,
            "data_venda": sale_date,
            "itens": normalized_items,
            "condicao_pagamento": params.get("condicao_pagamento", default_payment),
        }
        if params.get("id_categoria"):
            body["id_categoria"] = params["id_categoria"]
        if params.get("id_centro_custo"):
            body["id_centro_custo"] = params["id_centro_custo"]
        if params.get("id_vendedor"):
            body["id_vendedor"] = params["id_vendedor"]
        if params.get("observacoes"):
            body["observacoes"] = params["observacoes"]
        if params.get("observacoes_pagamento"):
            body["observacoes_pagamento"] = params["observacoes_pagamento"]

        response = await client.post(
            f"{self.BASE_URL}/v1/venda", headers=headers, json=body,
        )
        if response.status_code not in (200, 201):
            return self._error_response(response)

        data = response.json() if response.text else {}
        return AgentResponse(
            success=True,
            data={**data, "message": "Venda criada com sucesso!"},
            error=None,
            agent_name=self.name,
        )

    async def _get_sale_pdf(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        sale_id = params.get("sale_id")
        if not sale_id:
            return AgentResponse(
                success=False, data=None,
                error="ID da venda é obrigatório",
                agent_name=self.name,
            )

        response = await client.get(
            f"{self.BASE_URL}/v1/venda/{sale_id}/imprimir", headers=headers,
        )
        if response.status_code != 200:
            return self._error_response(response)

        return AgentResponse(
            success=True,
            data={"sale_id": sale_id, "pdf_url": str(response.url), "message": "PDF gerado!"},
            error=None,
            agent_name=self.name,
        )

    # ─── Financeiro ────────────────────────────────────────────

    async def _list_receivables(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        # data_vencimento_de and data_vencimento_ate are REQUIRED by the API
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_page_size(params.get("tamanho_pagina"), 100)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "data_vencimento_de": params.get("data_vencimento_de", default_start),
            "data_vencimento_ate": params.get("data_vencimento_ate", default_end),
        }
        if params.get("status"):
            normalized_statuses = self._normalize_financial_status_filter(params.get("status"))
            if normalized_statuses:
                query["status"] = normalized_statuses

        response = await client.get(
            f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-receber/buscar",
            headers=headers,
            params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)
        result = {
            "total_results": total_results,
            "is_complete": is_complete,
            "next_page": next_page,
            "showing": len(items) if isinstance(items, list) else 1,
            "receivables": items,
        }
        if isinstance(data, dict) and "totais" in data:
            result["totais"] = data["totais"]

        return AgentResponse(
            success=True, data=result, error=None, agent_name=self.name,
        )

    async def _create_receivable(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        description = params.get("descricao")
        value = params.get("valor")
        due_date = params.get("data_vencimento")
        customer_id = params.get("id_contato")
        financial_account_id = params.get("id_conta_financeira")
        if not description or value is None or not due_date:
            return AgentResponse(
                success=False, data=None,
                error="descricao, valor e data_vencimento são obrigatórios",
                agent_name=self.name,
            )
        if not customer_id or not financial_account_id:
            return AgentResponse(
                success=False,
                data=None,
                error="id_contato e id_conta_financeira são obrigatórios para criar conta a receber",
                agent_name=self.name,
            )

        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return AgentResponse(
                success=False,
                data=None,
                error="valor deve ser numérico",
                agent_name=self.name,
            )

        note = params.get("observacao") or description
        competence_date = params.get("data_competencia") or due_date

        body: Dict[str, Any] = {
            "data_competencia": competence_date,
            "descricao": description,
            "observacao": note,
            "valor": numeric_value,
            "contato": customer_id,
            "conta_financeira": financial_account_id,
            "condicao_pagamento": {
                "parcelas": [
                    {
                        "descricao": "Parcela única",
                        "data_vencimento": due_date,
                        "nota": note,
                        "conta_financeira": financial_account_id,
                        "detalhe_valor": {
                            "valor_bruto": numeric_value,
                            "valor_liquido": numeric_value,
                            "desconto": 0.0,
                            "juros": 0.0,
                            "multa": 0.0,
                            "taxa": 0.0,
                        },
                    }
                ]
            },
        }
        if params.get("id_categoria"):
            body["rateio"] = [{"id_categoria": params["id_categoria"], "valor": numeric_value}]

        response = await client.post(
            f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-receber",
            headers=headers,
            json=body,
        )
        if response.status_code not in (200, 201, 202):
            return self._error_response(response)

        data = response.json() if response.text else {}
        return AgentResponse(
            success=True,
            data={**data, "message": "Conta a receber criada com sucesso!"},
            error=None,
            agent_name=self.name,
        )

    async def _list_payables(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        # data_vencimento_de and data_vencimento_ate are REQUIRED by the API
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_page_size(params.get("tamanho_pagina"), 100)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "data_vencimento_de": params.get("data_vencimento_de", default_start),
            "data_vencimento_ate": params.get("data_vencimento_ate", default_end),
        }
        if params.get("status"):
            normalized_statuses = self._normalize_financial_status_filter(params.get("status"))
            if normalized_statuses:
                query["status"] = normalized_statuses

        response = await client.get(
            f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-pagar/buscar",
            headers=headers,
            params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)
        result = {
            "total_results": total_results,
            "is_complete": is_complete,
            "next_page": next_page,
            "showing": len(items) if isinstance(items, list) else 1,
            "payables": items,
        }
        if isinstance(data, dict) and "totais" in data:
            result["totais"] = data["totais"]

        return AgentResponse(
            success=True,
            data=result,
            error=None,
            agent_name=self.name,
        )

    async def _create_payable(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        description = params.get("descricao")
        value = params.get("valor")
        due_date = params.get("data_vencimento")
        supplier_id = params.get("id_contato")
        financial_account_id = params.get("id_conta_financeira")
        if not description or value is None or not due_date:
            return AgentResponse(
                success=False, data=None,
                error="descricao, valor e data_vencimento são obrigatórios",
                agent_name=self.name,
            )
        if not supplier_id or not financial_account_id:
            return AgentResponse(
                success=False,
                data=None,
                error="id_contato e id_conta_financeira são obrigatórios para criar conta a pagar",
                agent_name=self.name,
            )

        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return AgentResponse(
                success=False,
                data=None,
                error="valor deve ser numérico",
                agent_name=self.name,
            )

        note = params.get("observacao") or description
        competence_date = params.get("data_competencia") or due_date

        body: Dict[str, Any] = {
            "data_competencia": competence_date,
            "descricao": description,
            "observacao": note,
            "valor": numeric_value,
            "contato": supplier_id,
            "conta_financeira": financial_account_id,
            "condicao_pagamento": {
                "parcelas": [
                    {
                        "descricao": "Parcela única",
                        "data_vencimento": due_date,
                        "nota": note,
                        "conta_financeira": financial_account_id,
                        "detalhe_valor": {
                            "valor_bruto": numeric_value,
                            "valor_liquido": numeric_value,
                            "desconto": 0.0,
                            "juros": 0.0,
                            "multa": 0.0,
                            "taxa": 0.0,
                        },
                    }
                ]
            },
        }
        if params.get("id_categoria"):
            body["rateio"] = [{"id_categoria": params["id_categoria"], "valor": numeric_value}]

        response = await client.post(
            f"{self.BASE_URL}/v1/financeiro/eventos-financeiros/contas-a-pagar",
            headers=headers,
            json=body,
        )
        if response.status_code not in (200, 201, 202):
            return self._error_response(response)

        data = response.json() if response.text else {}
        return AgentResponse(
            success=True,
            data={**data, "message": "Conta a pagar criada com sucesso!"},
            error=None,
            agent_name=self.name,
        )

    async def _get_balance(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        account_id = params.get("id_conta_financeira")

        if account_id:
            response = await client.get(
                f"{self.BASE_URL}/v1/conta-financeira/{account_id}/saldo-atual",
                headers=headers,
            )
            if response.status_code != 200:
                return self._error_response(response)
            return AgentResponse(
                success=True, data=response.json(), error=None, agent_name=self.name,
            )

        # No account specified — list all accounts
        response = await client.get(
            f"{self.BASE_URL}/v1/conta-financeira",
            headers=headers,
            params={
                "pagina": 1,
                "tamanho_pagina": 50,
                "apenas_ativo": False,
                "esconde_conta_digital": False,
            },
        )
        if response.status_code != 200:
            return self._error_response(response)

        accounts_data = response.json()
        # CA API returns accounts under "contas_financeiras" key (not "items"/"content")
        accounts = (
            accounts_data
            if isinstance(accounts_data, list)
            else accounts_data.get("contas_financeiras",
                 accounts_data.get("content",
                 accounts_data.get("items", [])))
        )

        # Fetch balance for each account
        results = []
        for acc in (accounts if isinstance(accounts, list) else [accounts]):
            acc_id = acc.get("id")
            acc_name = acc.get("nome") or acc.get("name") or acc.get("descricao") or "Conta"
            if acc_id:
                try:
                    bal_response = await client.get(
                        f"{self.BASE_URL}/v1/conta-financeira/{acc_id}/saldo-atual",
                        headers=headers,
                    )
                    if bal_response.status_code == 200:
                        balance = bal_response.json()
                        results.append({
                            "id": acc_id,
                            "name": acc_name,
                            "balance": balance,
                        })
                except Exception:
                    results.append({"id": acc_id, "name": acc_name, "balance": "Erro ao consultar"})

        return AgentResponse(
            success=True,
            data={"total_accounts": len(results), "accounts": results},
            error=None,
            agent_name=self.name,
        )

    async def _list_categories(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_page_size(params.get("tamanho_pagina"), 100)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "permite_apenas_filhos": False,
        }
        if params.get("busca"):
            query["busca"] = params["busca"]
        if params.get("tipo"):
            query["tipo"] = params["tipo"].upper()
        response = await client.get(
            f"{self.BASE_URL}/v1/categorias", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        if not isinstance(items, list):
            items = []

        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "categories": items,
            },
            error=None,
            agent_name=self.name,
        )

    # ─── Notas Fiscais ────────────────────────────────────────

    async def _list_invoices(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_from_allowed_sizes(params.get("tamanho_pagina"), 20, self._ALLOWED_PAGE_SIZES_INVOICES)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "data_inicial": params.get("data_inicial", default_start),
            "data_final": params.get("data_final", default_end),
        }
        if params.get("numero_nota"):
            query["numero_nota"] = params["numero_nota"]

        response = await client.get(
            f"{self.BASE_URL}/v1/notas-fiscais", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "invoices": items,
            },
            error=None,
            agent_name=self.name,
        )

    async def _list_service_invoices(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_from_allowed_sizes(params.get("tamanho_pagina"), 20, self._ALLOWED_PAGE_SIZES_INVOICES)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "data_competencia_de": params.get("data_competencia_de", default_start),
            "data_competencia_ate": params.get("data_competencia_ate", default_end),
        }

        response = await client.get(
            f"{self.BASE_URL}/v1/notas-fiscais-servico", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "service_invoices": items,
            },
            error=None,
            agent_name=self.name,
        )

    # ─── Contratos ─────────────────────────────────────────────

    async def _list_contracts(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        # D6 fix: data_inicio / data_fim are REQUIRED by the CA contracts API.
        # Apply defaults using workspace timezone (injected by _enrich_params).
        tz_name = params.get("_timezone", "America/Sao_Paulo")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("America/Sao_Paulo")
        now_local = datetime.now(tz)
        default_start = now_local.replace(day=1).strftime("%Y-%m-%d")
        default_end = now_local.strftime("%Y-%m-%d")

        page = self._coerce_positive_int(params.get("pagina"), 1)
        size = self._coerce_from_allowed_sizes(params.get("tamanho_pagina"), 20, self._ALLOWED_PAGE_SIZES_CONTRACTS)
        query: Dict[str, Any] = {
            "pagina": page,
            "tamanho_pagina": size,
            "data_inicio": params.get("data_inicio", default_start),
            "data_fim": params.get("data_fim", default_end),
        }

        response = await client.get(
            f"{self.BASE_URL}/v1/contratos", headers=headers, params=query,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))
        total_results, is_complete, next_page = self._resolve_pagination(data, items, page, size)

        return AgentResponse(
            success=True,
            data={
                "total_results": total_results,
                "is_complete": is_complete,
                "next_page": next_page,
                "contracts": items,
            },
            error=None,
            agent_name=self.name,
        )

    # ─── Vendedores ────────────────────────────────────────────

    async def _list_sellers(
        self, client: httpx.AsyncClient, headers: Dict, params: Dict
    ) -> AgentResponse:
        response = await client.get(
            f"{self.BASE_URL}/v1/venda/vendedores", headers=headers,
        )
        if response.status_code != 200:
            return self._error_response(response)

        data = response.json()
        items = data if isinstance(data, list) else data.get("itens", data.get("content", data.get("items", [])))

        return AgentResponse(
            success=True,
            data={"total": len(items) if isinstance(items, list) else 1, "sellers": items},
            error=None,
            agent_name=self.name,
        )

    # ─── Helpers ───────────────────────────────────────────────

    @staticmethod
    def _url_path(response: httpx.Response) -> str:
        """Extract clean URL path (no query params) for debugging."""
        return str(response.url).split("?")[0]

    def _error_response(self, response: httpx.Response) -> AgentResponse:
        """Build a standard error response from an HTTP response."""
        full_url = str(response.url)
        url = full_url.split("?")[0]  # Path only for user-facing error
        # Log full URL + response headers for debugging
        logger.info(
            f"[ContaAzul] Error response debug: status={response.status_code} | "
            f"full_url={full_url} | "
            f"response_headers={dict(response.headers)}"
        )
        try:
            error_data = response.json()
            error_msg = (
                error_data.get("message")
                or error_data.get("error_description")
                or error_data.get("error")
                or str(error_data)
            )
            logger.error(f"[ContaAzul] API Error {response.status_code} {url}: {error_data}")
        except Exception:
            # HTML error response (e.g., 500 Internal Server Error)
            body_preview = response.text[:200].strip()
            error_msg = f"HTTP {response.status_code} ({url})"
            if "<html" in body_preview.lower():
                error_msg = f"HTTP {response.status_code} — servidor retornou erro HTML ({url})"
            logger.error(f"[ContaAzul] API Error {response.status_code} {url}: {body_preview}")

        return AgentResponse(
            success=False,
            data=None,
            error=f"Erro Conta Azul: {error_msg}",
            agent_name=self.name,
            metadata={"http_status": response.status_code, "url": url},
        )

    # ─── Cache helpers ─────────────────────────────────────────

    def _cache_get(self, key: tuple) -> Optional[dict]:
        entry = self._summary_cache.get(key)
        if entry and time.monotonic() < entry[1]:
            return entry[0]
        if entry:
            del self._summary_cache[key]
        return None

    def _cache_set(self, key: tuple, data: dict, ttl: float = 300.0) -> None:
        MAX_SIZE = 200
        if len(self._summary_cache) >= MAX_SIZE:
            oldest = min(self._summary_cache, key=lambda k: self._summary_cache[k][1])
            del self._summary_cache[oldest]
        self._summary_cache[key] = (data, time.monotonic() + ttl)

    def _invalidate_cache(self, workspace_id: Any) -> None:
        keys = [k for k in self._summary_cache if k[0] == workspace_id]
        for k in keys:
            del self._summary_cache[k]

    # ─── Pagination helpers ────────────────────────────────────

    def _resolve_pagination(
        self,
        data: Any,
        items: List,
        page: int,
        size: int,
    ) -> Tuple[Optional[int], bool, Optional[int]]:
        """Compute (total_results, is_complete, next_page) for a listing response.

        Logic (D4):
        1. If API returned itens_totais: compare cumulative count against total.
        2. If len(items) < size: page is smaller than requested — no next page.
        3. If len(items) == size and no itens_totais: assume incomplete (next_page set).
           Caller may get an empty page on the next call — acceptable trade-off.
        """
        total_results: Optional[int] = None
        if isinstance(data, dict):
            raw = None
            for key in ("itens_totais", "totalItems", "total_itens"):
                if key in data and data.get(key) is not None:
                    raw = data.get(key)
                    break
            if raw is None and isinstance(data.get("paginacao"), dict):
                paginacao = data["paginacao"]
                for key in ("total_itens", "totalItems"):
                    if key in paginacao and paginacao.get(key) is not None:
                        raw = paginacao.get(key)
                        break
            if raw is not None:
                try:
                    total_results = int(raw)
                except (TypeError, ValueError):
                    pass

        page = self._coerce_positive_int(page, 1)
        size = self._coerce_positive_int(size, 20)
        n = len(items) if isinstance(items, list) else 1

        if total_results is not None:
            is_complete = ((page - 1) * size + n) >= total_results
        elif n < size:
            is_complete = True
        else:
            is_complete = False

        next_page = None if is_complete else page + 1
        return total_results, is_complete, next_page

    @classmethod
    def _coerce_positive_int(cls, value: Any, default: int) -> int:
        try:
            out = int(value)
            return out if out >= 1 else default
        except (TypeError, ValueError):
            return default

    @classmethod
    def _coerce_page_size(cls, value: Any, default: int) -> int:
        out = cls._coerce_positive_int(value, default)
        return out if out in cls._ALLOWED_PAGE_SIZES else default

    @staticmethod
    def _coerce_from_allowed_sizes(value: Any, default: int, allowed: set[int]) -> int:
        try:
            out = int(value)
            return out if out in allowed else default
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _split_document(value: Any) -> Tuple[Optional[str], Optional[str]]:
        if value is None:
            return None, None
        raw = str(value).strip()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if len(digits) == 11:
            return raw, None
        if len(digits) == 14:
            return None, raw
        return None, None

    @staticmethod
    def _normalize_person_type(value: Any) -> str:
        if not value:
            return "Física"
        upper = str(value).strip().upper()
        mapping = {
            "PHYSICAL": "Física",
            "FISICA": "Física",
            "FÍSICA": "Física",
            "LEGAL": "Jurídica",
            "JURIDICA": "Jurídica",
            "JURÍDICA": "Jurídica",
            "FOREIGN": "Estrangeira",
            "ESTRANGEIRA": "Estrangeira",
        }
        return mapping.get(upper, "Física")

    @staticmethod
    def _normalize_sale_status_for_create(value: Any) -> str:
        if not value:
            return "EM_ANDAMENTO"
        upper = str(value).strip().upper()
        allowed = {"EM_ANDAMENTO", "APROVADO", "FATURADO"}
        return upper if upper in allowed else "EM_ANDAMENTO"

    @staticmethod
    def _extract_status_name(value: Any, default: str = "UNKNOWN") -> str:
        if isinstance(value, str):
            val = value.strip()
            return val.upper() if val else default
        if isinstance(value, dict):
            for key in ("nome", "name", "value", "descricao", "description"):
                raw = value.get(key)
                if isinstance(raw, str) and raw.strip():
                    return raw.strip().upper()
        return default

    @classmethod
    def _normalize_sales_status_filter(cls, value: Any) -> Optional[List[str]]:
        if value is None:
            return None

        raw_values: List[str]
        if isinstance(value, list):
            raw_values = [str(v) for v in value if v is not None]
        else:
            raw_values = [s.strip() for s in str(value).split(",") if s.strip()]

        allowed = {"APROVADO", "EM_ANDAMENTO", "FATURADO", "CANCELADO"}
        normalized: List[str] = []
        for raw in raw_values:
            upper = raw.upper()
            if upper in {"ALL", "TODOS"}:
                return None
            if upper in allowed and upper not in normalized:
                normalized.append(upper)

        return normalized or None

    @classmethod
    def _normalize_financial_status_filter(cls, value: Any) -> Optional[List[str]]:
        if value is None:
            return None

        raw_values: List[str]
        if isinstance(value, list):
            raw_values = [str(v) for v in value if v is not None]
        else:
            raw_values = [s.strip() for s in str(value).split(",") if s.strip()]

        allowed = {"PERDIDO", "RECEBIDO", "EM_ABERTO", "RENEGOCIADO", "RECEBIDO_PARCIAL", "ATRASADO"}
        normalized: List[str] = []
        for raw in raw_values:
            upper = raw.upper()
            if upper in {"ALL", "TODOS"}:
                return None
            if upper in allowed and upper not in normalized:
                normalized.append(upper)

        return normalized or None

    @classmethod
    def _normalize_financial_status(cls, value: str) -> str:
        normalized = cls._normalize_financial_status_filter(value)
        if normalized:
            return normalized[0]
        upper = (value or "").upper()
        if upper in {"UNKNOWN", ""}:
            return "UNKNOWN"
        return upper

    async def _paginate_ca(
        self,
        client: httpx.AsyncClient,
        url: str,
        headers: Dict,
        base_query: Dict,
        budget_start: float,
        max_pages: int = 50,
        max_seconds: float = 15.0,
    ) -> Tuple[List, bool, List[str], Optional[int], int]:
        """Iterate all pages of a CA endpoint, collecting all items.

        Throttle: 150ms between pages (~6.7 req/s, safely under 10 req/s limit).
        Budget: shared with caller via budget_start so sequential paginators
                respect the global 15s timeout.

        Returns: (items, is_complete, warnings, total_from_api, pages_fetched)
        """
        results: List[dict] = []
        warnings: List[str] = []
        page = 1
        size = 100
        api_total: Optional[int] = None
        pages_fetched = 0

        for _ in range(max_pages):
            elapsed = time.monotonic() - budget_start
            budget_remaining = max_seconds - elapsed

            if budget_remaining <= 0:
                warnings.append(
                    f"Resultado parcial: timeout de {int(max_seconds)}s atingido "
                    f"após {pages_fetched} páginas."
                )
                return results, False, warnings, api_total, pages_fetched

            q = {**base_query, "pagina": page, "tamanho_pagina": size}
            per_req_timeout = min(5.0, max(0.5, budget_remaining))

            try:
                response = await client.get(url, headers=headers, params=q, timeout=per_req_timeout)
            except Exception as exc:
                budget_rem2 = max_seconds - (time.monotonic() - budget_start)
                if budget_rem2 > 0.5:
                    try:
                        response = await client.get(
                            url, headers=headers, params=q, timeout=min(5.0, budget_rem2)
                        )
                    except Exception:
                        warnings.append(f"Falha na página {page}: {exc}. Retornando parcial.")
                        return results, False, warnings, api_total, pages_fetched
                else:
                    warnings.append(f"Timeout na página {page}. Retornando parcial.")
                    return results, False, warnings, api_total, pages_fetched

            if response.status_code != 200:
                budget_rem2 = max_seconds - (time.monotonic() - budget_start)
                if budget_rem2 > 0.5:
                    try:
                        response = await client.get(
                            url, headers=headers, params=q, timeout=min(5.0, budget_rem2)
                        )
                    except Exception as exc:
                        warnings.append(f"Falha na página {page}: {exc}. Retornando parcial.")
                        return results, False, warnings, api_total, pages_fetched
                if response.status_code != 200:
                    warnings.append(f"Erro HTTP {response.status_code} na página {page}.")
                    return results, False, warnings, api_total, pages_fetched

            data = response.json()
            page_items = (
                data if isinstance(data, list)
                else data.get("itens", data.get("content", data.get("items", [])))
            )
            if not isinstance(page_items, list):
                page_items = []

            if isinstance(data, dict) and api_total is None:
                raw = data.get("itens_totais")
                if raw is not None:
                    try:
                        api_total = int(raw)
                    except (TypeError, ValueError):
                        pass

            pages_fetched += 1
            results.extend(page_items)

            if len(results) >= 5000:
                warnings.append(
                    "Resultado parcial: limite de 5.000 registros atingido. "
                    "Use um período menor para obter dados completos."
                )
                return results, False, warnings, api_total, pages_fetched

            # Completion check (same logic as _resolve_pagination)
            n = len(page_items)
            if api_total is not None:
                is_done = ((page - 1) * size + n) >= api_total or n == 0
            else:
                is_done = n < size

            if is_done:
                return results, True, warnings, api_total, pages_fetched

            page += 1
            # Throttle between pages — not before first request
            await asyncio.sleep(0.15)

        warnings.append(f"Resultado parcial: limite de {max_pages} páginas atingido.")
        return results, False, warnings, api_total, pages_fetched

    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Conta Azul*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"Você será direcionado para autorizar o StackPilot "
            f"a acessar seu ERP Conta Azul."
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Validate Conta Azul credentials by making a lightweight API call."""
        headers = self._get_headers(credentials)
        try:
            with httpx.Client() as client:
                response = client.get(
                    f"{self.BASE_URL}/v1/conta-financeira",
                    headers=headers,
                    params={"pagina": 1, "tamanho_pagina": 10},
                    timeout=10.0,
                )
                return response.status_code == 200
        except Exception:
            return False
