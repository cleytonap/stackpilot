"""
Workspace Service

Handles workspace creation, member management, and workspace-scoped operations.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, List, Tuple
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceInvite, WorkspaceRole
from app.models.subscription import Subscription, PlanType

logger = logging.getLogger(__name__)


class WorkspaceService:
    """
    Service for managing workspaces and memberships.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_workspace(
        self,
        owner: User,
        name: str,
        company_name: Optional[str] = None,
        company_cnpj: Optional[str] = None,
        company_size: Optional[str] = None,
        business_area: Optional[str] = None,
    ) -> Workspace:
        """
        Create a new workspace with the user as owner.
        
        Args:
            owner: User who will be the workspace owner
            name: Workspace name
            company_name: Optional company name
            company_cnpj: Optional CNPJ
            company_size: Optional company size
            business_area: Optional business area
            
        Returns:
            Created workspace
        """
        # Generate unique slug
        slug = Workspace.generate_slug(name)
        
        # Ensure slug is unique
        while self.db.query(Workspace).filter(Workspace.slug == slug).first():
            slug = Workspace.generate_slug(name)
        
        # Create workspace
        workspace = Workspace(
            name=name,
            slug=slug,
            company_name=company_name or owner.company_name,
            company_cnpj=company_cnpj or owner.company_cnpj,
            company_size=company_size or owner.company_size,
            business_area=business_area or owner.business_area,
            invite_token=Workspace.generate_invite_token(),
        )
        
        self.db.add(workspace)
        self.db.flush()  # Get workspace ID
        
        # Add owner as member
        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner.id,
            role=WorkspaceRole.OWNER.value,
            joined_at=datetime.utcnow(),
        )
        self.db.add(member)
        
        # Create FREE subscription for workspace
        subscription = Subscription(
            workspace_id=workspace.id,
            plan_type=PlanType.FREE.value,
            is_active=True,
            current_period_start=datetime.utcnow(),
        )
        self.db.add(subscription)
        
        # Set as user's current workspace if they don't have one
        if not owner.current_workspace_id:
            owner.current_workspace_id = workspace.id
        
        self.db.commit()
        self.db.refresh(workspace)
        
        logger.info(f"Created workspace '{workspace.slug}' for user {owner.email}")
        
        return workspace
    
    def get_workspace_by_slug(self, slug: str) -> Optional[Workspace]:
        """Get workspace by slug"""
        return self.db.query(Workspace).filter(Workspace.slug == slug).first()
    
    def get_workspace_by_id(self, workspace_id: int) -> Optional[Workspace]:
        """Get workspace by ID"""
        return self.db.query(Workspace).filter(Workspace.id == workspace_id).first()
    
    def get_user_workspaces(self, user_id: int) -> List[Workspace]:
        """Get all workspaces a user belongs to"""
        memberships = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.is_active == True
        ).all()
        
        return [m.workspace for m in memberships]
    
    def get_user_role_in_workspace(self, user_id: int, workspace_id: int) -> Optional[str]:
        """Get user's role in a workspace"""
        member = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.is_active == True
        ).first()
        
        return member.role if member else None
    
    def is_workspace_member(self, user_id: int, workspace_id: int) -> bool:
        """Check if user is a member of workspace"""
        return self.get_user_role_in_workspace(user_id, workspace_id) is not None
    
    def add_member(
        self,
        workspace_id: int,
        user_id: int,
        role: str = WorkspaceRole.MEMBER.value,
        invited_by: Optional[int] = None
    ) -> WorkspaceMember:
        """
        Add a user to a workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User ID to add
            role: Role to assign
            invited_by: User ID who invited
            
        Returns:
            Created membership
        """
        # Check if already a member
        existing = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id
        ).first()
        
        if existing:
            if not existing.is_active:
                # Reactivate
                existing.is_active = True
                existing.role = role
                self.db.commit()
                return existing
            raise ValueError("User is already a member of this workspace")
        
        member = WorkspaceMember(
            workspace_id=workspace_id,
            user_id=user_id,
            role=role,
            invited_by=invited_by,
            invited_at=datetime.utcnow() if invited_by else None,
            joined_at=datetime.utcnow(),
        )
        
        self.db.add(member)
        self.db.commit()
        self.db.refresh(member)
        
        return member
    
    def remove_member(self, workspace_id: int, user_id: int, removed_by: int) -> bool:
        """
        Remove a user from workspace.
        
        Args:
            workspace_id: Workspace ID
            user_id: User ID to remove
            removed_by: User ID performing removal
            
        Returns:
            True if removed
        """
        member = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.is_active == True
        ).first()
        
        if not member:
            return False
        
        # Can't remove owner
        if member.role == WorkspaceRole.OWNER.value:
            raise ValueError("Cannot remove workspace owner")
        
        member.is_active = False
        self.db.commit()
        
        return True
    
    def update_member_role(self, workspace_id: int, user_id: int, new_role: str) -> bool:
        """Update member's role in workspace"""
        member = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.is_active == True
        ).first()
        
        if not member:
            return False
        
        # Can't change owner's role (must transfer ownership instead)
        if member.role == WorkspaceRole.OWNER.value and new_role != WorkspaceRole.OWNER.value:
            raise ValueError("Cannot demote owner. Transfer ownership first.")
        
        member.role = new_role
        self.db.commit()
        
        return True
    
    def create_invite(
        self,
        workspace_id: int,
        email: str,
        role: str,
        invited_by: int,
        expires_hours: int = 72
    ) -> WorkspaceInvite:
        """
        Create invitation for a new member.
        
        Args:
            workspace_id: Workspace ID
            email: Email to invite
            role: Role to assign
            invited_by: User ID sending invite
            expires_hours: Hours until invite expires
            
        Returns:
            Created invite
        """
        invite = WorkspaceInvite(
            workspace_id=workspace_id,
            email=email.lower(),
            role=role,
            token=WorkspaceInvite.generate_token(),
            invited_by=invited_by,
            expires_at=datetime.utcnow() + timedelta(hours=expires_hours),
        )
        
        self.db.add(invite)
        self.db.commit()
        self.db.refresh(invite)
        
        return invite
    
    def accept_invite(self, token: str, user: User) -> Tuple[bool, str]:
        """
        Accept workspace invitation.
        
        Args:
            token: Invite token
            user: User accepting invite
            
        Returns:
            Tuple of (success, message)
        """
        invite = self.db.query(WorkspaceInvite).filter(
            WorkspaceInvite.token == token
        ).first()
        
        if not invite:
            return False, "Convite não encontrado."
        
        if not invite.is_valid():
            return False, "Convite expirado ou já utilizado."
        
        if invite.email.lower() != user.email.lower():
            return False, "Este convite foi enviado para outro email."
        
        # Add user to workspace
        try:
            self.add_member(
                workspace_id=invite.workspace_id,
                user_id=user.id,
                role=invite.role,
                invited_by=invite.invited_by
            )
        except ValueError as e:
            return False, str(e)
        
        # Mark invite as used
        invite.is_used = True
        invite.used_at = datetime.utcnow()
        self.db.commit()
        
        return True, "Você entrou no workspace com sucesso!"
    
    def join_by_invite_token(self, invite_token: str, user: User) -> Tuple[bool, str]:
        """
        Join workspace using public invite token.
        
        Args:
            invite_token: Workspace's public invite token
            user: User joining
            
        Returns:
            Tuple of (success, message)
        """
        workspace = self.db.query(Workspace).filter(
            Workspace.invite_token == invite_token,
            Workspace.is_active == True
        ).first()
        
        if not workspace:
            return False, "Link de convite inválido."
        
        # Check if already a member
        if self.is_workspace_member(user.id, workspace.id):
            return False, "Você já é membro deste workspace."
        
        # Add as member
        self.add_member(workspace.id, user.id, WorkspaceRole.MEMBER.value)
        
        return True, f"Você entrou no workspace '{workspace.name}'!"
    
    def get_workspace_members(self, workspace_id: int) -> List[WorkspaceMember]:
        """Get all active members of a workspace"""
        return self.db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.is_active == True
        ).all()
    
    def get_workspace_subscription(self, workspace_id: int) -> Optional[Subscription]:
        """Get workspace's subscription"""
        return self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()


def create_default_workspace_for_user(db: Session, user: User) -> Workspace:
    """
    Create a default workspace for a new user.
    
    Called during registration to ensure every user has at least one workspace.
    """
    service = WorkspaceService(db)
    
    # Use company name or user's name for workspace name
    workspace_name = user.company_name or f"{user.full_name or user.email.split('@')[0]}'s Workspace"
    
    return service.create_workspace(
        owner=user,
        name=workspace_name,
        company_name=user.company_name,
        company_cnpj=user.company_cnpj,
        company_size=user.company_size,
        business_area=user.business_area,
    )
