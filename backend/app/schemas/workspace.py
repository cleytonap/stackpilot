"""Workspace Schemas for API requests/responses"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ===== Workspace =====
class WorkspaceBase(BaseModel):
    """Base workspace schema"""
    name: str = Field(..., min_length=1, max_length=200)
    company_name: Optional[str] = Field(None, max_length=200)
    company_cnpj: Optional[str] = Field(None, max_length=18)
    company_size: Optional[str] = None
    business_area: Optional[str] = None


class WorkspaceCreate(WorkspaceBase):
    """Schema for creating a workspace"""
    pass


class WorkspaceUpdate(BaseModel):
    """Schema for updating a workspace"""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    company_name: Optional[str] = Field(None, max_length=200)
    company_cnpj: Optional[str] = Field(None, max_length=18)
    company_size: Optional[str] = None
    business_area: Optional[str] = None


class WorkspaceResponse(WorkspaceBase):
    """Workspace response"""
    id: int
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    member_count: Optional[int] = None
    
    class Config:
        from_attributes = True


class WorkspaceWithRole(WorkspaceResponse):
    """Workspace response including user's role"""
    role: str
    joined_at: Optional[datetime] = None


# ===== Workspace Member =====
class WorkspaceMemberBase(BaseModel):
    """Base member schema"""
    role: str = "member"


class WorkspaceMemberCreate(BaseModel):
    """Schema for adding a member"""
    email: str
    role: str = "member"


class WorkspaceMemberUpdate(BaseModel):
    """Schema for updating a member"""
    role: Optional[str] = None
    is_active: Optional[bool] = None


class WorkspaceMemberResponse(BaseModel):
    """Member response"""
    id: int
    user_id: int
    workspace_id: int
    role: str
    is_active: bool
    joined_at: Optional[datetime]
    
    # User info
    email: Optional[str] = None
    full_name: Optional[str] = None
    
    class Config:
        from_attributes = True


# ===== Workspace Invite =====
class WorkspaceInviteCreate(BaseModel):
    """Schema for creating an invite"""
    email: str
    role: str = "member"


class WorkspaceInviteResponse(BaseModel):
    """Invite response"""
    id: int
    workspace_id: int
    email: str
    role: str
    is_used: bool
    expires_at: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True


class AcceptInviteRequest(BaseModel):
    """Schema for accepting an invite"""
    token: str


class JoinWorkspaceRequest(BaseModel):
    """Schema for joining via public link"""
    invite_token: str


# ===== List Responses =====
class WorkspaceListResponse(BaseModel):
    """List of workspaces"""
    workspaces: List[WorkspaceWithRole]
    total: int


class MemberListResponse(BaseModel):
    """List of workspace members"""
    members: List[WorkspaceMemberResponse]
    total: int


# ===== Switch Workspace =====
class SwitchWorkspaceRequest(BaseModel):
    """Schema for switching current workspace"""
    workspace_id: int
