"""
Contact Model - Contatos que interagem via canais de atendimento

Um contato representa uma pessoa que envia mensagens via WhatsApp, Instagram, etc.
Pode ser mapeado a um cliente existente nas integrações (Asaas, etc.)
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship

from app.db.base import Base


class Contact(Base):
    """
    Contato externo que interage com o atendimento.
    
    Pode ser:
    - Um número de WhatsApp
    - Um perfil do Instagram
    - Um hóspede do Airbnb
    - etc.
    """
    __tablename__ = "contacts"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Relacionamento com workspace
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)

    # Vinculação opcional com User (para owner-facing bot)
    # Quando preenchido, permite acessar credenciais do dono via WhatsApp
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    # Identificação no canal (único por workspace + channel_type)
    channel_type = Column(String(50), nullable=False)  # "whatsapp", "instagram", etc.
    channel_identifier = Column(String(255), nullable=False)  # "+5511999999999" ou "instagram_user_id"
    
    # Informações do contato
    name = Column(String(255))  # Nome quando disponível
    profile_picture_url = Column(String(500))
    
    # Mapeamento para cliente nas integrações
    # Quando a IA identifica o contato como um cliente existente
    customer_mapping = Column(JSON, default=dict)
    # Exemplo: {
    #   "asaas": {"customer_id": "cus_xxx", "name": "João Silva"},
    #   "google_calendar": {"email": "joao@email.com"}
    # }
    
    # Metadados coletados pela IA durante conversas
    collected_data = Column(JSON, default=dict)
    # Exemplo: {
    #   "email": "joao@email.com",
    #   "cpf": "123.456.789-00",
    #   "preferred_time": "manhã"
    # }
    
    # Tags para organização
    tags = Column(JSON, default=list)  # ["vip", "inadimplente", "novo"]
    
    # Estatísticas
    total_conversations = Column(Integer, default=0)
    total_messages = Column(Integer, default=0)
    first_contact_at = Column(DateTime)
    last_contact_at = Column(DateTime)

    # Aquisição — rastreamento de origem
    signup_source = Column(String(50))  # "site", "instagram", "linkedin", "indicacao", "direct"

    # Preferências
    language = Column(String(10), default="pt-BR")
    timezone = Column(String(50))
    
    # Status
    is_blocked = Column(Boolean, default=False)
    blocked_reason = Column(String(255))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="contacts")
    user = relationship("User", backref="linked_contacts", foreign_keys=[user_id])
    conversations = relationship("Conversation", back_populates="contact")
    
    # Índice composto para busca rápida
    __table_args__ = (
        # Um contato é único por workspace + canal + identificador
        # Ex: workspace 1 + whatsapp + +5511999999999
        {"sqlite_autoincrement": True},
    )
    
    def __repr__(self):
        return f"<Contact(id={self.id}, channel={self.channel_type}, identifier={self.channel_identifier})>"
    
    def get_display_name(self) -> str:
        """Retorna nome para exibição"""
        if self.name:
            return self.name
        # Tenta pegar do mapeamento de cliente
        for provider, data in (self.customer_mapping or {}).items():
            if data.get("name"):
                return data["name"]
        # Fallback para identificador
        return self.channel_identifier
    
    def get_customer_id(self, provider: str) -> str | None:
        """Retorna ID do cliente em um provedor específico"""
        if not self.customer_mapping:
            return None
        provider_data = self.customer_mapping.get(provider, {})
        return provider_data.get("customer_id")
