"""
Slack Agent - Integração com API do Slack

Documentação oficial: https://api.slack.com/
"""

import httpx
import time
from typing import Dict, Any
from .base import BaseAgent, AgentResponse


class SlackAgent(BaseAgent):
    """
    Agent especializado na API do Slack.
    
    Suporta operações de:
    - Envio de mensagens
    - Listagem de canais
    - Busca de mensagens
    - Informações de usuários
    """
    
    name = "slack"
    display_name = "Slack"
    description = "Envio de mensagens e integração com Slack workspace"
    version = "1.0.0"
    auth_type = "oauth"
    category = "communication"
    instructions = 'Clique em "Conectar com Slack" para autorizar o acesso ao seu workspace'
    docs_url = "https://developers.slack.com/docs/auth" # TODO: Implementar fluxo OAuth2 completo para Slack
    
    BASE_URL = "https://slack.com/api"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente Slack"""
        return {
            "actions": {
                "send_message": {
                    "category": "create",
                    "description": "Envia mensagem para um canal ou usuário",
                    "parameters": {
                        "channel": "Nome do canal (ex: #general) ou ID",
                        "text": "Texto da mensagem",
                        "thread_ts": "ID da thread (para respostas) - opcional"
                    },
                    "returns": "Confirmação de envio e timestamp da mensagem",
                    "examples": [
                        "Envie 'Hello World' para #general",
                        "Mande uma mensagem no #team dizendo que deploy foi feito",
                        "Avise no Slack que temos novos clientes"
                    ]
                },
                "list_channels": {
                    "category": "read",
                    "description": "Lista canais do workspace",
                    "parameters": {
                        "limit": "Limite de resultados (default: 100)",
                        "exclude_archived": "Excluir arquivados (default: true)"
                    },
                    "returns": "Lista de canais com nome, ID, membros",
                    "examples": [
                        "Quais canais existem?",
                        "Liste os canais do Slack",
                        "Mostre canais disponíveis"
                    ]
                },
                "search_messages": {
                    "category": "read",
                    "description": "Busca mensagens no workspace",
                    "parameters": {
                        "query": "Termo de busca",
                        "count": "Número de resultados (default: 20)",
                        "sort": "relevance ou timestamp"
                    },
                    "returns": "Mensagens que correspondem à busca",
                    "examples": [
                        "Busque mensagens com 'deploy' no último dia",
                        "Procure por 'bug' nos últimos 7 dias",
                        "Encontre mensagens sobre 'clientes'"
                    ]
                },
                "get_user_info": {
                    "category": "read",
                    "description": "Busca informações de um usuário",
                    "parameters": {
                        "user": "ID ou @ do usuário"
                    },
                    "returns": "Nome, email, status do usuário",
                    "examples": [
                        "Quem é @joao?",
                        "Informações do usuário X"
                    ]
                },
                "list_users": {
                    "category": "read",
                    "description": "Lista usuários do workspace",
                    "parameters": {
                        "limit": "Limite de resultados"
                    },
                    "returns": "Lista de usuários ativos",
                    "examples": [
                        "Quantas pessoas tem no workspace?",
                        "Liste os membros do Slack"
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
        """Executa ação na API do Slack"""
        
        start_time = time.time()
        token = credentials.get("bot_token")
        
        if not token:
            return AgentResponse(
                success=False,
                error="Token do Slack não encontrado. Configure um Bot Token em Credenciais.",
                agent_name=self.name
            )
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json"
                }
                
                # Roteamento de ações
                if action == "send_message":
                    url = f"{self.BASE_URL}/chat.postMessage"
                    response = await client.post(url, headers=headers, json={
                        "channel": params.get("channel"),
                        "text": params.get("text"),
                        "thread_ts": params.get("thread_ts")
                    })
                    
                elif action == "list_channels":
                    url = f"{self.BASE_URL}/conversations.list"
                    response = await client.get(url, headers=headers, params={
                        "limit": params.get("limit", 100),
                        "exclude_archived": params.get("exclude_archived", True)
                    })
                    
                elif action == "search_messages":
                    url = f"{self.BASE_URL}/search.messages"
                    response = await client.get(url, headers=headers, params=params)
                    
                elif action == "get_user_info":
                    url = f"{self.BASE_URL}/users.info"
                    response = await client.get(url, headers=headers, params={
                        "user": params.get("user")
                    })
                    
                elif action == "list_users":
                    url = f"{self.BASE_URL}/users.list"
                    response = await client.get(url, headers=headers, params={
                        "limit": params.get("limit", 100)
                    })
                    
                else:
                    return AgentResponse(
                        success=False,
                        error=f"Ação '{action}' não é suportada pelo {self.display_name}",
                        agent_name=self.name
                    )
                
                response.raise_for_status()
                data = response.json()
                
                # Slack retorna ok=true/false
                if not data.get("ok"):
                    return AgentResponse(
                        success=False,
                        error=f"Erro do Slack: {data.get('error', 'Desconhecido')}",
                        agent_name=self.name
                    )
                
                execution_time = int((time.time() - start_time) * 1000)
                
                return AgentResponse(
                    success=True,
                    data=data,
                    agent_name=self.name,
                    execution_time_ms=execution_time,
                    metadata={
                        "api_url": str(response.url),
                        "action": action
                    }
                )
                
        except httpx.HTTPStatusError as e:
            return AgentResponse(
                success=False,
                error=f"Erro HTTP {e.response.status_code}: {e.response.text}",
                agent_name=self.name
            )
            
        except Exception as e:
            return AgentResponse(
                success=False,
                error=f"Erro inesperado: {str(e)}",
                agent_name=self.name
            )
    
    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *Slack*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"Você será direcionado para autorizar o StackPilot "
            f"no seu workspace do Slack."
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida token do Slack"""
        token = credentials.get("bot_token")
        if not token:
            return False
        
        try:
            response = httpx.post(
                f"{self.BASE_URL}/auth.test",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5.0
            )
            data = response.json()
            return data.get("ok", False)
        except:
            return False
    
    def get_rate_limits(self) -> Dict[str, int]:
        """Rate limits do Slack"""
        return {
            "requests_per_minute": 60,  # Tier 2: 20+ requests/min
            "requests_per_hour": 3000
        }
