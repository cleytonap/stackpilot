"""Workspace API Endpoints"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import get_current_active_user
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.workspace import (
    WorkspaceCreate, WorkspaceUpdate, WorkspaceResponse, WorkspaceWithRole,
    WorkspaceListResponse, WorkspaceMemberCreate, WorkspaceMemberUpdate,
    WorkspaceMemberResponse, MemberListResponse, WorkspaceInviteCreate,
    WorkspaceInviteResponse, AcceptInviteRequest, JoinWorkspaceRequest,
    SwitchWorkspaceRequest
)
from app.services.workspace_service import WorkspaceService

router = APIRouter()


# ==================== Workspace CRUD ====================

@router.get("/", response_model=WorkspaceListResponse)
def list_my_workspaces(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List all workspaces the current user belongs to"""
    service = WorkspaceService(db)
    workspaces = service.get_user_workspaces(current_user.id)
    
    workspace_list = []
    for ws in workspaces:
        role = service.get_user_role_in_workspace(current_user.id, ws.id)
        member = db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.user_id == current_user.id
        ).first()
        
        workspace_list.append(WorkspaceWithRole(
            id=ws.id,
            name=ws.name,
            slug=ws.slug,
            company_name=ws.company_name,
            company_cnpj=ws.company_cnpj,
            company_size=ws.company_size,
            business_area=ws.business_area,
            is_active=ws.is_active,
            created_at=ws.created_at,
            updated_at=ws.updated_at,
            member_count=len(service.get_workspace_members(ws.id)),
            role=role,
            joined_at=member.joined_at if member else None
        ))
    
    return WorkspaceListResponse(workspaces=workspace_list, total=len(workspace_list))


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    data: WorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new workspace"""
    service = WorkspaceService(db)
    
    workspace = service.create_workspace(
        owner=current_user,
        name=data.name,
        company_name=data.company_name,
        company_cnpj=data.company_cnpj,
        company_size=data.company_size,
        business_area=data.business_area
    )
    
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=1
    )


@router.get("/current", response_model=WorkspaceWithRole)
def get_current_workspace(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get user's current active workspace"""
    service = WorkspaceService(db)
    
    workspace = None
    if current_user.current_workspace_id:
        workspace = service.get_workspace_by_id(current_user.current_workspace_id)
    
    if not workspace:
        # Get first available workspace
        workspaces = service.get_user_workspaces(current_user.id)
        if workspaces:
            workspace = workspaces[0]
            current_user.current_workspace_id = workspace.id
            db.commit()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No workspace found. Please create one."
        )
    
    role = service.get_user_role_in_workspace(current_user.id, workspace.id)
    member = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == workspace.id,
        WorkspaceMember.user_id == current_user.id
    ).first()
    
    return WorkspaceWithRole(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=len(service.get_workspace_members(workspace.id)),
        role=role,
        joined_at=member.joined_at if member else None
    )


