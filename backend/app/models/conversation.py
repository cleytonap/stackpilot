"""
Conversation Model - Conversas nos canais de atendimento

Uma conversa agrupa mensagens trocadas com um contato em um canal.
Segue o conceito de "sessão de 24h" do WhatsApp.
"""

import enum
from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship

from app.db.base import Base


class ConversationStatus(str, enum.Enum):
    """Status da conversa"""
    ACTIVE = "active"          # Em andamento
    WAITING_REPLY = "waiting_reply"  # Aguardando resposta do contato
    WAITING_HUMAN = "waiting_human"  # Transferido para humano
    RESOLVED = "resolved"      # Resolvida
    EXPIRED = "expired"        # Expirada (sem interação)


class ConversationPriority(str, enum.Enum):
    """Prioridade da conversa"""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class Conversation(Base):
    """
    Conversa com um contato em um canal.
    
    Uma nova conversa é criada quando:
    - Contato envia primeira mensagem
    - Ou após período de inatividade (ex: 24h)
    """
    __tablename__ = "conversations"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Relacionamentos principais
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id"), nullable=False, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id"), nullable=False, index=True)
    
    # Atendente humano (se houver handoff)
    assigned_user_id = Column(Integer, ForeignKey("users.id"), index=True)
    
    # Status e prioridade
    status = Column(Enum(ConversationStatus), default=ConversationStatus.ACTIVE)
    priority = Column(Enum(ConversationPriority), default=ConversationPriority.NORMAL)
    
    # Contadores
    message_count = Column(Integer, default=0)
    ai_message_count = Column(Integer, default=0)
    human_message_count = Column(Integer, default=0)
    
    # Contexto da conversa (usado pelo LLM)
    context_summary = Column(Text)  # Resumo gerado pela IA
    detected_intent = Column(String(100))  # Intenção principal detectada
    detected_sentiment = Column(String(50))  # positivo, neutro, negativo
    
    # Ações pendentes de confirmação
    pending_action = Column(JSON)
    # Exemplo: {
    #   "action": "asaas_create_payment",
    #   "params": {"customer": "cus_xxx", "value": 100.00},
    #   "awaiting_confirmation": true,
    #   "expires_at": "2024-01-15T10:00:00Z"
    # }
    
    # Tags e categorização
    tags = Column(JSON, default=list)
    category = Column(String(100))  # "financeiro", "agendamento", "duvida", etc.
    
    # Métricas de qualidade
    first_response_time_seconds = Column(Integer)  # Tempo até primeira resposta
    resolution_time_seconds = Column(Integer)  # Tempo total até resolver
    csat_score = Column(Integer)  # 1-5 se cliente avaliar
    
    # Controle de sessão (WhatsApp 24h window)
    session_started_at = Column(DateTime)
    session_expires_at = Column(DateTime)
    is_session_active = Column(Boolean, default=True)
    
    # Timestamps
    started_at = Column(DateTime, default=datetime.utcnow)
    last_message_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="conversations")
    channel = relationship("Channel", back_populates="conversations")
    contact = relationship("Contact", back_populates="conversations")
    assigned_user = relationship("User", back_populates="assigned_conversations")
    messages = relationship("ConversationMessage", back_populates="conversation", order_by="ConversationMessage.created_at")
    
    def __repr__(self):
        return f"<Conversation(id={self.id}, contact_id={self.contact_id}, status={self.status})>"
    
    def is_within_session_window(self) -> bool:
        """Verifica se ainda está dentro da janela de sessão (24h para WhatsApp)"""
        if not self.session_expires_at:
            return True
        return datetime.utcnow() < self.session_expires_at
    
    def refresh_session(self, hours: int = 24):
        """Renova a janela de sessão"""
        self.session_started_at = datetime.utcnow()
        self.session_expires_at = datetime.utcnow() + timedelta(hours=hours)
        self.is_session_active = True
    


class MessageDirection(str, enum.Enum):
    """Direção da mensagem"""
    INBOUND = "inbound"    # Recebida do contato
    OUTBOUND = "outbound"  # Enviada para o contato


class MessageSender(str, enum.Enum):
    """Quem enviou a mensagem"""
    CONTACT = "contact"  # Cliente/contato externo
    AI = "ai"            # Assistente IA
    HUMAN = "human"      # Atendente humano
    SYSTEM = "system"    # Mensagem do sistema


class MessageStatus(str, enum.Enum):
    """Status de entrega da mensagem"""
    PENDING = "pending"      # Aguardando envio
    SENT = "sent"            # Enviada ao provedor
    DELIVERED = "delivered"  # Entregue ao destinatário
    READ = "read"            # Lida pelo destinatário
    FAILED = "failed"        # Falha no envio


class ConversationMessage(Base):
    """
    Mensagem individual em uma conversa.
    """
    __tablename__ = "conversation_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Relacionamento
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id"), nullable=False, index=True)
    
    # Direção e remetente
    direction = Column(Enum(MessageDirection), nullable=False)
    sender = Column(Enum(MessageSender), nullable=False)
    sender_user_id = Column(Integer, ForeignKey("users.id"))  # Se sender=human
    
    # Conteúdo
    content_type = Column(String(50), default="text")  # text, image, audio, document, location
    content = Column(Text, nullable=False)
    media_url = Column(String(500))  # URL da mídia se não for texto
    media_mime_type = Column(String(100))
    
    # IDs do provedor
    provider_message_id = Column(String(255))  # ID da mensagem no WhatsApp/Instagram
    provider_status = Column(String(50))  # Status reportado pelo provedor
    
    # Status de entrega
    status = Column(Enum(MessageStatus), default=MessageStatus.PENDING)
    status_updated_at = Column(DateTime)
    error_message = Column(String(500))
    
    # Metadados da IA (quando sender=ai)
    ai_metadata = Column(JSON)
    # Exemplo: {
    #   "model": "gpt-4",
    #   "tokens_used": 150,
    #   "tools_called": ["asaas_get_balance"],
    #   "confidence": 0.95,
    #   "processing_time_ms": 2500
    # }
    
    # Ação executada (se a mensagem resultou em ação)
    action_executed = Column(JSON)
    # Exemplo: {
    #   "action": "asaas_create_payment",
    #   "params": {"customer": "cus_xxx", "value": 100},
    #   "result": {"success": true, "payment_id": "pay_xxx"},
    #   "required_confirmation": true,
    #   "confirmed_at": "2024-01-15T10:00:00Z"
    # }
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    conversation = relationship("Conversation", back_populates="messages")
    channel = relationship("Channel")
    sender_user = relationship("User")
    
    def __repr__(self):
        return f"<Message(id={self.id}, direction={self.direction}, sender={self.sender})>"
