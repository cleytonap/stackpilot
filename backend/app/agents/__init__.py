"""
API Agents - Agentes especializados para cada API externa

Cada agente encapsula a lógica de integração com uma API específica.
"""

from .base import BaseAgent, AgentResponse
from .registry import AgentRegistry
from .asaas import AsaasAgent
from .asaas_sandbox import AsaasSandboxAgent
from .slack import SlackAgent
from .email import EmailAgent
from .pagseguro import PagSeguroAgent
from .mercadopago import MercadoPagoAgent
from .google_calendar import GoogleCalendarAgent

__all__ = [
    "BaseAgent",
    "AgentResponse",
    "AgentRegistry",
    "AsaasAgent",
    "AsaasSandboxAgent",
    "SlackAgent",
    "EmailAgent",
    "PagSeguroAgent",
    "MercadoPagoAgent",
    "GoogleCalendarAgent",
]