@router.post("/switch", response_model=WorkspaceWithRole)
def switch_workspace(
    data: SwitchWorkspaceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Switch to a different workspace"""
    service = WorkspaceService(db)
    
    # Verify user is member of workspace
    if not service.is_workspace_member(current_user.id, data.workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this workspace"
        )
    
    workspace = service.get_workspace_by_id(data.workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    # Update current workspace
    current_user.current_workspace_id = workspace.id
    db.commit()
    
    role = service.get_user_role_in_workspace(current_user.id, workspace.id)
    
    return WorkspaceWithRole(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=len(service.get_workspace_members(workspace.id)),
        role=role,
        joined_at=None
    )


@router.get("/{workspace_id}", response_model=WorkspaceWithRole)
def get_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get a specific workspace"""
    service = WorkspaceService(db)
    
    # Verify membership
    if not service.is_workspace_member(current_user.id, workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this workspace"
        )
    
    workspace = service.get_workspace_by_id(workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    
    return WorkspaceWithRole(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=len(service.get_workspace_members(workspace_id)),
        role=role,
        joined_at=None
    )


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: int,
    data: WorkspaceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update workspace (admin/owner only)"""
    service = WorkspaceService(db)
    
    # Verify admin role
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    if role not in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can update workspace"
        )
    
    workspace = service.get_workspace_by_id(workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    # Update fields
    if data.name is not None:
        workspace.name = data.name
    if data.company_name is not None:
        workspace.company_name = data.company_name
    if data.company_cnpj is not None:
        workspace.company_cnpj = data.company_cnpj
    if data.company_size is not None:
        workspace.company_size = data.company_size
    if data.business_area is not None:
        workspace.business_area = data.business_area
    
    db.commit()
    db.refresh(workspace)
    
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=len(service.get_workspace_members(workspace_id))
    )


# ==================== Members ====================

@router.get("/{workspace_id}/members", response_model=MemberListResponse)
def list_workspace_members(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List all members of a workspace"""
    service = WorkspaceService(db)
    
    # Verify membership
    if not service.is_workspace_member(current_user.id, workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this workspace"
        )
    
    members = service.get_workspace_members(workspace_id)
    
    member_list = []
    for m in members:
        member_list.append(WorkspaceMemberResponse(
            id=m.id,
            user_id=m.user_id,
            workspace_id=m.workspace_id,
            role=m.role,
            is_active=m.is_active,
            joined_at=m.joined_at,
            email=m.user.email if m.user else None,
            full_name=m.user.full_name if m.user else None
        ))
    
    return MemberListResponse(members=member_list, total=len(member_list))


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=status.HTTP_201_CREATED)
def add_workspace_member(
    workspace_id: int,
    data: WorkspaceMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Add a member to workspace (admin/owner only)"""
    service = WorkspaceService(db)
    
    # Verify admin role
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    if role not in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can add members"
        )
    
    # Find user by email
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    try:
        member = service.add_member(
            workspace_id=workspace_id,
            user_id=user.id,
            role=data.role,
            invited_by=current_user.id
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    return WorkspaceMemberResponse(
        id=member.id,
        user_id=member.user_id,
        workspace_id=member.workspace_id,
        role=member.role,
        is_active=member.is_active,
        joined_at=member.joined_at,
        email=user.email,
        full_name=user.full_name
    )


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_workspace_member(
    workspace_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Remove a member from workspace (admin/owner only)"""
    service = WorkspaceService(db)
    
    # Verify admin role
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    if role not in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can remove members"
        )
    
    try:
        service.remove_member(workspace_id, user_id, current_user.id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ==================== Join/Invite ====================

@router.post("/join", response_model=WorkspaceWithRole)
def join_workspace_by_link(
    data: JoinWorkspaceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Join a workspace using public invite link"""
    service = WorkspaceService(db)
    
    success, message = service.join_by_invite_token(data.invite_token, current_user)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    # Get the workspace they just joined
    workspace = db.query(Workspace).filter(
        Workspace.invite_token == data.invite_token
    ).first()
    
    role = service.get_user_role_in_workspace(current_user.id, workspace.id)
    
    return WorkspaceWithRole(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        company_name=workspace.company_name,
        company_cnpj=workspace.company_cnpj,
        company_size=workspace.company_size,
        business_area=workspace.business_area,
        is_active=workspace.is_active,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        member_count=len(service.get_workspace_members(workspace.id)),
        role=role,
        joined_at=None
    )


@router.get("/{workspace_id}/invite-link")
def get_invite_link(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get workspace's public invite link (admin/owner only)"""
    service = WorkspaceService(db)
    
    # Verify admin role
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    if role not in [WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can get invite link"
        )
    
    workspace = service.get_workspace_by_id(workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    return {"invite_token": workspace.invite_token}


@router.post("/{workspace_id}/regenerate-invite")
def regenerate_invite_link(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Regenerate workspace's public invite link (owner only)"""
    service = WorkspaceService(db)
    
    # Verify owner role
    role = service.get_user_role_in_workspace(current_user.id, workspace_id)
    if role != WorkspaceRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can regenerate invite link"
        )
    
    workspace = service.get_workspace_by_id(workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    workspace.regenerate_invite_token()
    db.commit()
    
    return {"invite_token": workspace.invite_token}
