"""
Email Agent - Envio de emails via SendGrid ou AWS SES

Suporta múltiplos provedores de email.
"""

import httpx
import time
from typing import Dict, Any
from .base import BaseAgent, AgentResponse


class EmailAgent(BaseAgent):
    """
    Agent para envio de emails.
    
    Suporta:
    - SendGrid API
    - AWS SES (futuro)
    - SMTP genérico (futuro)
    """
    
    name = "email"
    display_name = "Email"
    description = "Envio de emails e notificações"
    version = "1.0.0"
    auth_type = "api_key"
    category = "communication"
    instructions = "Acesse Settings → API Keys no painel SendGrid"
    docs_url = "https://docs.sendgrid.com/"
    
    # SendGrid como provider padrão
    SENDGRID_URL = "https://api.sendgrid.com/v3/mail/send"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente Email"""
        return {
            "actions": {
                "send_email": {
                    "category": "create",
                    "description": "Envia um email",
                    "parameters": {
                        "to": "Email do destinatário",
                        "subject": "Assunto do email",
                        "body": "Corpo do email (pode ser HTML)",
                        "from_name": "Nome do remetente (opcional)",
                        "cc": "Cópia (opcional)",
                        "bcc": "Cópia oculta (opcional)"
                    },
                    "returns": "Confirmação de envio",
                    "examples": [
                        "Envie um email para cliente@empresa.com com os dados",
                        "Me envie por email a lista de pagamentos",
                        "Mande um relatório por email"
                    ]
                },
                "send_bulk_email": {
                    "category": "create",
                    "description": "Envia email para múltiplos destinatários",
                    "parameters": {
                        "to": "Lista de emails",
                        "subject": "Assunto",
                        "body": "Corpo do email"
                    },
                    "returns": "Confirmação de envios",
                    "examples": [
                        "Envie email para todos os clientes",
                        "Notifique o time por email"
                    ]
                }
            }
        }
    
    async def execute_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        """Executa ação de envio de email"""
        
        start_time = time.time()
        
        # Suporta múltiplos providers
        provider = credentials.get("provider", "sendgrid")
        
        if provider == "sendgrid":
            return await self._sendgrid_action(action, params, credentials)
        else:
            return AgentResponse(
                success=False,
                error=f"Provider '{provider}' não suportado ainda",
                agent_name=self.name
            )
    
    async def _sendgrid_action(
        self,
        action: str,
        params: Dict[str, Any],
        credentials: Dict[str, str]
    ) -> AgentResponse:
        """Executa ação via SendGrid"""
        
        start_time = time.time()
        api_key = credentials.get("api_key")
        from_email = credentials.get("from_email", "noreply@stackpilot.com")
        
        if not api_key:
            return AgentResponse(
                success=False,
                error="API key do SendGrid não encontrada",
                agent_name=self.name
            )
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                }
                
                if action == "send_email":
                    # Formatar payload do SendGrid
                    payload = {
                        "personalizations": [{
                            "to": [{"email": params.get("to")}],
                            "subject": params.get("subject", "Notificação StackPilot")
                        }],
                        "from": {
                            "email": from_email,
                            "name": params.get("from_name", "StackPilot")
                        },
                        "content": [{
                            "type": "text/html",
                            "value": params.get("body", "")
                        }]
                    }
                    
                    # Adicionar CC e BCC se fornecidos
                    if params.get("cc"):
                        payload["personalizations"][0]["cc"] = [{"email": params["cc"]}]
                    if params.get("bcc"):
                        payload["personalizations"][0]["bcc"] = [{"email": params["bcc"]}]
                    
                    response = await client.post(
                        self.SENDGRID_URL,
                        headers=headers,
                        json=payload
                    )
                    
                elif action == "send_bulk_email":
                    # Envio em lote
                    to_list = params.get("to", [])
                    if isinstance(to_list, str):
                        to_list = [to_list]
                    
                    payload = {
                        "personalizations": [{
                            "to": [{"email": email} for email in to_list],
                            "subject": params.get("subject", "Notificação StackPilot")
                        }],
                        "from": {
                            "email": from_email,
                            "name": params.get("from_name", "StackPilot")
                        },
                        "content": [{
                            "type": "text/html",
                            "value": params.get("body", "")
                        }]
                    }
                    
                    response = await client.post(
                        self.SENDGRID_URL,
                        headers=headers,
                        json=payload
                    )
                    
                else:
                    return AgentResponse(
                        success=False,
                        error=f"Ação '{action}' não é suportada pelo {self.display_name}",
                        agent_name=self.name
                    )
                
                # SendGrid retorna 202 Accepted em sucesso
                if response.status_code not in [200, 202]:
                    response.raise_for_status()
                
                execution_time = int((time.time() - start_time) * 1000)
                
                return AgentResponse(
                    success=True,
                    data={
                        "message": "Email enviado com sucesso",
                        "to": params.get("to"),
                        "subject": params.get("subject")
                    },
                    agent_name=self.name,
                    execution_time_ms=execution_time,
                    metadata={
                        "status_code": response.status_code,
                        "provider": "sendgrid"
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
                agent_name=self.name
            )
            
        except Exception as e:
            return AgentResponse(
                success=False,
                error=f"Erro inesperado: {str(e)}",
                agent_name=self.name
            )
    
    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """
        Valida credenciais de email.
        
        Para SendGrid, apenas verifica se a API key existe.
        Uma validação completa requer envio de email de teste.
        """
        provider = credentials.get("provider", "sendgrid")
        
        if provider == "sendgrid":
            api_key = credentials.get("api_key")
            return api_key is not None and len(api_key) > 0
        
        return False
    
    def get_rate_limits(self) -> Dict[str, int]:
        """Rate limits de email"""
        return {
            "requests_per_minute": 100,  # SendGrid free tier
            "requests_per_hour": 1000
        }
