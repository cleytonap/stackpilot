"""User Model"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.db.base import Base
import enum


class UserRole(str, enum.Enum):
    """User roles for access control"""
    USER = "user"
    ADMIN = "admin"


class User(Base):
    """User model for authentication and authorization"""
    
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)  # Deprecated, use role instead
    role = Column(String(20), default=UserRole.USER.value, nullable=False)
    
    # Email verification
    email_verified = Column(Boolean, default=False)
    email_verified_at = Column(DateTime, nullable=True)
    
    # WhatsApp linking (for owner-facing bot)
    whatsapp_phone = Column(String(20), unique=True, nullable=True, index=True)
    whatsapp_verified = Column(Boolean, default=False)
    whatsapp_verified_at = Column(DateTime, nullable=True)

    # Company information (for PMEs)
    company_name = Column(String(200), nullable=True)
    company_cnpj = Column(String(18), nullable=True)  # Format: XX.XXX.XXX/XXXX-XX
    company_size = Column(String(20), nullable=True)  # solo, micro, small, medium, large
    business_area = Column(String(50), nullable=True)  # ecommerce, services, saas, etc.
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Current workspace (for quick access)
    current_workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    
    # Relationships
    api_credentials = relationship("APICredential", back_populates="user", cascade="all, delete-orphan", foreign_keys="APICredential.user_id")
    chat_messages = relationship("ChatMessage", back_populates="user", cascade="all, delete-orphan")
    workspace_memberships = relationship("WorkspaceMember", back_populates="user", foreign_keys="WorkspaceMember.user_id", cascade="all, delete-orphan")
    connect_tokens = relationship("ConnectToken", back_populates="user", cascade="all, delete-orphan")
    current_workspace = relationship("Workspace", foreign_keys=[current_workspace_id])
    
    # Multicanal: conversas atribuídas a este usuário para atendimento humano
    assigned_conversations = relationship("Conversation", back_populates="assigned_user", foreign_keys="Conversation.assigned_user_id")
    
    def __repr__(self):
        return f"<User {self.email}>"
    
    def get_workspaces(self):
        """Get all workspaces user belongs to"""
        return [m.workspace for m in self.workspace_memberships if m.is_active]
    
    def get_primary_workspace(self):
        """Get user's primary workspace (first owned or first joined)"""
        # Try current workspace first
        if self.current_workspace_id:
            return self.current_workspace
        # Then try to find owned workspace
        for m in self.workspace_memberships:
            if m.is_active and m.is_owner():
                return m.workspace
        # Otherwise return first active workspace
        for m in self.workspace_memberships:
            if m.is_active:
                return m.workspace
        return None
