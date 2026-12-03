"""
Agent Registry - Gerenciador central de todos os agentes
"""

from typing import Dict, List, Optional, Any
from .base import BaseAgent
from .asaas import AsaasAgent
from .asaas_sandbox import AsaasSandboxAgent
from .slack import SlackAgent
from .email import EmailAgent
from .pagseguro import PagSeguroAgent
from .mercadopago import MercadoPagoAgent
from .mercadopago_sandbox import MercadoPagoSandboxAgent
from .google_calendar import GoogleCalendarAgent
from .rdstation_crm import RDStationCRMAgent
from .rdstation_marketing import RDStationMarketingAgent
from .contaazul import ContaAzulAgent


class AgentRegistry:
    """
    Registry central de todos os agentes disponíveis.
    
    Responsabilidades:
    - Carregar e gerenciar todos os agentes
    - Fornecer acesso aos agentes por nome
    - Gerar contexto para o LLM com todas as capabilities
    - Validar se um agente está disponível
    """
    
    def __init__(self):
        """Inicializa registry e carrega todos os agentes"""
        self._agents: Dict[str, BaseAgent] = {}
        self._load_agents()
    
    def _load_agents(self):
        """
        Carrega todos os agentes disponíveis.
        
        Para adicionar um novo agente:
        1. Criar classe que herda de BaseAgent
        2. Adicionar import no topo deste arquivo
        3. Adicionar instância aqui
        """
        # MVP Agents
        self._agents["asaas"] = AsaasAgent()
        self._agents["asaas_sandbox"] = AsaasSandboxAgent()
        self._agents["slack"] = SlackAgent()
        self._agents["email"] = EmailAgent()
        
        # V1 Agents - Payment Providers
        self._agents["pagseguro"] = PagSeguroAgent()
        self._agents["mercadopago"] = MercadoPagoAgent()
        self._agents["mercadopago_sandbox"] = MercadoPagoSandboxAgent()
        
        # V1 Agents - Productivity
        self._agents["google_calendar"] = GoogleCalendarAgent()
        
        # V1 Agents - CRM & Marketing
        self._agents["rdstation_crm"] = RDStationCRMAgent()
        self._agents["rdstation_marketing"] = RDStationMarketingAgent()

        # V1 Agents - ERP
        self._agents["contaazul"] = ContaAzulAgent()
        
        # Futuras integrações
        # self._agents["stone"] = StoneAgent()
        
        print(f"✅ AgentRegistry: {len(self._agents)} agentes carregados")
        for name in self._agents:
            print(f"   - {name}")
    
    def get_agent(self, name: str) -> Optional[BaseAgent]:
        """
        Retorna um agente pelo nome.
        
        Args:
            name: Nome do agente (ex: "asaas", "slack")
            
        Returns:
            Instância do agente ou None se não encontrado
        """
        return self._agents.get(name)
    
    def list_agents(self) -> List[str]:
        """
        Lista nomes de todos os agentes disponíveis.
        
        Returns:
            Lista de nomes dos agentes
        """
        return list(self._agents.keys())
    
    def get_all_capabilities(self) -> Dict[str, Any]:
        """
        Retorna capabilities de todos os agentes.
        
        Usado pelo LLM para decidir qual agente usar para cada query.
        
        Returns:
            Dict com capabilities de cada agente:
            {
                "asaas": {...},
                "slack": {...},
                ...
            }
        """
        return {
            name: agent.get_capabilities()
            for name, agent in self._agents.items()
        }
    
    def get_llm_context(self, available_agents: Optional[List[str]] = None) -> str:
        """
        Retorna contexto completo de agentes para o system prompt do LLM.
        
        Args:
            available_agents: Lista de agentes disponíveis para o usuário.
                            Se None, retorna todos os agentes.
        
        Returns:
            String formatada com descrição de todos os agentes
        """
        if available_agents is None:
            agents_to_include = self._agents.values()
        else:
            agents_to_include = [
                agent for name, agent in self._agents.items()
                if name in available_agents
            ]
        
        if not agents_to_include:
            return "Nenhum agente disponível."
        
        context = "# Agentes Disponíveis\n\n"
        context += "Você tem acesso aos seguintes agentes de API. Use-os para executar ações em APIs externas:\n\n"
        
        for agent in agents_to_include:
            context += agent.get_llm_prompt_context()
            context += "\n---\n\n"
        
        return context
    
    def get_agent_info(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Retorna informações de um agente específico.
        
        Args:
            name: Nome do agente
            
        Returns:
            Dict com informações do agente ou None
        """
        agent = self.get_agent(name)
        if not agent:
            return None
        
        return {
            "name": agent.name,
            "display_name": agent.display_name,
            "description": agent.description,
            "version": agent.version,
            "auth_type": agent.auth_type,
            "requires_auth": agent.requires_auth,
            "rate_limits": agent.get_rate_limits(),
            "capabilities": agent.get_capabilities()
        }
    
    def get_agents_summary(self) -> List[Dict[str, str]]:
        """
        Retorna resumo de todos os agentes.
        
        Útil para mostrar na UI quais agentes estão disponíveis.
        
        Returns:
            Lista de dicts com resumo de cada agente
        """
        return [
            {
                "name": agent.name,
                "display_name": agent.display_name,
                "description": agent.description,
                "auth_type": agent.auth_type
            }
            for agent in self._agents.values()
        ]
    
    def validate_agent_credentials(
        self,
        agent_name: str,
        credentials: Dict[str, str]
    ) -> bool:
        """
        Valida credenciais para um agente específico.
        
        Args:
            agent_name: Nome do agente
            credentials: Credenciais a validar
            
        Returns:
            True se válidas, False caso contrário
        """
        agent = self.get_agent(agent_name)
        if not agent:
            return False
        
        return agent.validate_credentials(credentials)
    
    def __len__(self) -> int:
        """Retorna número de agentes registrados"""
        return len(self._agents)
    
    def __repr__(self) -> str:
        agent_names = ", ".join(self._agents.keys())
        return f"<AgentRegistry({len(self._agents)} agents: {agent_names})>"


# Singleton instance
_registry_instance: Optional[AgentRegistry] = None


def get_agent_registry() -> AgentRegistry:
    """
    Retorna instância singleton do AgentRegistry.
    
    Garante que apenas uma instância existe em toda a aplicação.
    """
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = AgentRegistry()
    return _registry_instance
