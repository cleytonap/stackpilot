"""Pydantic schemas for Chat"""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from app.models.chat_message import MessageRole


# Request Schemas

class ChatMessageCreate(BaseModel):
    """Schema for creating a new chat message"""
    content: str = Field(..., min_length=1, max_length=10000, description="Message content")


# Response Schemas

class ChatMessageResponse(BaseModel):
    """Response schema for a single chat message"""
    id: int
    role: MessageRole
    content: str
    created_at: datetime
    
    class Config:
        from_attributes = True


class ChatResponse(BaseModel):
    """Response schema for chat interaction"""
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse


class ChatHistoryResponse(BaseModel):
    """Response schema for chat history"""
    messages: List[ChatMessageResponse]
    total: int


# Verified Response Schemas

class VerificationBadge(BaseModel):
    """Badge indicating data source"""
    provider: str
    actions: List[str]
    icon: str
    label: str


class VerificationWarning(BaseModel):
    """Warning about unverified data"""
    type: str
    message: str
    icon: str


class ProvenanceSummary(BaseModel):
    """Summary of data provenance for UI"""
    badges: List[VerificationBadge] = []
    warnings: List[VerificationWarning] = []
    confidence: float
    verified: bool


class VerificationMetadata(BaseModel):
    """Verification metadata"""
    is_verified: bool
    confidence_score: float
    warnings: List[str] = []
    providers_used: List[str] = []


class ResponseMetadata(BaseModel):
    """Response execution metadata"""
    tool_calls: List[str] = []
    execution_time_ms: int


class VerifiedChatResponse(BaseModel):
    """
    Enhanced chat response with verification metadata.
    
    This response includes:
    - The assistant's response content
    - Verification status and confidence score
    - Data provenance (where each piece of data came from)
    - Warnings if any data is unverified
    """
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    verification: VerificationMetadata
    provenance: ProvenanceSummary
    metadata: ResponseMetadata
