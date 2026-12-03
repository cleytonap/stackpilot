"""Admin Schemas"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, EmailStr


# ==================== User Management ====================

class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    is_active: bool = True
    role: str = "user"


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    is_active: Optional[bool] = None
    role: Optional[str] = None
    password: Optional[str] = None


class UserResponse(UserBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    # Usage stats
    total_prompts: Optional[int] = 0
    total_integrations: Optional[int] = 0
    last_activity: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    users: List[UserResponse]
    total: int
    page: int
    page_size: int


# ==================== Usage Stats ====================

class UsageLogResponse(BaseModel):
    id: int
    user_id: int
    usage_type: str
    provider: Optional[str] = None
    action: Optional[str] = None
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: float
    model: Optional[str] = None
    request_duration_ms: int
    status: str
    created_at: datetime
    
    class Config:
        from_attributes = True


class DailyUsageStats(BaseModel):
    date: str
    total_prompts: int
    total_tokens: int
    total_cost_usd: float
    unique_users: int


class ProviderUsageStats(BaseModel):
    provider: str
    total_calls: int
    total_tokens: int
    total_cost_usd: float


class SystemStatsResponse(BaseModel):
    # Overview
    total_users: int
    active_users: int  # Last 24h
    new_users_today: int
    new_users_week: int
    
    # Usage
    total_prompts_today: int
    total_prompts_week: int
    total_prompts_month: int
    total_tokens_today: int
    total_tokens_month: int
    
    # Costs
    estimated_cost_today: float
    estimated_cost_month: float
    
    # Provider breakdown
    provider_usage: List[ProviderUsageStats]
    
    # Daily trends (last 30 days)
    daily_usage: List[DailyUsageStats]
    
    # Top users
    top_users: List[Dict[str, Any]]


class UsageFilterParams(BaseModel):
    user_id: Optional[int] = None
    usage_type: Optional[str] = None
    provider: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    page: int = 1
    page_size: int = 50


class UsageListResponse(BaseModel):
    logs: List[UsageLogResponse]
    total: int
    page: int
    page_size: int
    total_tokens: int
    total_cost: float


# ==================== Admin Dashboard ====================

class AdminDashboardResponse(BaseModel):
    stats: SystemStatsResponse
    recent_users: List[UserResponse]
    recent_usage: List[UsageLogResponse]


# ==================== Integration Stats ====================

class IntegrationStats(BaseModel):
    provider: str
    total_users: int
    total_credentials: int


class IntegrationStatsResponse(BaseModel):
    integrations: List[IntegrationStats]
    total_integrations: int


# ==================== Query Trace Audit ====================

class QueryTraceResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    contact_id: Optional[int] = None
    channel_id: Optional[int] = None
    conversation_id: Optional[int] = None
    user_query: str
    response_content: str
    trace: List[Dict[str, Any]]
    model: Optional[str] = None
    llm_provider: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_cost_usd: float = 0.0
    execution_time_ms: int = 0
    rounds_executed: int = 0
    llm_calls_count: int = 0
    terminated_reason: Optional[str] = None
    tool_calls_made: List[str] = []
    providers_used: List[str] = []
    confidence_score: float = 1.0
    has_unverified_data: bool = False
    provenance_summary: Optional[Dict[str, Any]] = None
    is_failed: bool = False
    is_owner_channel: bool = False
    inbound_message_id: Optional[int] = None
    outbound_message_id: Optional[int] = None
    provider_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class QueryTraceListResponse(BaseModel):
    items: List[QueryTraceResponse]
    total: int
    page: int
    page_size: int
