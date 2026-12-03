"""
RD Station Marketing Agent - Integração com API do RD Station Marketing

Documentação oficial: https://developers.rdstation.com/pt-BR/reference/contacts
"""

import httpx
import time
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from .base import BaseAgent, AgentResponse


class RDStationMarketingAgent(BaseAgent):
    """
    Agent especializado na API do RD Station Marketing.
    
    Suporta operações de:
    - Gestão de leads/contatos
    - Eventos de conversão
    - Segmentações
    - Funis de marketing
    """
    
    name = "rdstation_marketing"
    display_name = "RD Station Marketing"
    description = "Automação de marketing, gestão de leads e eventos de conversão via RD Station Marketing"
    version = "1.0.0"
    auth_type = "api_key"  # Token de API privado
    category = "crm"
    instructions = "Acesse Configurações → API → Gerar Token Privado no RD Station Marketing"
    docs_url = "https://developers.rdstation.com/pt-BR/reference/contacts"
    
    BASE_URL = "https://api.rd.services"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente RD Station Marketing"""
        return {
            "actions": {
                "get_contact_by_email": {
                    "category": "read",
                    "description": "Busca um lead/contato pelo email",
                    "parameters": {
                        "email": "Email do contato (obrigatório)"
                    },
                    "returns": "Dados completos do lead incluindo tags, campos customizados e histórico",
                    "examples": [
                        "Busque o lead joao@email.com",
                        "Informações do contato maria@empresa.com",
                        "Qual o status do lead pedro@teste.com?"
                    ]
                },
                "get_contact_by_uuid": {
                    "category": "read",
                    "description": "Busca um lead/contato pelo UUID",
                    "parameters": {
                        "uuid": "UUID do contato (obrigatório)"
                    },
                    "returns": "Dados completos do lead",
                    "examples": [
                        "Busque detalhes do lead UUID abc-123"
                    ]
                },
                "update_contact": {
                    "category": "modify",
                    "description": "Atualiza dados de um lead existente pelo email",
                    "parameters": {
                        "email": "Email do contato (obrigatório)",
                        "name": "Nome - opcional",
                        "job_title": "Cargo - opcional",
                        "personal_phone": "Telefone pessoal - opcional",
                        "mobile_phone": "Celular - opcional",
                        "website": "Website - opcional",
                        "cf_custom_field": "Campos customizados (prefixo cf_) - opcional",
                        "tags": "Lista de tags a adicionar - opcional"
                    },
                    "returns": "Dados atualizados do lead",
                    "examples": [
                        "Atualize o cargo do lead joao@email.com para Gerente",
                        "Adicione tag 'cliente_vip' ao lead maria@empresa.com"
                    ]
                },
                "create_conversion": {
                    "category": "create",
                    "description": "Registra um evento de conversão para um lead",
                    "parameters": {
                        "email": "Email do lead (obrigatório)",
                        "conversion_identifier": "Identificador da conversão (obrigatório) - ex: newsletter, demo_request",
                        "name": "Nome do lead - opcional",
                        "company": "Empresa - opcional",
                        "job_title": "Cargo - opcional",
                        "phone": "Telefone - opcional",
                        "tags": "Lista de tags - opcional",
                        "cf_custom_field": "Campos customizados - opcional",
                        "traffic_source": "Origem do tráfego - opcional",
                        "traffic_medium": "Mídia do tráfego - opcional",
                        "traffic_campaign": "Campanha - opcional"
                    },
                    "returns": "Confirmação da conversão registrada",
                    "examples": [
                        "Registre conversão newsletter para joao@email.com",
                        "Crie lead maria@empresa.com com conversão demo_request",
                        "Lead pedro@teste.com solicitou contato comercial"
                    ]
                },
                "list_segmentations": {
                    "category": "read",
                    "description": "Lista segmentações de leads disponíveis",
                    "parameters": {},
                    "returns": "Lista de segmentações com nome, quantidade de leads e status",
                    "examples": [
                        "Quais segmentações tenho?",
                        "Liste minhas listas de leads",
                        "Mostre segmentos de marketing"
                    ]
                },
                "get_segmentation_contacts": {
                    "category": "read",
                    "description": "Lista leads de uma segmentação específica",
                    "parameters": {
                        "segmentation_id": "ID da segmentação (obrigatório)",
                        "page": "Página (default: 1)",
                        "page_size": "Tamanho da página (default: 25, max: 125)"
                    },
                    "returns": "Lista de leads na segmentação",
                    "examples": [
                        "Mostre leads da segmentação X",
                        "Quantos contatos tem na lista Y?"
                    ]
                },
                "list_workflows": {
                    "category": "read",
                    "description": "Lista fluxos de automação configurados",
                    "parameters": {},
                    "returns": "Lista de fluxos de automação",
                    "examples": [
                        "Quais fluxos de automação tenho?",
                        "Mostre meus workflows",
                        "Liste automações configuradas"
                    ]
                },
                "list_fields": {
                    "category": "read",
                    "description": "Lista campos disponíveis para leads",
                    "parameters": {},
                    "returns": "Lista de campos padrão e customizados",
                    "examples": [
                        "Quais campos posso usar nos leads?",
                        "Liste campos customizados disponíveis"
                    ]
                },
                "list_landing_pages": {
                    "category": "read",
                    "description": "Lista landing pages criadas",
                    "parameters": {
                        "page": "Página (default: 1)",
                        "page_size": "Tamanho da página (default: 25)"
                    },
                    "returns": "Lista de landing pages com conversões",
                    "examples": [
                        "Quais landing pages tenho?",
                        "Mostre minhas páginas de captura"
                    ]
                },
                "list_popups": {
                    "category": "read",
                    "description": "Lista popups configurados",
                    "parameters": {
                        "page": "Página (default: 1)",
                        "page_size": "Tamanho da página (default: 25)"
                    },
                    "returns": "Lista de popups com status",
                    "examples": [
                        "Quais popups estão ativos?",
                        "Liste meus popups"
                    ]
                },
                "list_emails": {
                    "category": "read",
                    "description": "Lista emails enviados/agendados",
                    "parameters": {
                        "page": "Página (default: 1)",
                        "page_size": "Tamanho da página (default: 25)"
                    },
                    "returns": "Lista de emails com métricas",
                    "examples": [
                        "Quais emails foram enviados?",
                        "Mostre campanhas de email recentes"
                    ]
                },
                "get_analytics_funnel": {
                    "category": "read",
                    "description": "Retorna estatísticas do funil de vendas",
                    "parameters": {
                        "start_date": "Data início YYYY-MM-DD (opcional, últimos 30 dias)",
                        "end_date": "Data fim YYYY-MM-DD (opcional, hoje)"
                    },
                    "returns": "Estatísticas de leads por estágio do funil",
                    "examples": [
                        "Como está meu funil de vendas?",
                        "Estatísticas do funil este mês",
                        "Quantos leads tenho em cada etapa?"
                    ]
                },
                "get_marketing_summary": {
                    "category": "read",
                    "description": "Retorna resumo do RD Station Marketing",
                    "parameters": {},
                    "returns": "Resumo com segmentações, funis e estatísticas",
                    "examples": [
                        "Resumo do meu RD Station",
                        "Visão geral do marketing automation"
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
        """Executa uma ação na API do RD Station Marketing"""
        
        start_time = time.time()
        
        try:
            api_token = credentials.get("api_key") or credentials.get("token")
            if not api_token:
                return AgentResponse(
                    success=False,
                    error="Token de API não fornecido",
                    agent_name=self.name
                )
            
            headers = {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json"
            }
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Route to appropriate method
                if action == "get_contact_by_email":
                    result = await self._get_contact_by_email(client, headers, params)
                elif action == "get_contact_by_uuid":
                    result = await self._get_contact_by_uuid(client, headers, params)
                elif action == "update_contact":
                    result = await self._update_contact(client, headers, params)
                elif action == "create_conversion":
                    result = await self._create_conversion(client, headers, params)
                elif action == "list_segmentations":
                    result = await self._list_segmentations(client, headers, params)
                elif action == "get_segmentation_contacts":
                    result = await self._get_segmentation_contacts(client, headers, params)
                elif action == "list_workflows":
                    result = await self._list_workflows(client, headers, params)
                elif action == "list_fields":
                    result = await self._list_fields(client, headers, params)
                elif action == "list_landing_pages":
                    result = await self._list_landing_pages(client, headers, params)
                elif action == "list_popups":
                    result = await self._list_popups(client, headers, params)
                elif action == "list_emails":
                    result = await self._list_emails(client, headers, params)
                elif action == "get_analytics_funnel":
                    result = await self._get_analytics_funnel(client, headers, params)
                elif action == "get_marketing_summary":
                    result = await self._get_marketing_summary(client, headers, params)
                else:
                    return AgentResponse(
                        success=False,
                        error=f"Ação desconhecida: {action}",
                        agent_name=self.name
                    )
                
                execution_time = int((time.time() - start_time) * 1000)
                result.execution_time_ms = execution_time
                result.agent_name = self.name
                return result
                
        except httpx.TimeoutException:
            return AgentResponse(
                success=False,
                error="Timeout na requisição ao RD Station Marketing",
                agent_name=self.name
            )
        except Exception as e:
            return AgentResponse(
                success=False,
                error=f"Erro ao executar ação: {str(e)}",
                agent_name=self.name
            )
    
    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida credenciais testando uma requisição simples"""
        import asyncio
        
        async def _validate():
            api_token = credentials.get("api_key") or credentials.get("token")
            if not api_token:
                return False
            
            headers = {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json"
            }
            
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        f"{self.BASE_URL}/platform/segmentations",
                        headers=headers
                    )
                    return response.status_code == 200
            except:
                return False
        
        return asyncio.get_event_loop().run_until_complete(_validate())
    
    # ==================== Private Methods ====================
    
    async def _get_contact_by_email(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Busca contato por email"""
        email = params.get("email")
        if not email:
            return AgentResponse(
                success=False,
                error="Email é obrigatório"
            )
        
        response = await client.get(
            f"{self.BASE_URL}/platform/contacts/email:{email}",
            headers=headers
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Lead com email {email} não encontrado"
            )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao buscar contato: {response.text}"
            )
        
        data = response.json()
        
        # Format response
        formatted = {
            "uuid": data.get("uuid"),
            "email": data.get("email"),
            "name": data.get("name"),
            "job_title": data.get("job_title"),
            "company": data.get("company"),
            "personal_phone": data.get("personal_phone"),
            "mobile_phone": data.get("mobile_phone"),
            "website": data.get("website"),
            "tags": data.get("tags", []),
            "lead_stage": data.get("lead_stage"),
            "lifecycle_stage": data.get("lifecycle_stage"),
            "first_conversion": data.get("first_conversion"),
            "last_conversion": data.get("last_conversion"),
            "created_at": data.get("created_at"),
            "custom_fields": {k: v for k, v in data.items() if k.startswith("cf_")}
        }
        
        return AgentResponse(
            success=True,
            data=formatted,
            metadata={"message": f"Lead encontrado: {formatted.get('name', email)}"}
        )
    
    async def _get_contact_by_uuid(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Busca contato por UUID"""
        uuid = params.get("uuid")
        if not uuid:
            return AgentResponse(
                success=False,
                error="UUID é obrigatório"
            )
        
        response = await client.get(
            f"{self.BASE_URL}/platform/contacts/{uuid}",
            headers=headers
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Lead com UUID {uuid} não encontrado"
            )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao buscar contato: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json()
        )
    
    async def _update_contact(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Atualiza um contato"""
        email = params.get("email")
        if not email:
            return AgentResponse(
                success=False,
                error="Email do contato é obrigatório"
            )
        
        payload = {}
        
        # Standard fields
        for field in ["name", "job_title", "personal_phone", "mobile_phone", 
                      "website", "company", "state", "city", "country"]:
            if params.get(field):
                payload[field] = params[field]
        
        # Tags
        if params.get("tags"):
            payload["tags"] = params["tags"] if isinstance(params["tags"], list) else [params["tags"]]
        
        # Custom fields (prefixed with cf_)
        for key, value in params.items():
            if key.startswith("cf_"):
                payload[key] = value
        
        if not payload:
            return AgentResponse(
                success=False,
                error="Nenhum campo para atualizar"
            )
        
        response = await client.patch(
            f"{self.BASE_URL}/platform/contacts/email:{email}",
            headers=headers,
            json=payload
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Lead com email {email} não encontrado"
            )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao atualizar contato: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": f"Lead {email} atualizado com sucesso"}
        )
    
    async def _create_conversion(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Cria um evento de conversão"""
        email = params.get("email")
        conversion_identifier = params.get("conversion_identifier")
        
        if not email:
            return AgentResponse(
                success=False,
                error="Email é obrigatório"
            )
        
        if not conversion_identifier:
            return AgentResponse(
                success=False,
                error="Identificador da conversão é obrigatório"
            )
        
        payload = {
            "event_type": "CONVERSION",
            "event_family": "CDP",
            "payload": {
                "conversion_identifier": conversion_identifier,
                "email": email
            }
        }
        
        # Add optional fields to payload
        for field in ["name", "company", "job_title", "phone", "state", "city", "country"]:
            if params.get(field):
                payload["payload"][field] = params[field]
        
        # Tags
        if params.get("tags"):
            tags = params["tags"] if isinstance(params["tags"], list) else [params["tags"]]
            payload["payload"]["tags"] = tags
        
        # Traffic source
        if params.get("traffic_source"):
            payload["payload"]["traffic_source"] = params["traffic_source"]
        if params.get("traffic_medium"):
            payload["payload"]["traffic_medium"] = params["traffic_medium"]
        if params.get("traffic_campaign"):
            payload["payload"]["traffic_campaign"] = params["traffic_campaign"]
        
        # Custom fields
        for key, value in params.items():
            if key.startswith("cf_"):
                payload["payload"][key] = value
        
        response = await client.post(
            f"{self.BASE_URL}/platform/events",
            headers=headers,
            json=payload
        )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao criar conversão: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data={"email": email, "conversion": conversion_identifier},
            metadata={"message": f"Conversão '{conversion_identifier}' registrada para {email}"}
        )
    
    async def _list_segmentations(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista segmentações"""
        response = await client.get(
            f"{self.BASE_URL}/platform/segmentations",
            headers=headers
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar segmentações: {response.text}"
            )
        
        data = response.json()
        segmentations = data.get("segmentations", [])
        
        formatted = []
        for s in segmentations:
            formatted.append({
                "id": s.get("id"),
                "name": s.get("name"),
                "standard": s.get("standard"),
                "created_at": s.get("created_at"),
                "updated_at": s.get("updated_at"),
                "process_status": s.get("process_status"),
                "links": s.get("_links", {})
            })
        
        return AgentResponse(
            success=True,
            data={"segmentations": formatted, "total": len(formatted)},
            metadata={"message": f"Encontradas {len(formatted)} segmentações"}
        )
    
    async def _get_segmentation_contacts(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista contatos de uma segmentação"""
        segmentation_id = params.get("segmentation_id")
        if not segmentation_id:
            return AgentResponse(
                success=False,
                error="ID da segmentação é obrigatório"
            )
        
        query_params = {
            "page": params.get("page", 1),
            "page_size": min(params.get("page_size", 25), 125)
        }
        
        response = await client.get(
            f"{self.BASE_URL}/platform/segmentations/{segmentation_id}/contacts",
            headers=headers,
            params=query_params
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Segmentação {segmentation_id} não encontrada"
            )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar contatos: {response.text}"
            )
        
        data = response.json()
        contacts = data.get("contacts", [])
        
        formatted = []
        for c in contacts:
            formatted.append({
                "uuid": c.get("uuid"),
                "email": c.get("email"),
                "name": c.get("name"),
                "company": c.get("company"),
                "job_title": c.get("job_title"),
                "lead_stage": c.get("lead_stage")
            })
        
        return AgentResponse(
            success=True,
            data={
                "contacts": formatted,
                "total": len(formatted),
                "page": query_params["page"],
                "page_size": query_params["page_size"]
            },
            metadata={"message": f"Encontrados {len(formatted)} contatos na segmentação"}
        )
    
    async def _list_workflows(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista fluxos de automação"""
        response = await client.get(
            f"{self.BASE_URL}/platform/workflows",
            headers=headers
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar workflows: {response.text}"
            )
        
        data = response.json()
        workflows = data.get("workflows", [])
        
        formatted = []
        for w in workflows:
            formatted.append({
                "id": w.get("id"),
                "name": w.get("name"),
                "status": w.get("status"),
                "created_at": w.get("created_at"),
                "updated_at": w.get("updated_at")
            })
        
        return AgentResponse(
            success=True,
            data={"workflows": formatted, "total": len(formatted)},
            metadata={"message": f"Encontrados {len(formatted)} fluxos de automação"}
        )
    
    async def _list_fields(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista campos disponíveis"""
        response = await client.get(
            f"{self.BASE_URL}/platform/contacts/fields",
            headers=headers
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar campos: {response.text}"
            )
        
        data = response.json()
        fields = data.get("fields", [])
        
        # Separate standard and custom fields
        standard = [f for f in fields if not f.get("custom_field")]
        custom = [f for f in fields if f.get("custom_field")]
        
        return AgentResponse(
            success=True,
            data={
                "standard_fields": standard,
                "custom_fields": custom,
                "total_standard": len(standard),
                "total_custom": len(custom)
            },
            metadata={"message": f"{len(standard)} campos padrão e {len(custom)} campos customizados"}
        )
    
    async def _list_landing_pages(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista landing pages"""
        query_params = {
            "page": params.get("page", 1),
            "page_size": min(params.get("page_size", 25), 125)
        }
        
        response = await client.get(
            f"{self.BASE_URL}/platform/landing_pages",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar landing pages: {response.text}"
            )
        
        data = response.json()
        pages = data.get("landing_pages", [])
        
        formatted = []
        for p in pages:
            formatted.append({
                "id": p.get("id"),
                "title": p.get("title"),
                "status": p.get("status"),
                "created_at": p.get("created_at"),
                "updated_at": p.get("updated_at"),
                "conversions": p.get("conversions_count", 0)
            })
        
        return AgentResponse(
            success=True,
            data={"landing_pages": formatted, "total": len(formatted)},
            metadata={"message": f"Encontradas {len(formatted)} landing pages"}
        )
    
    async def _list_popups(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista popups"""
        query_params = {
            "page": params.get("page", 1),
            "page_size": min(params.get("page_size", 25), 125)
        }
        
        response = await client.get(
            f"{self.BASE_URL}/platform/popups",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar popups: {response.text}"
            )
        
        data = response.json()
        popups = data.get("popups", [])
        
        formatted = []
        for p in popups:
            formatted.append({
                "id": p.get("id"),
                "name": p.get("name"),
                "status": p.get("status"),
                "type": p.get("type"),
                "created_at": p.get("created_at")
            })
        
        return AgentResponse(
            success=True,
            data={"popups": formatted, "total": len(formatted)},
            metadata={"message": f"Encontrados {len(formatted)} popups"}
        )
    
    async def _list_emails(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista emails"""
        query_params = {
            "page": params.get("page", 1),
            "page_size": min(params.get("page_size", 25), 125)
        }
        
        response = await client.get(
            f"{self.BASE_URL}/platform/emails",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar emails: {response.text}"
            )
        
        data = response.json()
        emails = data.get("emails", [])
        
        formatted = []
        for e in emails:
            formatted.append({
                "id": e.get("id"),
                "name": e.get("name"),
                "subject": e.get("subject"),
                "status": e.get("status"),
                "send_at": e.get("send_at"),
                "recipients_count": e.get("recipients_count"),
                "opened_count": e.get("opened_count"),
                "clicked_count": e.get("clicked_count")
            })
        
        return AgentResponse(
            success=True,
            data={"emails": formatted, "total": len(formatted)},
            metadata={"message": f"Encontrados {len(formatted)} emails"}
        )
    
    async def _get_analytics_funnel(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Retorna estatísticas do funil de vendas"""
        from datetime import datetime, timedelta
        
        # Default: últimos 30 dias
        end_date = params.get("end_date") or datetime.now().strftime("%Y-%m-%d")
        start_date = params.get("start_date") or (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        response = await client.get(
            f"{self.BASE_URL}/platform/analytics/funnel",
            headers=headers,
            params={"start_date": start_date, "end_date": end_date}
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao buscar estatísticas do funil: {response.text}"
            )
        
        data = response.json()
        
        return AgentResponse(
            success=True,
            data={
                "period": {"start": start_date, "end": end_date},
                "funnel": data
            },
            metadata={"message": f"Estatísticas do funil de {start_date} a {end_date}"}
        )
    
    async def _get_marketing_summary(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Retorna resumo do RD Station Marketing"""
        summary = {
            "segmentations": 0,
            "workflows": 0,
            "landing_pages": 0,
            "popups": 0,
            "emails": 0
        }
        
        # Get segmentations count
        seg_resp = await client.get(
            f"{self.BASE_URL}/platform/segmentations",
            headers=headers
        )
        if seg_resp.status_code == 200:
            summary["segmentations"] = len(seg_resp.json().get("segmentations", []))
        
        # Get workflows count
        wf_resp = await client.get(
            f"{self.BASE_URL}/platform/workflows",
            headers=headers
        )
        if wf_resp.status_code == 200:
            summary["workflows"] = len(wf_resp.json().get("workflows", []))
        
        # Get landing pages count
        lp_resp = await client.get(
            f"{self.BASE_URL}/platform/landing_pages",
            headers=headers,
            params={"page_size": 1}
        )
        if lp_resp.status_code == 200:
            # Try to get total from response
            summary["landing_pages"] = len(lp_resp.json().get("landing_pages", []))
        
        # Get popups count
        pop_resp = await client.get(
            f"{self.BASE_URL}/platform/popups",
            headers=headers,
            params={"page_size": 1}
        )
        if pop_resp.status_code == 200:
            summary["popups"] = len(pop_resp.json().get("popups", []))
        
        # Get emails count
        email_resp = await client.get(
            f"{self.BASE_URL}/platform/emails",
            headers=headers,
            params={"page_size": 1}
        )
        if email_resp.status_code == 200:
            summary["emails"] = len(email_resp.json().get("emails", []))
        
        return AgentResponse(
            success=True,
            data=summary,
            metadata={
                "message": f"RD Marketing: {summary['segmentations']} segmentações, "
                          f"{summary['workflows']} workflows, {summary['landing_pages']} landing pages"
            }
        )
