"""Auth Schemas for login, tokens, etc"""
from typing import Optional
from pydantic import BaseModel, EmailStr


# ===== Login Request =====
class LoginRequest(BaseModel):
    """Schema for login request"""
    email: EmailStr
    password: str


# ===== Token Response =====
class Token(BaseModel):
    """Schema for JWT token response"""
    access_token: str
    token_type: str = "bearer"


# ===== Token Data (payload) =====
class TokenData(BaseModel):
    """Schema for JWT token data/payload"""
    user_id: Optional[int] = None
    email: Optional[str] = None
