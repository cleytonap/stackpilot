"""
Asaas Agent - Integração com API do Asaas

Documentação oficial: https://docs.asaas.com/reference/
"""

import httpx
import time
from typing import Dict, Any
from .base import BaseAgent, AgentResponse


class AsaasAgent(BaseAgent):
    """
    Agent especializado na API do Asaas.
    
    Suporta operações de:
    - Gestão de clientes
    - Cobranças e pagamentos
    - Consulta de saldo
    - Faturas
    """
    
    name = "asaas"
    display_name = "Asaas"
    description = "Gerenciamento de cobranças, clientes e pagamentos via Asaas"
    version = "1.0.0"
    auth_type = "api_key"
    category = "payment"
    instructions = "Acesse app.asaas.com → Configurações → Integrações → API Key"
    docs_url = "https://docs.asaas.com/reference/"
    
    BASE_URL = "https://www.asaas.com/api/v3"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente Asaas"""
        return {
            "actions": {
                "list_customers": {
                    "category": "read",
                    "description": "Lista clientes cadastrados",
                    "parameters": {
                        "dateCreated_gte": "Data início (YYYY-MM-DD) - opcional",
                        "dateCreated_lte": "Data fim (YYYY-MM-DD) - opcional",
                        "limit": "Limite de resultados (default: 10, max: 100)",
                        "offset": "Offset para paginação"
                    },
                    "returns": "Lista de clientes com id, name, email, cpfCnpj",
                    "examples": [
                        "Quantos clientes tenho?",
                        "Liste meus clientes cadastrados este mês",
                        "Mostre os últimos 20 clientes"
                    ]
                },
                "get_customer": {
                    "category": "read",
                    "description": "Busca detalhes de um cliente específico",
                    "parameters": {
                        "id": "ID do cliente (obrigatório)"
                    },
                    "returns": "Dados completos do cliente",
                    "examples": [
                        "Mostre detalhes do cliente X",
                        "Busque informações do cliente Y"
                    ]
                },
                "list_payments": {
                    "category": "read",
                    "description": "Lista pagamentos/cobranças",
                    "parameters": {
                        "status": "PENDING | CONFIRMED | RECEIVED | OVERDUE - opcional",
                        "dateCreated_gte": "Data início - opcional",
                        "dateCreated_lte": "Data fim - opcional",
                        "customer": "ID do cliente - opcional",
                        "limit": "Limite de resultados"
                    },
                    "returns": "Lista de pagamentos com valor, status, data",
                    "examples": [
                        "Mostre pagamentos confirmados hoje",
                        "Qual minha receita desta semana?",
                        "Liste cobranças pendentes",
                        "Pagamentos do cliente X"
                    ]
                },
                "get_payment": {
                    "category": "read",
                    "description": "Busca detalhes de um pagamento específico",
                    "parameters": {
                        "id": "ID do pagamento (obrigatório)"
                    },
                    "returns": "Dados completos do pagamento",
                    "examples": [
                        "Mostre detalhes do pagamento ABC",
                        "Status do pagamento XYZ"
                    ]
                },
                "get_balance": {
                    "category": "read",
                    "description": "Retorna saldo atual da conta",
                    "parameters": {},
                    "returns": "Saldo disponível e saldo a receber",
                    "examples": [
                        "Qual meu saldo?",
                        "Quanto tenho disponível?",
                        "Mostre meu saldo atual"
                    ]
                },
                "get_statistics": {
                    "category": "read",
                    "description": "Retorna totais agregados de cobranças (soma de valores por status/tipo). Use para resumos financeiros, não para listar cobranças individuais.",
                    "parameters": {
                        "status": "PENDING | RECEIVED | CONFIRMED | OVERDUE - opcional",
                        "billingType": "BOLETO | CREDIT_CARD | PIX - opcional"
                    },
                    "returns": "Totais agregados: valor total e contagem de cobranças conforme filtros",
                    "examples": [
                        "Como estamos de vendas esse mês?",
                        "Quanto tenho a receber no total?",
                        "Resumo financeiro da conta",
                        "Qual o total recebido via PIX?"
                    ]
                },
                "list_invoices": {
                    "category": "read",
                    "description": "Lista faturas emitidas",
                    "parameters": {
                        "status": "PENDING | PAID | CANCELED - opcional",
                        "customer": "ID do cliente - opcional",
                        "dateCreated_gte": "Data início - opcional",
                        "dateCreated_lte": "Data fim - opcional",
                        "limit": "Limite de resultados (default: 10)"
                    },
                    "returns": "Lista de faturas com valor, status, itens",
                    "examples": [
                        "Liste minhas faturas",
                        "Mostre faturas pendentes",
                        "Faturas do cliente X"
                    ]
                },
                "get_invoice": {
                    "category": "read",
                    "description": "Busca detalhes de uma fatura específica",
                    "parameters": {
                        "id": "ID da fatura (obrigatório)"
                    },
                    "returns": "Dados completos da fatura",
                    "examples": [
                        "Detalhes da fatura ABC",
                        "Mostre a fatura XYZ"
                    ]
                },
                "create_customer": {
                    "category": "create",
                    "description": "Cria um novo cliente",
                    "parameters": {
                        "name": "Nome do cliente (obrigatório)",
                        "cpfCnpj": "CPF ou CNPJ (obrigatório)",
                        "email": "Email - opcional",
                        "phone": "Telefone - opcional",
                        "mobilePhone": "Celular - opcional",
                        "postalCode": "CEP - opcional",
                        "address": "Endereço - opcional",
                        "addressNumber": "Número - opcional",
                        "complement": "Complemento - opcional",
                        "province": "Bairro - opcional",
                        "externalReference": "Referência externa - opcional",
                        "notificationDisabled": "Desabilitar notificações (true/false) - opcional"
                    },
                    "returns": "Dados do cliente criado com ID",
                    "examples": [
                        "Crie um cliente João Silva CPF 12345678901",
                        "Cadastre o cliente Maria CNPJ 12345678000199 email maria@email.com",
                        "Adicione cliente Pedro cpf 98765432100 telefone 11999998888"
                    ]
                },
                "cancel_payment": {
                    "category": "modify",
                    "description": "Cancela/remove uma cobrança pendente ou vencida",
                    "parameters": {
                        "id": "ID da cobrança a cancelar (obrigatório)"
                    },
                    "returns": "Dados da cobrança cancelada com status atualizado",
                    "examples": [
                        "Cancele a cobrança pay_123",
                        "Remova essa cobrança pendente",
                        "Cancele a última cobrança"
                    ]
                },
                "create_payment": {
                    "category": "create",
                    "description": "Cria uma nova cobrança",
                    "parameters": {
                        "customer": "ID do cliente (obrigatório)",
                        "billingType": "BOLETO | CREDIT_CARD | PIX (obrigatório)",
                        "value": "Valor da cobrança (obrigatório)",
                        "dueDate": "Data de vencimento YYYY-MM-DD (obrigatório)",
                        "description": "Descrição da cobrança - opcional",
                        "externalReference": "Referência externa - opcional",
                        "installmentCount": "Número de parcelas - opcional",
                        "installmentValue": "Valor de cada parcela - opcional",
                        "discount": "Desconto (objeto com value, dueDateLimitDays) - opcional",
                        "interest": "Juros (objeto com value) - opcional",
                        "fine": "Multa (objeto com value) - opcional"
                    },
                    "returns": "Dados da cobrança criada com ID e link de pagamento",
                    "examples": [
                        "Crie uma cobrança de R$100 para o cliente cus_123 vencendo em 2024-12-31 via PIX",
                        "Gere um boleto de 500 reais para cus_456 vencimento 2024-12-15",
                        "Criar cobrança PIX de R$250 para cliente cus_789 vencendo amanhã"
                    ]
                }
            },
            "data_types": {
                "customer": ["id", "name", "email", "cpfCnpj", "mobilePhone", "address"],
                "payment": ["id", "value", "status", "dueDate", "customer", "description", "billingType", "invoiceUrl"],
                "invoice": ["id", "customer", "value", "status", "dueDate", "items", "invoiceNumber"]
            }
        }
    
    # Maps schema-safe param names back to Asaas API query param format
    _PARAM_KEY_MAP = {
        "dateCreated_gte": "dateCreated[ge]",
        "dateCreated_lte": "dateCreated[le]",
    }

    def _map_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Converte nomes de parâmetros do schema para o formato da API do Asaas."""
        return {
            self._PARAM_KEY_MAP.get(k, k): v
            for k, v in params.items()
        }

    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        """Executa ação na API do Asaas"""
        import logging
        logger = logging.getLogger(__name__)

        logger.info(f"[{self.name}] Executing action: {action}")
        logger.info(f"[{self.name}] Params: {params}")

        # Converte nomes de parâmetros para formato da API
        params = self._map_params(params)
        
        start_time = time.time()
        api_key = credentials.get("api_key")
        
        if not api_key:
            return AgentResponse(
                success=False,
                error="API key do Asaas não encontrada. Configure em Credenciais.",
                agent_name=self.name
            )
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {
                    "access_token": api_key,
                    "Content-Type": "application/json"
                }
                
                # Roteamento de ações
                if action == "list_customers":
                    url = f"{self.BASE_URL}/customers"
                    response = await client.get(url, headers=headers, params=params)
                    
                elif action == "get_customer":
                    customer_id = params.get("id")
                    if not customer_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_customer",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/customers/{customer_id}"
                    response = await client.get(url, headers=headers)
                    
                elif action == "list_payments":
                    url = f"{self.BASE_URL}/payments"
                    response = await client.get(url, headers=headers, params=params)
                    
                elif action == "get_payment":
                    payment_id = params.get("id")
                    if not payment_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_payment",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/payments/{payment_id}"
                    response = await client.get(url, headers=headers)
                
                elif action == "get_balance":
                    url = f"{self.BASE_URL}/finance/getCurrentBalance"
                    response = await client.get(url, headers=headers)
                elif action == "get_statistics":
                    # Endpoint dedicado de totais agregados: GET /v3/finance/payment/statistics
                    # Retorna soma de valores por status/tipo — diferente de list_payments
                    # que retorna registros individuais.
                    url = f"{self.BASE_URL}/finance/payment/statistics"
                    response = await client.get(url, headers=headers, params=params)

                elif action == "list_invoices":
                    url = f"{self.BASE_URL}/invoices"
                    response = await client.get(url, headers=headers, params=params)
                
                elif action == "get_invoice":
                    invoice_id = params.get("id")
                    if not invoice_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para get_invoice",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/invoices/{invoice_id}"
                    response = await client.get(url, headers=headers)
                elif action == "cancel_payment":
                    payment_id = params.get("id")
                    if not payment_id:
                        return AgentResponse(
                            success=False,
                            error="Parâmetro 'id' é obrigatório para cancelar cobrança",
                            agent_name=self.name
                        )
                    url = f"{self.BASE_URL}/payments/{payment_id}"
                    response = await client.delete(url, headers=headers)

                #TODO: Não permitir criar cliente com mesmo cpfCnpj
                elif action == "create_customer":
                    # Validar campos obrigatórios
                    name = params.get("name")
                    cpf_cnpj = params.get("cpfCnpj")
                    
                    if not name or not cpf_cnpj:
                        return AgentResponse(
                            success=False,
                            error="Parâmetros 'name' e 'cpfCnpj' são obrigatórios para criar cliente",
                            agent_name=self.name
                        )
                    
                    url = f"{self.BASE_URL}/customers"
                    # Filtrar apenas parâmetros válidos para a API
                    valid_params = {
                        k: v for k, v in params.items() 
                        if v is not None and k in [
                            "name", "cpfCnpj", "email", "phone", "mobilePhone",
                            "postalCode", "address", "addressNumber", "complement",
                            "province", "externalReference", "notificationDisabled",
                            "additionalEmails", "municipalInscription", "stateInscription",
                            "observations", "groupName"
                        ]
                    }
                    response = await client.post(url, headers=headers, json=valid_params)
                
                elif action == "create_payment":
                    # Validar campos obrigatórios
                    customer = params.get("customer")
                    billing_type = params.get("billingType")
                    value = params.get("value")
                    due_date = params.get("dueDate")
                    
                    if not all([customer, billing_type, value, due_date]):
                        return AgentResponse(
                            success=False,
                            error="Parâmetros 'customer', 'billingType', 'value' e 'dueDate' são obrigatórios para criar cobrança",
                            agent_name=self.name
                        )
                    
                    url = f"{self.BASE_URL}/payments"
                    # Filtrar apenas parâmetros válidos para a API
                    valid_params = {
                        k: v for k, v in params.items()
                        if v is not None and k in [
                            "customer", "billingType", "value", "dueDate", "description",
                            "externalReference", "installmentCount", "installmentValue",
                            "discount", "interest", "fine", "postalService"
                        ]
                    }
                    response = await client.post(url, headers=headers, json=valid_params)
                    
                else:
                    return AgentResponse(
                        success=False,
                        error=f"Ação '{action}' não é suportada pelo {self.display_name}",
                        agent_name=self.name
                    )
                
                # Verificar resposta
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
            error_msg = f"Erro HTTP {e.response.status_code}"
            try:
                error_data = e.response.json()
                if "errors" in error_data:
                    error_msg += f": {error_data['errors']}"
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
                error="Timeout ao conectar com a API do Asaas. Tente novamente.",
                agent_name=self.name
            )
            
        except Exception as e:
            logger.error(f"[{self.name}] Exception: {str(e)}", exc_info=True)
            return AgentResponse(
                success=False,
                error=f"Erro inesperado: {str(e)}",
                agent_name=self.name
            )
    
    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Asaas*, acesse o link abaixo e cole sua API Key:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter a API Key:*\n"
            f"1. Entre em app.asaas.com\n"
            f"2. Configurações → Integrações → API Key\n"
            f"3. Copie e cole no link acima"
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """
        Valida API key fazendo uma chamada de teste.

        Usa o endpoint de saldo por ser leve e rápido.
        """
        api_key = credentials.get("api_key")
        if not api_key:
            return False
        
        try:
            response = httpx.get(
                f"{self.BASE_URL}/finance/getCurrentBalance",
                headers={"access_token": api_key},
                timeout=5.0
            )
            return response.status_code == 200
        except:
            return False
    
    def get_rate_limits(self) -> Dict[str, int]:
        """Rate limits do Asaas"""
        return {
            "requests_per_minute": 100,  # Asaas permite bastante
            "requests_per_hour": 5000
        }
