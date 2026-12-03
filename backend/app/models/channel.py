"""
Channel Model - Canais de atendimento (WhatsApp, Instagram, etc.)

Cada workspace pode ter múltiplos canais configurados.
O cliente configura o provedor (360dialog, Twilio, etc.) e insere o token.
"""

import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship

from app.db.base import Base


class ChannelType(str, enum.Enum):
    """Tipos de canais suportados"""
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    TELEGRAM = "telegram"
    AIRBNB = "airbnb"
    MESSENGER = "messenger"
    EMAIL = "email"
    WEBCHAT = "webchat"


class ChannelProvider(str, enum.Enum):
    """Provedores de API para cada canal"""
    # WhatsApp providers
    WHATSAPP_360DIALOG = "360dialog"
    WHATSAPP_TWILIO = "twilio"
    WHATSAPP_META_CLOUD = "meta_cloud"
    
    # Instagram/Messenger
    META_GRAPH = "meta_graph"
    
    # Telegram
    TELEGRAM_BOT = "telegram_bot"
    
    # Airbnb
    AIRBNB_API = "airbnb_api"
    
    # Generic
    WEBHOOK = "webhook"


class ChannelStatus(str, enum.Enum):
    """Status do canal"""
    PENDING = "pending"        # Aguardando configuração
    ACTIVE = "active"          # Funcionando
    PAUSED = "paused"          # Pausado pelo usuário
    ERROR = "error"            # Erro de conexão
    DISCONNECTED = "disconnected"  # Desconectado


class Channel(Base):
    """
    Canal de atendimento configurado pelo cliente.
    
    Exemplo: WhatsApp via 360dialog para o workspace X
    """
    __tablename__ = "channels"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Relacionamento com workspace
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    
    # Tipo e provedor
    channel_type = Column(Enum(ChannelType), nullable=False)
    provider = Column(Enum(ChannelProvider), nullable=False)
    
    # Identificação do canal
    name = Column(String(100), nullable=False)  # Ex: "WhatsApp Principal"
    identifier = Column(String(100))  # Ex: "+5511999999999" ou "@instagram_handle"
    
    # Credenciais (criptografadas)
    encrypted_token = Column(Text, nullable=False)
    webhook_secret = Column(String(255))  # Para validar webhooks recebidos
    
    # Configuração adicional específica do provedor
    provider_config = Column(JSON, default=dict)  # Ex: {"phone_number_id": "123"}
    
    # Status
    status = Column(Enum(ChannelStatus), default=ChannelStatus.PENDING)
    status_message = Column(String(500))  # Mensagem de erro ou info
    last_health_check = Column(DateTime)
    
    # Tipo de canal: owner bot (StackPilot ↔ SME owner) vs B2B (workspace bot ↔ end-customer)
    is_owner_channel = Column(Boolean, default=False)

    # Configurações de atendimento
    is_active = Column(Boolean, default=True)
    auto_reply_enabled = Column(Boolean, default=True)
    operating_hours_enabled = Column(Boolean, default=False)
    operating_hours = Column(JSON)  # {"start": "08:00", "end": "22:00", "timezone": "America/Sao_Paulo"}
    out_of_hours_message = Column(Text)  # Mensagem fora do horário
    
    # Webhook URL gerado pelo sistema
    webhook_url = Column(String(500))  # https://api.stackpilot.com/webhooks/channel/{channel_id}
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="channels")
    conversations = relationship("Conversation", back_populates="channel")
    
    def __repr__(self):
        return f"<Channel(id={self.id}, type={self.channel_type}, name={self.name})>"
