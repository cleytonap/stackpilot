"""
ConnectToken Model - Tokens temporários para conexão segura de APIs

Quando um usuário faz onboarding via WhatsApp, recebe um link seguro
(https://stackpilot-ai.com/connect/<token>) para colar sua API key.
O token expira em 30 minutos e é de uso único.
"""

import uuid
from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class ConnectToken(Base):
    """Token temporário para conexão segura de API keys via link web."""
    
    __tablename__ = "connect_tokens"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User que vai receber a credencial
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Provider a ser conectado (ex: "asaas", "google_calendar")
    provider = Column(String(50), nullable=False)
    
    # Controle de expiração e uso
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    used_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="connect_tokens")
    
    @classmethod
    def create(cls, user_id: int, provider: str, expires_minutes: int = 30):
        """Cria um token com expiração padrão de 30 minutos."""
        return cls(
            user_id=user_id,
            provider=provider,
            expires_at=datetime.utcnow() + timedelta(minutes=expires_minutes),
        )
    
    @property
    def is_expired(self) -> bool:
        return datetime.utcnow() > self.expires_at
    
    @property
    def is_valid(self) -> bool:
        return not self.used and not self.is_expired
