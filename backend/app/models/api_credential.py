"""API Credential model for storing encrypted API keys"""
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from app.db.base import Base


class APIProvider(str, enum.Enum):
    """Supported API providers"""
    # Payment providers
    ASAAS = "asaas"
    ASAAS_SANDBOX = "asaas_sandbox"
    PAGSEGURO = "pagseguro"
    MERCADOPAGO = "mercadopago"
    MERCADOPAGO_SANDBOX = "mercadopago_sandbox"
    # Productivity
    GOOGLE_CALENDAR = "google_calendar"
    # Communication
    EMAIL = "email"
    SLACK = "slack"
    # CRM & Marketing
    RDSTATION_CRM = "rdstation_crm"
    RDSTATION_MARKETING = "rdstation_marketing"
    # ERP
    CONTAAZUL = "contaazul"


class APICredential(Base):
    """API Credential model with encrypted token storage"""
    
    __tablename__ = "api_credentials"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Workspace association (credentials belong to workspace, shared by members)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    
    # Provider as string - validated by Python enum, stored as varchar
    # This avoids PostgreSQL enum sync issues
    provider = Column(String(50), nullable=False)
    nickname = Column(String(100), nullable=True)  # User-friendly name (e.g., "Conta Principal")
    
    # Encrypted token
    encrypted_token = Column(Text, nullable=False)
    
    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="api_credentials", foreign_keys=[user_id])
    workspace = relationship("Workspace", back_populates="api_credentials")
    
    def __repr__(self):
        return f"<APICredential(id={self.id}, user_id={self.user_id}, workspace_id={self.workspace_id}, provider={self.provider})>"
