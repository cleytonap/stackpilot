"""
Channels Package - Adaptadores para canais de atendimento

Este pacote contém:
- Base adapter abstrata para todos os canais
- Implementações específicas (WhatsApp, Instagram, etc.)
- Gerenciador de mensagens unificado
"""

from app.channels.base import BaseChannelAdapter, ChannelMessage, ChannelResponse

__all__ = [
    "BaseChannelAdapter",
    "ChannelMessage",
    "ChannelResponse",
]
