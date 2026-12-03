"""Pydantic schemas for API Credentials"""
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
from app.models.api_credential import APIProvider


# Request Schemas

class CredentialCreate(BaseModel):
    """Schema for creating a new API credential"""
    provider: APIProvider
    api_token: str = Field(..., min_length=10, description="Plain API token (will be encrypted)")
    nickname: Optional[str] = Field(None, max_length=100, description="Friendly name for this credential")
    
    @field_validator('api_token')
    @classmethod
    def validate_api_token(cls, v: str) -> str:
        """Validate API token format"""
        if not v or not v.strip():
            raise ValueError("API token cannot be empty")
        return v.strip()


class CredentialUpdate(BaseModel):
    """Schema for updating an existing API credential"""
    api_token: Optional[str] = Field(None, min_length=10, description="New API token (optional)")
    nickname: Optional[str] = Field(None, max_length=100, description="New nickname (optional)")
    is_active: Optional[bool] = None
    
    @field_validator('api_token')
    @classmethod
    def validate_api_token(cls, v: Optional[str]) -> Optional[str]:
        """Validate API token format if provided"""
        if v is not None:
            if not v.strip():
                raise ValueError("API token cannot be empty")
            return v.strip()
        return v


# Response Schemas

class CredentialBase(BaseModel):
    """Base credential schema (without sensitive data)"""
    id: int
    provider: str  # String to handle both uppercase and lowercase from DB
    nickname: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class CredentialResponse(CredentialBase):
    """Response schema for credential (shows masked token)"""
    token_preview: str = Field(..., description="Masked preview of token (e.g., 'abc...xyz')")
    
    @classmethod
    def from_credential(cls, credential, decrypted_token: Optional[str] = None):
        """Create response with masked token preview"""
        # Create preview (first 3 and last 3 chars)
        preview = ""
        if decrypted_token and len(decrypted_token) > 6:
            preview = f"{decrypted_token[:3]}...{decrypted_token[-3:]}"
        elif decrypted_token:
            preview = "***"
        
        # Normalize provider to lowercase
        provider_value = credential.provider
        if hasattr(provider_value, 'value'):
            provider_value = provider_value.value
        provider_value = provider_value.lower() if provider_value else provider_value
        
        return cls(
            id=credential.id,
            provider=provider_value,
            nickname=credential.nickname,
            is_active=credential.is_active,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
            token_preview=preview
        )


class CredentialWithToken(CredentialBase):
    """Response schema with full decrypted token (use sparingly!)"""
    decrypted_token: str = Field(..., description="Decrypted API token")
    
    @classmethod
    def from_credential(cls, credential, decrypted_token: str):
        """Create response with full token"""
        # Normalize provider to lowercase
        provider_value = credential.provider
        if hasattr(provider_value, 'value'):
            provider_value = provider_value.value
        provider_value = provider_value.lower() if provider_value else provider_value
        
        return cls(
            id=credential.id,
            provider=provider_value,
            nickname=credential.nickname,
            is_active=credential.is_active,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
            decrypted_token=decrypted_token
        )
