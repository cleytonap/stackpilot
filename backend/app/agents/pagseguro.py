"""
PagSeguro/PagBank Agent - Integração com API do PagSeguro

Documentação oficial: https://dev.pagbank.uol.com.br/reference
"""

import httpx
import json
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from .base import BaseAgent, AgentResponse

# PagBank OAuth2 endpoints — sandbox when DEBUG=True
def _pagseguro_token_url() -> str:
    from app.core.config import settings
    return (
        "https://sandbox.api.pagseguro.com/oauth2/token"
        if settings.DEBUG
        else "https://api.pagseguro.com/oauth2/token"
    )


class PagSeguroAgent(BaseAgent):
    """
    Agent especializado na API do PagSeguro/PagBank.

    Suporta operações de:
    - Consulta de saldo
    - Listagem de transações/vendas
    - Criar cobranças (boleto, PIX, cartão)
    - Gestão de clientes
    - Consultar pedidos
    - Assinaturas e reembolsos
    """

    name = "pagseguro"
    display_name = "PagSeguro/PagBank"
    description = "Gerenciamento de pagamentos, cobranças e vendas via PagSeguro/PagBank"
    version = "1.1.0"
    category = "payment"
    docs_url = "https://dev.pagbank.uol.com.br/reference"

    @property
    def BASE_URL(self) -> str:  # type: ignore[override]
        from app.core.config import settings
        return (
            "https://sandbox.api.pagseguro.com"
            if settings.DEBUG
            else "https://api.pagseguro.com"
        )

    @property
    def auth_type(self) -> str:
        """Returns 'oauth' if PagBank OAuth credentials are configured, else 'api_key'."""
        from app.core.config import settings
        return "oauth" if getattr(settings, "PAGSEGURO_CLIENT_ID", "") else "api_key"

    @property
    def instructions(self) -> str:
        if self.auth_type == "oauth":
            return "Clique em 'Conectar com PagBank' para autorizar o acesso"
        return "Acesse Vendas → Integrações → Gerar Token no painel PagBank"

    # --- OAuth helpers ---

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
        """Refresh PagBank OAuth token. Returns updated credentials dict or None on failure."""
        from app.core.config import settings
        token_data = self._parse_token_data(credentials)
        if not token_data:
            return None

        refresh_token = token_data.get("refresh_token")
        if not refresh_token:
            return None

        token_url = _pagseguro_token_url()
        logger.info(f"[PagBank/Agent] Token refresh → POST {token_url}")
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    token_url,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": settings.PAGSEGURO_CLIENT_ID,
                        "client_secret": settings.PAGSEGURO_CLIENT_SECRET,
                        "refresh_token": refresh_token,
                    },
                )
                logger.info(
                    f"[PagBank/Agent] Token refresh ← status={response.status_code} | "
                    f"body={response.text[:300]}"
                )
                if response.status_code != 200:
                    return None
                new_tokens = response.json()

            token_data["access_token"] = new_tokens["access_token"]
            token_data["expires_at"] = (
                datetime.utcnow() + timedelta(seconds=new_tokens.get("expires_in", 3600))
            ).isoformat()
            if new_tokens.get("refresh_token"):
                token_data["refresh_token"] = new_tokens["refresh_token"]

            return {"api_key": json.dumps(token_data)}
        except Exception as e:
            logger.error(f"[PagBank/Agent] Token refresh exception: {e}", exc_info=True)
            return None
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente PagSeguro"""
        return {
            "actions": {
                "get_balance": {
                    "category": "read",
                    "description": "Retorna saldo atual da conta PagSeguro",
                    "parameters": {},
                    "returns": "Saldo disponível e bloqueado",
                    "examples": [
                        "Qual meu saldo no PagSeguro?",
                        "Quanto tenho disponível no PagBank?",
                        "Mostre meu saldo PagSeguro"
                    ]
                },
                "list_transactions": {
                    "category": "read",
                    "description": "Lista transações/vendas realizadas",
                    "parameters": {
                        "reference_id": "ID de referência externa - opcional",
                        "created_at_start": "Data início (YYYY-MM-DDTHH:mm:ss) - opcional",
                        "created_at_end": "Data fim (YYYY-MM-DDTHH:mm:ss) - opcional",
                        "status": "PAID | WAITING | CANCELED | DECLINED - opcional",
                        "limit": "Limite de resultados (default: 20, max: 100)"
                    },
                    "returns": "Lista de transações com valor, status, data",
                    "examples": [
                        "Liste minhas vendas de hoje no PagSeguro",
                        "Mostre transações do PagBank desta semana",
                        "Quais vendas recebi hoje no PagSeguro?",
                        "Transações pendentes no PagBank"
                    ]
                },
                "get_transaction": {
                    "category": "read",
                    "description": "Busca detalhes de uma transação específica",
                    "parameters": {
                        "id": "ID da transação/charge (obrigatório)"
                    },
                    "returns": "Dados completos da transação",
                    "examples": [
                        "Detalhes da transação CHAR_123 no PagSeguro",
                        "Status da venda XYZ no PagBank"
                    ]
                },
                "list_orders": {
                    "category": "read",
                    "description": "Lista pedidos/orders",
                    "parameters": {
                        "reference_id": "ID de referência - opcional",
                        "status": "PAID | AUTHORIZED | WAITING - opcional",
                        "limit": "Limite de resultados"
                    },
                    "returns": "Lista de pedidos com itens e valores",
                    "examples": [
                        "Liste meus pedidos do PagSeguro",
                        "Pedidos pagos hoje no PagBank"
                    ]
                },
                "get_order": {
                    "category": "read",
                    "description": "Busca detalhes de um pedido específico",
                    "parameters": {
                        "id": "ID do pedido (obrigatório)"
                    },
                    "returns": "Dados completos do pedido",
                    "examples": [
                        "Detalhes do pedido ORDE_ABC no PagSeguro"
                    ]
                },
                "create_order": {
                    "category": "create",
                    "description": "Cria um novo pedido/cobrança",
                    "parameters": {
                        "reference_id": "ID de referência externa (obrigatório)",
                        "customer_name": "Nome do cliente (obrigatório)",
                        "customer_email": "Email do cliente (obrigatório)",
                        "customer_tax_id": "CPF/CNPJ do cliente (obrigatório)",
                        "item_name": "Nome do item/produto (obrigatório)",
                        "item_quantity": "Quantidade (default: 1)",
                        "item_unit_amount": "Valor unitário em centavos (obrigatório)",
                        "payment_method": "BOLETO | PIX | CREDIT_CARD (obrigatório)",
                        "due_date": "Data vencimento para boleto (YYYY-MM-DD) - opcional"
                    },
                    "returns": "Dados do pedido criado com link de pagamento",
                    "examples": [
                        "Crie uma cobrança PIX de R$100 no PagSeguro para João cpf 12345678901",
                        "Gere um boleto de R$200 no PagBank para Maria email maria@email.com",
                        "Criar cobrança de R$150 no PagSeguro via PIX"
                    ]
                },
                "create_pix_charge": {
                    "category": "create",
                    "description": "Cria cobrança PIX direta (QR Code)",
                    "parameters": {
                        "amount": "Valor em centavos (obrigatório)",
                        "description": "Descrição do pagamento - opcional",
                        "expiration_seconds": "Tempo de expiração em segundos (default: 3600)"
                    },
                    "returns": "QR Code e código PIX para pagamento",
                    "examples": [
                        "Gere um QR Code PIX de R$50 no PagSeguro",
                        "Criar PIX de R$100 no PagBank"
                    ]
                },
                "list_customers": {
                    "category": "read",
                    "description": "Lista clientes cadastrados",
                    "parameters": {
                        "tax_id": "CPF/CNPJ para filtrar - opcional",
                        "email": "Email para filtrar - opcional",
                        "limit": "Limite de resultados"
                    },
                    "returns": "Lista de clientes",
                    "examples": [
                        "Liste meus clientes do PagSeguro",
                        "Busque cliente com CPF 12345678901 no PagBank"
                    ]
                },
                "get_daily_summary": {
                    "category": "read",
                    "description": "Retorna resumo das vendas do dia",
                    "parameters": {
                        "date": "Data (YYYY-MM-DD) - opcional, default: hoje"
                    },
                    "returns": "Total de vendas, quantidade, ticket médio",
                    "examples": [
                        "Resumo de vendas de hoje no PagSeguro",
                        "Como foram as vendas ontem no PagBank?",
                        "Total de vendas do dia no PagSeguro"
                    ]
                },
                "create_refund": {
                    "category": "modify",
                    "description": "Cancela/estorna uma cobrança (reembolso total ou parcial)",
                    "parameters": {
                        "charge_id": "ID da cobrança (obrigatório)",
                        "amount": "Valor do reembolso em centavos — opcional para reembolso total"
                    },
                    "returns": "Status do cancelamento/estorno",
                    "examples": [
                        "Faz reembolso da cobrança CHAR_ABC123",
                        "Reembolsa R$50 da cobrança CHAR_XYZ",
                        "Estorna a cobrança CHAR_456"
                    ]
                },
                "list_subscriptions": {
                    "category": "read",
                    "description": "Lista assinaturas/planos recorrentes",
                    "parameters": {
                        "status": "ACTIVE | SUSPENDED | CANCELED - opcional",
                        "limit": "Limite de resultados (default: 20)"
                    },
                    "returns": "Lista de assinaturas com valor, status, próximo vencimento",
                    "examples": [
                        "Quantas assinaturas ativas tenho no PagBank?",
                        "Mostre minhas assinaturas",
                        "Assinaturas suspensas no PagSeguro"
                    ]
                },
                "get_subscription": {
                    "category": "read",
                    "description": "Busca detalhes de uma assinatura específica",
                    "parameters": {
                        "id": "ID da assinatura (obrigatório)"
                    },
                    "returns": "Dados completos da assinatura",
                    "examples": [
                        "Detalhes da assinatura SUB_123",
                        "Status da assinatura ABC no PagBank"
                    ]
                },
                "get_account_info": {
                    "category": "read",
                    "description": "Retorna informações da conta PagBank (requer scope accounts.read no OAuth)",
                    "parameters": {},
                    "returns": "Dados cadastrais da conta PagBank",
                    "examples": [
                        "Qual é meu status de conta PagBank?",
                        "Dados da minha conta PagSeguro",
                        "Informações da conta"
                    ]
                }
            },
            "data_types": {
                "transaction": ["id", "reference_id", "status", "amount", "created_at", "paid_at"],
                "order": ["id", "reference_id", "customer", "items", "charges", "status"],
                "charge": ["id", "status", "amount", "payment_method", "paid_at"],
                "customer": ["id", "name", "email", "tax_id", "phones"]
            }
        }
    
    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        """Executa ação na API do PagSeguro"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[PagBank/API] → action={action} | params={params} | base_url={self.BASE_URL}")
        
        start_time = time.time()
        raw = credentials.get("api_key", "")

        # Support OAuth tokens stored as JSON {"access_token": "..."}
        token_data = self._parse_token_data(credentials)
        api_key = token_data["access_token"] if token_data else raw

        if not api_key:
            return AgentResponse(
                success=False,
                error="Token do PagSeguro não encontrado. Configure em Credenciais.",
                agent_name=self.name
            )
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "x-api-version": "4.0"
                }
                
                # Roteamento de ações
                if action == "get_balance":
                    # Endpoint de saldo
                    url = f"{self.BASE_URL}/instant-payments/balance"
                    response = await client.get(url, headers=headers)
                    
                elif action == "list_transactions":
                    url = f"{self.BASE_URL}/charges"
                    query_params = self._build_query_params(params, [
                        "reference_id", "status", "limit", "offset"
                    ])
                    # Filtros de data
                    if params.get("created_at_start"):
                        query_params["created_at[gte]"] = params["created_at_start"]
                    if params.get("created_at_end"):
                        query_params["created_at[lte]"] = params["created_at_end"]
                    
                    response = await client.get(url, headers=headers, params=query_params)
                    
                elif action == "get_transaction":
                    charge_id = params.get("id")
                    if not charge_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_transaction",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/charges/{charge_id}"
                    response = await client.get(url, headers=headers)
                    
                elif action == "list_orders":
                    url = f"{self.BASE_URL}/orders"
                    query_params = self._build_query_params(params, [
                        "reference_id", "status", "limit", "offset"
                    ])
                    response = await client.get(url, headers=headers, params=query_params)
                    
                elif action == "get_order":
                    order_id = params.get("id")
                    if not order_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_order",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/orders/{order_id}"
                    response = await client.get(url, headers=headers)
                    
                elif action == "create_order":
                    # Validar campos obrigatórios
                    required = ["reference_id", "customer_name", "customer_email", 
                               "customer_tax_id", "item_name", "item_unit_amount", "payment_method"]
                    missing = [f for f in required if not params.get(f)]
                    if missing:
                        return AgentResponse(
                            success=False,
                            error=f"Parâmetros obrigatórios faltando: {', '.join(missing)}",
                            agent_name=self.name
                        )
                    
                    # Montar payload do pedido
                    order_data = self._build_order_payload(params)
                    url = f"{self.BASE_URL}/orders"
                    response = await client.post(url, headers=headers, json=order_data)
                    
                elif action == "create_pix_charge":
                    amount = params.get("amount")
                    if not amount:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'amount' (valor em centavos) é obrigatório",
                            agent_name=self.name
                        )
                    
                    pix_data = {
                        "calendar": {
                            "expiration": params.get("expiration_seconds", 3600)
                        },
                        "value": {
                            "original": str(int(amount) / 100)  # Converter centavos para reais
                        },
                        "key": "random"  # Usar chave aleatória do PagBank
                    }
                    if params.get("description"):
                        pix_data["additionalInformation"] = [
                            {"name": "Descricao", "value": params["description"]}
                        ]
                    
                    url = f"{self.BASE_URL}/instant-payments/cob"
                    response = await client.post(url, headers=headers, json=pix_data)
                    
                elif action == "list_customers":
                    # PagSeguro não tem endpoint direto de listagem de clientes
                    # Vamos buscar através de orders/charges
                    url = f"{self.BASE_URL}/orders"
                    query_params = {"limit": params.get("limit", 20)}
                    response = await client.get(url, headers=headers, params=query_params)
                    
                    # Extrair clientes únicos
                    if response.status_code == 200:
                        orders_data = response.json()
                        customers = {}
                        for order in orders_data.get("orders", []):
                            customer = order.get("customer", {})
                            if customer.get("tax_id"):
                                tax_id = customer["tax_id"]
                                if tax_id not in customers:
                                    customers[tax_id] = customer
                        
                        execution_time = int((time.time() - start_time) * 1000)
                        return AgentResponse(
                            success=True,
                            data={"customers": list(customers.values()), "total": len(customers)},
                            agent_name=self.name,
                            execution_time_ms=execution_time,
                            metadata={"action": action, "source": "derived_from_orders"}
                        )
                    
                elif action == "get_daily_summary":
                    from datetime import datetime, timedelta
                    
                    date_str = params.get("date")
                    if date_str:
                        target_date = datetime.strptime(date_str, "%Y-%m-%d")
                    else:
                        target_date = datetime.now()
                    
                    start_of_day = target_date.replace(hour=0, minute=0, second=0)
                    end_of_day = target_date.replace(hour=23, minute=59, second=59)
                    
                    url = f"{self.BASE_URL}/charges"
                    query_params = {
                        "created_at[gte]": start_of_day.isoformat(),
                        "created_at[lte]": end_of_day.isoformat(),
                        "status": "PAID",
                        "limit": 100
                    }
                    response = await client.get(url, headers=headers, params=query_params)
                    
                    if response.status_code == 200:
                        data = response.json()
                        charges = data.get("charges", [])
                        
                        total_amount = sum(c.get("amount", {}).get("value", 0) for c in charges)
                        count = len(charges)
                        avg_ticket = total_amount / count if count > 0 else 0
                        
                        summary = {
                            "date": target_date.strftime("%Y-%m-%d"),
                            "total_sales": total_amount / 100,  # Em reais
                            "total_sales_formatted": f"R$ {total_amount / 100:,.2f}",
                            "transaction_count": count,
                            "average_ticket": avg_ticket / 100,
                            "average_ticket_formatted": f"R$ {avg_ticket / 100:,.2f}"
                        }
                        
                        execution_time = int((time.time() - start_time) * 1000)
                        return AgentResponse(
                            success=True,
                            data=summary,
                            agent_name=self.name,
                            execution_time_ms=execution_time,
                            metadata={"action": action}
                        )
                    
                elif action == "create_refund":
                    charge_id = params.get("charge_id")
                    if not charge_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'charge_id' é obrigatório para create_refund",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/charges/{charge_id}/cancel"
                    payload: Dict[str, Any] = {}
                    if params.get("amount"):
                        payload["amount"] = {"value": int(params["amount"])}
                    response = await client.post(url, headers=headers, json=payload)

                elif action == "list_subscriptions":
                    url = f"{self.BASE_URL}/subscriptions"
                    query_params = {}
                    if params.get("status"):
                        query_params["status"] = params["status"]
                    query_params["limit"] = params.get("limit", 20)
                    response = await client.get(url, headers=headers, params=query_params)

                elif action == "get_subscription":
                    sub_id = params.get("id")
                    if not sub_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_subscription",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/subscriptions/{sub_id}"
                    response = await client.get(url, headers=headers)

                elif action == "get_account_info":
                    url = f"{self.BASE_URL}/accounts/me"
                    response = await client.get(url, headers=headers)

                else:
                    return AgentResponse(
                        success=False,
                        error=f"Ação '{action}' não é suportada pelo {self.display_name}",
                        agent_name=self.name
                    )
                
                # Verificar resposta
                logger.info(
                    f"[PagBank/API] {action} ← status={response.status_code} | "
                    f"url={response.url} | body={response.text[:500]}"
                )
                response.raise_for_status()
                data = response.json()

                execution_time = int((time.time() - start_time) * 1000)

                return AgentResponse(
                    success=True,
                    data=data,
                    agent_name=self.name,
                    execution_time_ms=execution_time,
                    metadata={
                        "api_url": str(response.url),
                        "status_code": response.status_code,
                        "action": action
                    }
                )

        except httpx.HTTPStatusError as e:
            logger.error(
                f"[PagBank/API] {action} HTTP error ← status={e.response.status_code} | "
                f"url={e.request.url} | body={e.response.text[:500]}"
            )
            error_msg = f"Erro HTTP {e.response.status_code}"
            try:
                error_data = e.response.json()
                if "error_messages" in error_data:
                    error_msg += f": {error_data['error_messages']}"
                elif "message" in error_data:
                    error_msg += f": {error_data['message']}"
            except:
                error_msg += f": {e.response.text}"

            return AgentResponse(
                success=False,
                error=error_msg,
                agent_name=self.name,
                metadata={"status_code": e.response.status_code}
            )
            
        except httpx.TimeoutException:
            logger.error(f"[{self.name}] Timeout error")
            return AgentResponse(
                success=False,
                error="Timeout ao conectar com a API do PagSeguro. Tente novamente.",
                agent_name=self.name
            )
            
        except Exception as e:
            logger.error(f"[{self.name}] Exception: {str(e)}", exc_info=True)
            return AgentResponse(
                success=False,
                error=f"Erro inesperado: {str(e)}",
                agent_name=self.name
            )
    
    def _build_query_params(self, params: Dict[str, Any], allowed_keys: list) -> Dict[str, Any]:
        """Constrói parâmetros de query apenas com chaves permitidas"""
        return {k: v for k, v in params.items() if k in allowed_keys and v is not None}
    
    def _build_order_payload(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Constrói payload para criação de pedido"""
        # Valor do item (assumindo centavos)
        item_amount = int(params["item_unit_amount"])
        quantity = int(params.get("item_quantity", 1))
        
        payload = {
            "reference_id": params["reference_id"],
            "customer": {
                "name": params["customer_name"],
                "email": params["customer_email"],
                "tax_id": params["customer_tax_id"].replace(".", "").replace("-", "").replace("/", "")
            },
            "items": [
                {
                    "reference_id": f"item_{params['reference_id']}",
                    "name": params["item_name"],
                    "quantity": quantity,
                    "unit_amount": item_amount
                }
            ]
        }
        
        # Adicionar cobrança conforme método de pagamento
        payment_method = params["payment_method"].upper()
        charge = {
            "reference_id": f"charge_{params['reference_id']}",
            "amount": {
                "value": item_amount * quantity,
                "currency": "BRL"
            }
        }
        
        if payment_method == "BOLETO":
            charge["payment_method"] = {
                "type": "BOLETO",
                "boleto": {
                    "due_date": params.get("due_date", self._get_default_due_date()),
                    "instruction_lines": {
                        "line_1": "Pagamento via StackPilot",
                        "line_2": "Não receber após vencimento"
                    },
                    "holder": {
                        "name": params["customer_name"],
                        "tax_id": params["customer_tax_id"].replace(".", "").replace("-", "").replace("/", ""),
                        "email": params["customer_email"]
                    }
                }
            }
        elif payment_method == "PIX":
            charge["payment_method"] = {
                "type": "PIX"
            }
        elif payment_method == "CREDIT_CARD":
            charge["payment_method"] = {
                "type": "CREDIT_CARD",
                "installments": 1,
                "capture": True
            }
        
        payload["charges"] = [charge]
        
        return payload
    
    def _get_default_due_date(self) -> str:
        """Retorna data de vencimento padrão (7 dias)"""
        from datetime import datetime, timedelta
        return (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
    
    def get_setup_message(self, link: str) -> str:
        if self.auth_type == "oauth":
            return (
                f"Para conectar o *PagBank*, acesse o link abaixo e autorize o acesso:\n\n"
                f"🔗 {link}\n\n"
                f"_(Link seguro, válido por 30 min)_"
            )
        return (
            f"Para conectar o *PagSeguro*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter o Token:*\n"
            f"1. Entre em pagseguro.uol.com.br\n"
            f"2. Minha Conta → Preferências → Integrações\n"
            f"3. Copie o token e cole no link acima"
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida token/OAuth fazendo uma chamada de teste."""
        token_data = self._parse_token_data(credentials)
        api_key = token_data["access_token"] if token_data else credentials.get("api_key", "")
        if not api_key:
            return False

        try:
            response = httpx.get(
                f"{self.BASE_URL}/orders",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "x-api-version": "4.0"
                },
                params={"limit": 1},
                timeout=10.0
            )
            return response.status_code in [200, 204]
        except Exception:
            return False
    
    def get_rate_limits(self) -> Dict[str, int]:
        """Rate limits do PagSeguro"""
        return {
            "requests_per_minute": 60,
            "requests_per_hour": 1000
        }
