"""User Schemas for API requests/responses"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


# ===== Base User Schema =====
class UserBase(BaseModel):
    """Base user schema with common attributes"""
    email: EmailStr
    full_name: Optional[str] = None


# ===== User Create (Register) =====
class UserCreate(UserBase):
    """Schema for user registration"""
    password: str = Field(..., min_length=6, max_length=100)
    
    # Company info (optional at registration)
    company_name: Optional[str] = Field(None, max_length=200)
    company_cnpj: Optional[str] = Field(None, max_length=18)
    company_size: Optional[str] = None
    business_area: Optional[str] = None
    
    # Captcha token
    captcha_token: Optional[str] = None


# ===== User Update =====
class UserUpdate(BaseModel):
    """Schema for user updates"""
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    password: Optional[str] = Field(None, min_length=6, max_length=100)
    company_name: Optional[str] = Field(None, max_length=200)
    company_cnpj: Optional[str] = Field(None, max_length=18)
    company_size: Optional[str] = None
    business_area: Optional[str] = None


# ===== User Response =====
class UserResponse(UserBase):
    """Schema for user response (no password)"""
    id: int
    is_active: bool
    is_superuser: bool
    role: str = "user"
    email_verified: bool = False
    
    # Company info
    company_name: Optional[str] = None
    company_cnpj: Optional[str] = None
    company_size: Optional[str] = None
    business_area: Optional[str] = None
    
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# ===== User with Subscription =====
class UserWithSubscription(UserResponse):
    """User response including subscription info"""
    plan_type: Optional[str] = "free"
    queries_used_today: int = 0
    queries_used_month: int = 0
    queries_limit_daily: int = 10
    queries_limit_monthly: int = 50


# ===== User in DB =====
class UserInDB(UserResponse):
    """Schema for user in database (with hashed password)"""
    hashed_password: str
