"""
RD Station CRM Agent - Integração com API do RD Station CRM

Documentação oficial: https://developers.rdstation.com/pt-BR/reference/contacts
"""

import httpx
import time
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from .base import BaseAgent, AgentResponse


class RDStationCRMAgent(BaseAgent):
    """
    Agent especializado na API do RD Station CRM.
    
    Suporta operações de:
    - Gestão de contatos/leads
    - Deals (oportunidades)
    - Pipelines de vendas
    - Empresas
    - Tarefas
    """
    
    name = "rdstation_crm"
    display_name = "RD Station CRM"
    description = "Gerenciamento de leads, oportunidades e funis de vendas via RD Station CRM"
    version = "1.0.0"
    auth_type = "api_key"  # Token de API
    category = "crm"
    instructions = "No RD Station CRM, clique no menu superior direito → Integrações → aba API e copie seu token"
    docs_url = "https://developers.rdstation.com/pt-BR/reference/contacts"
    
    BASE_URL = "https://crm.rdstation.com/api/v1"
    
    def get_capabilities(self) -> Dict[str, Any]:
        """Retorna capabilities do agente RD Station CRM"""
        return {
            "actions": {
                "list_contacts": {
                    "category": "read",
                    "description": "Lista contatos/leads cadastrados no CRM",
                    "parameters": {
                        "page": "Número da página (default: 1)",
                        "limit": "Limite de resultados por página (default: 20, max: 200)",
                        "order": "Ordenação: created_at, name - opcional",
                        "direction": "asc ou desc - opcional",
                        "email": "Filtrar por email - opcional",
                        "name": "Filtrar por nome - opcional"
                    },
                    "returns": "Lista de contatos com id, name, email, phones, created_at",
                    "examples": [
                        "Liste meus contatos no RD CRM",
                        "Quantos leads tenho cadastrados?",
                        "Busque contato com email joao@email.com",
                        "Mostre os últimos 50 contatos"
                    ]
                },
                "get_contact": {
                    "category": "read",
                    "description": "Busca detalhes de um contato específico",
                    "parameters": {
                        "id": "ID do contato (obrigatório)"
                    },
                    "returns": "Dados completos do contato incluindo campos customizados",
                    "examples": [
                        "Detalhes do contato ABC",
                        "Mostre informações do lead XYZ"
                    ]
                },
                "create_contact": {
                    "category": "create",
                    "description": "Cria um novo contato/lead no CRM",
                    "parameters": {
                        "name": "Nome do contato (obrigatório)",
                        "email": "Email - opcional",
                        "phone": "Telefone - opcional",
                        "mobile": "Celular - opcional",
                        "title": "Cargo - opcional",
                        "facebook": "Facebook - opcional",
                        "linkedin": "LinkedIn - opcional",
                        "notes": "Observações - opcional"
                    },
                    "returns": "Dados do contato criado",
                    "examples": [
                        "Crie um contato para João Silva",
                        "Adicione lead Maria com email maria@email.com",
                        "Cadastre contato Pedro, telefone 11999999999"
                    ]
                },
                "update_contact": {
                    "category": "modify",
                    "description": "Atualiza dados de um contato existente",
                    "parameters": {
                        "id": "ID do contato (obrigatório)",
                        "name": "Nome - opcional",
                        "email": "Email - opcional",
                        "phone": "Telefone - opcional",
                        "notes": "Observações - opcional"
                    },
                    "returns": "Dados atualizados do contato",
                    "examples": [
                        "Atualize o telefone do contato X",
                        "Altere o email do lead Y para novo@email.com"
                    ]
                },
                "list_deals": {
                    "category": "read",
                    "description": "Lista oportunidades/deals do funil de vendas",
                    "parameters": {
                        "page": "Número da página (default: 1)",
                        "limit": "Limite de resultados (default: 20)",
                        "win": "Filtrar por ganhos (true/false) - opcional",
                        "deal_stage_id": "Filtrar por etapa do funil - opcional",
                        "user_id": "Filtrar por responsável - opcional"
                    },
                    "returns": "Lista de deals com valor, etapa, contato, probabilidade",
                    "examples": [
                        "Quais oportunidades estão no funil?",
                        "Liste deals ganhos este mês",
                        "Mostre oportunidades em negociação",
                        "Valor total do pipeline"
                    ]
                },
                "get_deal": {
                    "category": "read",
                    "description": "Busca detalhes de uma oportunidade específica",
                    "parameters": {
                        "id": "ID do deal (obrigatório)"
                    },
                    "returns": "Dados completos do deal",
                    "examples": [
                        "Detalhes da oportunidade ABC",
                        "Mostre o deal XYZ"
                    ]
                },
                "create_deal": {
                    "category": "create",
                    "description": "Cria uma nova oportunidade no funil",
                    "parameters": {
                        "name": "Nome da oportunidade (obrigatório)",
                        "deal_stage_id": "ID da etapa do funil (obrigatório)",
                        "contact_id": "ID do contato - opcional",
                        "organization_id": "ID da empresa - opcional",
                        "amount_total": "Valor total - opcional",
                        "prediction_date": "Data prevista fechamento (YYYY-MM-DD) - opcional",
                        "user_id": "ID do responsável - opcional"
                    },
                    "returns": "Dados do deal criado",
                    "examples": [
                        "Crie oportunidade para cliente X no valor de R$5000",
                        "Nova oportunidade Projeto ABC"
                    ]
                },
                "list_deal_pipelines": {
                    "category": "read",
                    "description": "Lista funis de vendas disponíveis",
                    "parameters": {},
                    "returns": "Lista de pipelines com etapas",
                    "examples": [
                        "Quais funis de vendas tenho?",
                        "Mostre os pipelines configurados",
                        "Liste etapas do funil"
                    ]
                },
                "list_deal_stages": {
                    "category": "read",
                    "description": "Lista etapas de um funil específico",
                    "parameters": {
                        "deal_pipeline_id": "ID do pipeline - opcional (usa o default)"
                    },
                    "returns": "Lista de etapas com nome, ordem, probabilidade",
                    "examples": [
                        "Quais etapas tem no funil?",
                        "Mostre as fases do pipeline de vendas"
                    ]
                },
                "list_organizations": {
                    "category": "read",
                    "description": "Lista empresas/organizações cadastradas",
                    "parameters": {
                        "page": "Número da página (default: 1)",
                        "limit": "Limite de resultados (default: 20)",
                        "name": "Filtrar por nome - opcional"
                    },
                    "returns": "Lista de empresas com nome, segmento, contatos",
                    "examples": [
                        "Liste empresas cadastradas",
                        "Busque empresa ACME",
                        "Quantas organizações tenho?"
                    ]
                },
                "create_organization": {
                    "category": "create",
                    "description": "Cria uma nova empresa/organização",
                    "parameters": {
                        "name": "Nome da empresa (obrigatório)",
                        "segment": "Segmento - opcional",
                        "url": "Website - opcional",
                        "address": "Endereço - opcional"
                    },
                    "returns": "Dados da empresa criada",
                    "examples": [
                        "Crie empresa ACME Ltda",
                        "Cadastre organização XYZ Tech"
                    ]
                },
                "list_tasks": {
                    "category": "read",
                    "description": "Lista tarefas agendadas",
                    "parameters": {
                        "page": "Número da página (default: 1)",
                        "limit": "Limite de resultados (default: 20)",
                        "done": "Filtrar por concluídas (true/false) - opcional",
                        "type": "Tipo: call, email, meeting, task - opcional"
                    },
                    "returns": "Lista de tarefas com tipo, data, status",
                    "examples": [
                        "Quais tarefas tenho pendentes?",
                        "Liste ligações agendadas para hoje",
                        "Mostre reuniões desta semana"
                    ]
                },
                "create_task": {
                    "category": "create",
                    "description": "Cria uma nova tarefa",
                    "parameters": {
                        "subject": "Assunto da tarefa (obrigatório)",
                        "type": "Tipo: call, email, meeting, task (obrigatório)",
                        "date": "Data (YYYY-MM-DD) - obrigatório",
                        "hour": "Hora (HH:MM) - opcional",
                        "deal_id": "ID do deal relacionado - opcional",
                        "contact_id": "ID do contato relacionado - opcional",
                        "notes": "Observações - opcional"
                    },
                    "returns": "Dados da tarefa criada",
                    "examples": [
                        "Agende ligação para amanhã às 14h",
                        "Crie tarefa de follow-up para deal X",
                        "Agende reunião para próxima segunda"
                    ]
                },
                "get_summary": {
                    "category": "read",
                    "description": "Retorna resumo do CRM",
                    "parameters": {},
                    "returns": "Resumo com total de contatos, deals, valor pipeline",
                    "examples": [
                        "Resumo do meu CRM",
                        "Quantos leads e oportunidades tenho?",
                        "Visão geral do pipeline"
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
        """Executa uma ação na API do RD Station CRM"""
        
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
                "Authorization": f"Token token={api_token}",
                "Content-Type": "application/json"
            }
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Route to appropriate method
                if action == "list_contacts":
                    result = await self._list_contacts(client, headers, params)
                elif action == "get_contact":
                    result = await self._get_contact(client, headers, params)
                elif action == "create_contact":
                    result = await self._create_contact(client, headers, params)
                elif action == "update_contact":
                    result = await self._update_contact(client, headers, params)
                elif action == "list_deals":
                    result = await self._list_deals(client, headers, params)
                elif action == "get_deal":
                    result = await self._get_deal(client, headers, params)
                elif action == "create_deal":
                    result = await self._create_deal(client, headers, params)
                elif action == "list_deal_pipelines":
                    result = await self._list_deal_pipelines(client, headers, params)
                elif action == "list_deal_stages":
                    result = await self._list_deal_stages(client, headers, params)
                elif action == "list_organizations":
                    result = await self._list_organizations(client, headers, params)
                elif action == "create_organization":
                    result = await self._create_organization(client, headers, params)
                elif action == "list_tasks":
                    result = await self._list_tasks(client, headers, params)
                elif action == "create_task":
                    result = await self._create_task(client, headers, params)
                elif action == "get_summary":
                    result = await self._get_summary(client, headers, params)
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
                error="Timeout na requisição ao RD Station CRM",
                agent_name=self.name
            )
        except Exception as e:
            return AgentResponse(
                success=False,
                error=f"Erro ao executar ação: {str(e)}",
                agent_name=self.name
            )
    
    def get_setup_message(self, link: str) -> str:
        return (
            f"Para conectar o *RD Station CRM*, acesse o link abaixo:\n\n"
            f"🔗 {link}\n\n"
            f"_(Link seguro, válido por 30 min)_\n\n"
            f"📋 *Como obter o Token:*\n"
            f"1. Entre em rdstation.com.br\n"
            f"2. Configurações → Integrações → API\n"
            f"3. Copie o token e cole no link acima"
        )

    def validate_credentials(self, credentials: Dict[str, str]) -> bool:
        """Valida credenciais testando uma requisição simples"""
        import asyncio
        
        async def _validate():
            api_token = credentials.get("api_key") or credentials.get("token")
            if not api_token:
                return False
            
            headers = {
                "Authorization": f"Token token={api_token}",
                "Content-Type": "application/json"
            }
            
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        f"{self.BASE_URL}/contacts",
                        headers=headers,
                        params={"limit": 1}
                    )
                    return response.status_code == 200
            except:
                return False
        
        return asyncio.get_event_loop().run_until_complete(_validate())
    
    # ==================== Private Methods ====================
    
    async def _list_contacts(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista contatos"""
        query_params = {
            "page": params.get("page", 1),
            "limit": min(params.get("limit", 20), 200)
        }
        
        if params.get("order"):
            query_params["order"] = params["order"]
        if params.get("direction"):
            query_params["direction"] = params["direction"]
        if params.get("email"):
            query_params["email"] = params["email"]
        if params.get("name"):
            query_params["q"] = params["name"]
        
        response = await client.get(
            f"{self.BASE_URL}/contacts",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar contatos: {response.text}"
            )
        
        data = response.json()
        contacts = data.get("contacts", [])
        total = data.get("total", len(contacts))
        
        formatted = []
        for c in contacts:
            formatted.append({
                "id": c.get("_id"),
                "name": c.get("name"),
                "email": c.get("emails", [{}])[0].get("email") if c.get("emails") else None,
                "phone": c.get("phones", [{}])[0].get("phone") if c.get("phones") else None,
                "title": c.get("title"),
                "created_at": c.get("created_at")
            })
        
        return AgentResponse(
            success=True,
            data={
                "contacts": formatted,
                "total": total,
                "page": query_params["page"],
                "limit": query_params["limit"]
            },
            metadata={"message": f"Encontrados {total} contatos"}
        )
    
    async def _get_contact(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Busca um contato específico"""
        contact_id = params.get("id")
        if not contact_id:
            return AgentResponse(
                success=False,
                error="ID do contato é obrigatório"
            )
        
        response = await client.get(
            f"{self.BASE_URL}/contacts/{contact_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Contato {contact_id} não encontrado"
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
    
    async def _create_contact(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Cria um novo contato"""
        name = params.get("name")
        if not name:
            return AgentResponse(
                success=False,
                error="Nome do contato é obrigatório"
            )
        
        payload = {
            "contact": {
                "name": name
            }
        }
        
        if params.get("email"):
            payload["contact"]["emails"] = [{"email": params["email"]}]
        if params.get("phone"):
            payload["contact"]["phones"] = [{"phone": params["phone"], "type": "work"}]
        if params.get("mobile"):
            payload["contact"]["phones"] = payload["contact"].get("phones", [])
            payload["contact"]["phones"].append({"phone": params["mobile"], "type": "mobile"})
        if params.get("title"):
            payload["contact"]["title"] = params["title"]
        if params.get("facebook"):
            payload["contact"]["facebook"] = params["facebook"]
        if params.get("linkedin"):
            payload["contact"]["linkedin"] = params["linkedin"]
        if params.get("notes"):
            payload["contact"]["notes"] = params["notes"]
        
        response = await client.post(
            f"{self.BASE_URL}/contacts",
            headers=headers,
            json=payload
        )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao criar contato: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": f"Contato '{name}' criado com sucesso"}
        )
    
    async def _update_contact(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Atualiza um contato"""
        contact_id = params.get("id")
        if not contact_id:
            return AgentResponse(
                success=False,
                error="ID do contato é obrigatório"
            )
        
        payload = {"contact": {}}
        
        if params.get("name"):
            payload["contact"]["name"] = params["name"]
        if params.get("email"):
            payload["contact"]["emails"] = [{"email": params["email"]}]
        if params.get("phone"):
            payload["contact"]["phones"] = [{"phone": params["phone"]}]
        if params.get("notes"):
            payload["contact"]["notes"] = params["notes"]
        
        response = await client.put(
            f"{self.BASE_URL}/contacts/{contact_id}",
            headers=headers,
            json=payload
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao atualizar contato: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": "Contato atualizado com sucesso"}
        )
    
    async def _list_deals(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista deals/oportunidades"""
        query_params = {
            "page": params.get("page", 1),
            "limit": min(params.get("limit", 20), 200)
        }
        
        if params.get("win") is not None:
            query_params["win"] = str(params["win"]).lower()
        if params.get("deal_stage_id"):
            query_params["deal_stage_id"] = params["deal_stage_id"]
        if params.get("user_id"):
            query_params["user_id"] = params["user_id"]
        
        response = await client.get(
            f"{self.BASE_URL}/deals",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar deals: {response.text}"
            )
        
        data = response.json()
        deals = data.get("deals", [])
        total = data.get("total", len(deals))
        
        # Calculate pipeline value
        total_value = sum(d.get("amount_total", 0) or 0 for d in deals)
        
        formatted = []
        for d in deals:
            formatted.append({
                "id": d.get("_id"),
                "name": d.get("name"),
                "amount_total": d.get("amount_total"),
                "win": d.get("win"),
                "deal_stage": d.get("deal_stage", {}).get("name"),
                "contact_name": d.get("contact", {}).get("name") if d.get("contact") else None,
                "prediction_date": d.get("prediction_date"),
                "created_at": d.get("created_at")
            })
        
        return AgentResponse(
            success=True,
            data={
                "deals": formatted,
                "total": total,
                "total_value": total_value,
                "page": query_params["page"],
                "limit": query_params["limit"]
            },
            metadata={
                "message": f"Encontradas {total} oportunidades. Valor total: R$ {total_value:,.2f}"
            }
        )
    
    async def _get_deal(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Busca um deal específico"""
        deal_id = params.get("id")
        if not deal_id:
            return AgentResponse(
                success=False,
                error="ID do deal é obrigatório"
            )
        
        response = await client.get(
            f"{self.BASE_URL}/deals/{deal_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            return AgentResponse(
                success=False,
                error=f"Deal {deal_id} não encontrado"
            )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao buscar deal: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json()
        )
    
    async def _create_deal(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Cria um novo deal"""
        name = params.get("name")
        deal_stage_id = params.get("deal_stage_id")
        
        if not name:
            return AgentResponse(
                success=False,
                error="Nome da oportunidade é obrigatório"
            )
        
        # If no stage provided, get first stage from default pipeline
        if not deal_stage_id:
            pipelines_response = await client.get(
                f"{self.BASE_URL}/deal_pipelines",
                headers=headers
            )
            if pipelines_response.status_code == 200:
                pipelines = pipelines_response.json().get("deal_pipelines", [])
                if pipelines:
                    stages = pipelines[0].get("deal_stages", [])
                    if stages:
                        deal_stage_id = stages[0].get("_id")
        
        if not deal_stage_id:
            return AgentResponse(
                success=False,
                error="ID da etapa do funil é obrigatório"
            )
        
        payload = {
            "deal": {
                "name": name,
                "deal_stage_id": deal_stage_id
            }
        }
        
        if params.get("contact_id"):
            payload["deal"]["contact_id"] = params["contact_id"]
        if params.get("organization_id"):
            payload["deal"]["organization_id"] = params["organization_id"]
        if params.get("amount_total"):
            payload["deal"]["amount_total"] = params["amount_total"]
        if params.get("prediction_date"):
            payload["deal"]["prediction_date"] = params["prediction_date"]
        if params.get("user_id"):
            payload["deal"]["user_id"] = params["user_id"]
        
        response = await client.post(
            f"{self.BASE_URL}/deals",
            headers=headers,
            json=payload
        )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao criar deal: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": f"Oportunidade '{name}' criada com sucesso"}
        )
    
    async def _list_deal_pipelines(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista pipelines de vendas"""
        response = await client.get(
            f"{self.BASE_URL}/deal_pipelines",
            headers=headers
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar pipelines: {response.text}"
            )
        
        data = response.json()
        pipelines = data.get("deal_pipelines", [])
        
        formatted = []
        for p in pipelines:
            stages = [
                {"id": s.get("_id"), "name": s.get("name"), "order": s.get("order")}
                for s in p.get("deal_stages", [])
            ]
            formatted.append({
                "id": p.get("_id"),
                "name": p.get("name"),
                "stages_count": len(stages),
                "stages": stages
            })
        
        return AgentResponse(
            success=True,
            data={"pipelines": formatted},
            metadata={"message": f"Encontrados {len(formatted)} pipelines"}
        )
    
    async def _list_deal_stages(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista etapas de um pipeline"""
        pipeline_id = params.get("deal_pipeline_id")
        
        response = await client.get(
            f"{self.BASE_URL}/deal_pipelines",
            headers=headers
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar etapas: {response.text}"
            )
        
        data = response.json()
        pipelines = data.get("deal_pipelines", [])
        
        # Find specific pipeline or use first one
        pipeline = None
        if pipeline_id:
            pipeline = next((p for p in pipelines if p.get("_id") == pipeline_id), None)
        elif pipelines:
            pipeline = pipelines[0]
        
        if not pipeline:
            return AgentResponse(
                success=False,
                error="Pipeline não encontrado"
            )
        
        stages = []
        for s in pipeline.get("deal_stages", []):
            stages.append({
                "id": s.get("_id"),
                "name": s.get("name"),
                "order": s.get("order"),
                "nickname": s.get("nickname")
            })
        
        return AgentResponse(
            success=True,
            data={
                "pipeline_name": pipeline.get("name"),
                "stages": stages
            },
            metadata={"message": f"Pipeline '{pipeline.get('name')}' tem {len(stages)} etapas"}
        )
    
    async def _list_organizations(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista organizações/empresas"""
        query_params = {
            "page": params.get("page", 1),
            "limit": min(params.get("limit", 20), 200)
        }
        
        if params.get("name"):
            query_params["q"] = params["name"]
        
        response = await client.get(
            f"{self.BASE_URL}/organizations",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar organizações: {response.text}"
            )
        
        data = response.json()
        organizations = data.get("organizations", [])
        total = data.get("total", len(organizations))
        
        formatted = []
        for o in organizations:
            formatted.append({
                "id": o.get("_id"),
                "name": o.get("name"),
                "segment": o.get("segment"),
                "url": o.get("url"),
                "created_at": o.get("created_at")
            })
        
        return AgentResponse(
            success=True,
            data={
                "organizations": formatted,
                "total": total
            },
            metadata={"message": f"Encontradas {total} organizações"}
        )
    
    async def _create_organization(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Cria uma nova organização"""
        name = params.get("name")
        if not name:
            return AgentResponse(
                success=False,
                error="Nome da empresa é obrigatório"
            )
        
        payload = {
            "organization": {
                "name": name
            }
        }
        
        if params.get("segment"):
            payload["organization"]["segment"] = params["segment"]
        if params.get("url"):
            payload["organization"]["url"] = params["url"]
        if params.get("address"):
            payload["organization"]["address"] = params["address"]
        
        response = await client.post(
            f"{self.BASE_URL}/organizations",
            headers=headers,
            json=payload
        )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao criar organização: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": f"Empresa '{name}' criada com sucesso"}
        )
    
    async def _list_tasks(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Lista tarefas"""
        query_params = {
            "page": params.get("page", 1),
            "limit": min(params.get("limit", 20), 200)
        }
        
        if params.get("done") is not None:
            query_params["done"] = str(params["done"]).lower()
        if params.get("type"):
            query_params["type"] = params["type"]
        
        response = await client.get(
            f"{self.BASE_URL}/tasks",
            headers=headers,
            params=query_params
        )
        
        if response.status_code != 200:
            return AgentResponse(
                success=False,
                error=f"Erro ao listar tarefas: {response.text}"
            )
        
        data = response.json()
        tasks = data.get("tasks", [])
        total = data.get("total", len(tasks))
        
        formatted = []
        for t in tasks:
            formatted.append({
                "id": t.get("_id"),
                "subject": t.get("subject"),
                "type": t.get("type"),
                "date": t.get("date"),
                "hour": t.get("hour"),
                "done": t.get("done"),
                "contact_name": t.get("contact", {}).get("name") if t.get("contact") else None,
                "deal_name": t.get("deal", {}).get("name") if t.get("deal") else None
            })
        
        return AgentResponse(
            success=True,
            data={
                "tasks": formatted,
                "total": total
            },
            metadata={"message": f"Encontradas {total} tarefas"}
        )
    
    async def _create_task(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Cria uma nova tarefa"""
        subject = params.get("subject")
        task_type = params.get("type", "task")
        date = params.get("date")
        
        if not subject:
            return AgentResponse(
                success=False,
                error="Assunto da tarefa é obrigatório"
            )
        
        if not date:
            # Default to tomorrow
            date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        
        payload = {
            "task": {
                "subject": subject,
                "type": task_type,
                "date": date
            }
        }
        
        if params.get("hour"):
            payload["task"]["hour"] = params["hour"]
        if params.get("deal_id"):
            payload["task"]["deal_id"] = params["deal_id"]
        if params.get("contact_id"):
            payload["task"]["contact_id"] = params["contact_id"]
        if params.get("notes"):
            payload["task"]["notes"] = params["notes"]
        
        response = await client.post(
            f"{self.BASE_URL}/tasks",
            headers=headers,
            json=payload
        )
        
        if response.status_code not in [200, 201]:
            return AgentResponse(
                success=False,
                error=f"Erro ao criar tarefa: {response.text}"
            )
        
        return AgentResponse(
            success=True,
            data=response.json(),
            metadata={"message": f"Tarefa '{subject}' criada para {date}"}
        )
    
    async def _get_summary(
        self,
        client: httpx.AsyncClient,
        headers: Dict,
        params: Dict
    ) -> AgentResponse:
        """Retorna resumo do CRM"""
        summary = {
            "contacts": {"total": 0},
            "deals": {"total": 0, "total_value": 0, "won": 0, "won_value": 0},
            "organizations": {"total": 0},
            "tasks": {"pending": 0}
        }
        
        # Get contacts count
        contacts_resp = await client.get(
            f"{self.BASE_URL}/contacts",
            headers=headers,
            params={"limit": 1}
        )
        if contacts_resp.status_code == 200:
            summary["contacts"]["total"] = contacts_resp.json().get("total", 0)
        
        # Get deals
        deals_resp = await client.get(
            f"{self.BASE_URL}/deals",
            headers=headers,
            params={"limit": 200}
        )
        if deals_resp.status_code == 200:
            deals_data = deals_resp.json()
            deals = deals_data.get("deals", [])
            summary["deals"]["total"] = deals_data.get("total", len(deals))
            summary["deals"]["total_value"] = sum(d.get("amount_total", 0) or 0 for d in deals)
            won_deals = [d for d in deals if d.get("win") == True]
            summary["deals"]["won"] = len(won_deals)
            summary["deals"]["won_value"] = sum(d.get("amount_total", 0) or 0 for d in won_deals)
        
        # Get organizations count
        orgs_resp = await client.get(
            f"{self.BASE_URL}/organizations",
            headers=headers,
            params={"limit": 1}
        )
        if orgs_resp.status_code == 200:
            summary["organizations"]["total"] = orgs_resp.json().get("total", 0)
        
        # Get pending tasks
        tasks_resp = await client.get(
            f"{self.BASE_URL}/tasks",
            headers=headers,
            params={"done": "false", "limit": 1}
        )
        if tasks_resp.status_code == 200:
            summary["tasks"]["pending"] = tasks_resp.json().get("total", 0)
        
        return AgentResponse(
            success=True,
            data=summary,
            metadata={
                "message": f"CRM: {summary['contacts']['total']} contatos, "
                          f"{summary['deals']['total']} oportunidades (R$ {summary['deals']['total_value']:,.2f}), "
                          f"{summary['tasks']['pending']} tarefas pendentes"
            }
        )
