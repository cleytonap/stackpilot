"""Lead and Invite Schemas"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr


# Lead Schemas
class LeadCreate(BaseModel):
    name: str
    email: EmailStr
    company: Optional[str] = None
    captcha_token: str


class LeadResponse(BaseModel):
    id: int
    name: str
    email: str
    company: Optional[str]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class LeadListResponse(BaseModel):
    leads: list[LeadResponse]
    total: int


# Invite Schemas
class InviteCreate(BaseModel):
    email: EmailStr
    lead_id: Optional[int] = None


class InviteResponse(BaseModel):
    id: int
    token: str
    email: str
    is_used: bool
    expires_at: Optional[datetime]
    created_at: datetime
    invite_url: Optional[str] = None

    class Config:
        from_attributes = True


class InviteAccept(BaseModel):
    token: str
    full_name: str
    password: str


# Password Reset Schemas
class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str


class PasswordResetResponse(BaseModel):
    message: str
