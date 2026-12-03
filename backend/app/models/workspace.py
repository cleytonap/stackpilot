"""
Workspace Model

Represents a company/organization workspace that can have multiple users.
This enables multi-tenant architecture where:
- A company can have multiple team members
- Each member has a role within the workspace
- Subscription/billing is per workspace, not per user
- API credentials and dashboards belong to workspaces
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.db.base import Base
import enum
import secrets


class WorkspaceRole(str, enum.Enum):
    """Roles within a workspace"""
    OWNER = "owner"         # Full access, can delete workspace, manage billing
    ADMIN = "admin"         # Can manage members, credentials, settings
    MEMBER = "member"       # Can use features, view data
    VIEWER = "viewer"       # Read-only access


class Workspace(Base):
    """
    Workspace/Organization model.
    
    Represents a company or team that uses StackPilot.
    All resources (credentials, dashboards, usage) are scoped to a workspace.
    """
    
    __tablename__ = "workspaces"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Workspace identification
    name = Column(String(200), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)  # URL-friendly identifier
    
    # Company info (moved from User for multi-user scenarios)
    company_name = Column(String(200), nullable=True)
    company_cnpj = Column(String(18), nullable=True)
    company_size = Column(String(20), nullable=True)
    business_area = Column(String(50), nullable=True)
    
    # Settings
    is_active = Column(Boolean, default=True)
    settings = Column(Text, nullable=True)  # JSON for additional settings
    # Timezone for quota reset calculations (IANA, e.g. "America/Sao_Paulo")
    timezone = Column(String(50), nullable=False, default="America/Sao_Paulo")

    # Invite token for joining workspace
    invite_token = Column(String(64), unique=True, nullable=True, index=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    members = relationship("WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan")
    subscription = relationship("Subscription", back_populates="workspace", uselist=False, cascade="all, delete-orphan")
    api_credentials = relationship("APICredential", back_populates="workspace", cascade="all, delete-orphan")
    
    # Multicanal relationships
    channels = relationship("Channel", back_populates="workspace", cascade="all, delete-orphan")
    contacts = relationship("Contact", back_populates="workspace", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="workspace", cascade="all, delete-orphan")
    ai_config = relationship("AIConfig", back_populates="workspace", uselist=False, cascade="all, delete-orphan")
    knowledge_documents = relationship("KnowledgeDocument", back_populates="workspace", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Workspace {self.slug}>"
    
    @staticmethod
    def generate_slug(name: str) -> str:
        """Generate URL-friendly slug from name"""
        import re
        # Convert to lowercase, replace spaces with hyphens
        slug = name.lower().strip()
        slug = re.sub(r'[^\w\s-]', '', slug)
        slug = re.sub(r'[\s_]+', '-', slug)
        # Add random suffix for uniqueness
        suffix = secrets.token_hex(4)
        return f"{slug}-{suffix}"
    
    @staticmethod
    def generate_invite_token() -> str:
        """Generate secure invite token"""
        return secrets.token_urlsafe(32)
    
    def regenerate_invite_token(self):
        """Regenerate the invite token"""
        self.invite_token = self.generate_invite_token()


class WorkspaceMember(Base):
    """
    Workspace membership model.
    
    Links users to workspaces with specific roles.
    A user can be a member of multiple workspaces.
    """
    
    __tablename__ = "workspace_members"
    
    id = Column(Integer, primary_key=True, index=True)
    
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Role within workspace
    role = Column(String(20), default=WorkspaceRole.MEMBER.value, nullable=False)
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Invitation tracking
    invited_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    invited_at = Column(DateTime, nullable=True)
    joined_at = Column(DateTime, default=datetime.utcnow)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="members")
    user = relationship("User", foreign_keys=[user_id], back_populates="workspace_memberships")
    inviter = relationship("User", foreign_keys=[invited_by])
    
    # Ensure unique user per workspace
    __table_args__ = (
        UniqueConstraint('workspace_id', 'user_id', name='uq_workspace_member'),
    )
    
    def __repr__(self):
        return f"<WorkspaceMember workspace={self.workspace_id} user={self.user_id} role={self.role}>"
    
    def is_owner(self) -> bool:
        return self.role == WorkspaceRole.OWNER.value
    
    def is_admin(self) -> bool:
        return self.role in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value]
    
    def can_manage_members(self) -> bool:
        return self.is_admin()
    
    def can_manage_credentials(self) -> bool:
        return self.role in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value, WorkspaceRole.MEMBER.value]
    
    def can_view(self) -> bool:
        return True  # All members can view


class WorkspaceInvite(Base):
    """
    Pending workspace invitations.
    
    Tracks invites sent to users who haven't joined yet.
    """
    
    __tablename__ = "workspace_invites"
    
    id = Column(Integer, primary_key=True, index=True)
    
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Invite details
    email = Column(String(255), nullable=False, index=True)
    role = Column(String(20), default=WorkspaceRole.MEMBER.value, nullable=False)
    token = Column(String(100), unique=True, nullable=False, index=True)
    
    # Status
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    
    # Tracking
    invited_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    used_at = Column(DateTime, nullable=True)
    
    # Relationships
    workspace = relationship("Workspace")
    inviter = relationship("User")
    
    def __repr__(self):
        return f"<WorkspaceInvite workspace={self.workspace_id} email={self.email}>"
    
    def is_valid(self) -> bool:
        """Check if invite is still valid"""
        if self.is_used:
            return False
        if datetime.utcnow() > self.expires_at:
            return False
        return True
    
    @staticmethod
    def generate_token() -> str:
        return secrets.token_urlsafe(32)
