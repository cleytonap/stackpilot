"""Subscription Schemas for API requests/responses"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from app.models.subscription import PlanType, CompanySize, BusinessArea, PLAN_LIMITS


# ===== Plan Info =====
class PlanInfo(BaseModel):
    """Information about a subscription plan"""
    plan_type: str
    name: str
    price_brl: int
    queries_per_month: int
    queries_per_day: int
    integrations: int
    history_days: int
    dashboards: int
    support: str
    is_available: bool = True
    
    class Config:
        from_attributes = True


class PlansListResponse(BaseModel):
    """List of available plans"""
    plans: list[PlanInfo]


# ===== Subscription =====
class SubscriptionBase(BaseModel):
    """Base subscription schema"""
    plan_type: str = PlanType.FREE.value


class SubscriptionResponse(SubscriptionBase):
    """Subscription response with usage info"""
    id: int
    user_id: int
    is_active: bool
    current_period_start: datetime
    current_period_end: Optional[datetime]
    queries_used_this_month: int
    queries_used_today: int
    created_at: datetime
    
    # Computed fields
    limits: dict
    usage_percentage: dict
    
    class Config:
        from_attributes = True


class SubscriptionUsage(BaseModel):
    """Current subscription usage"""
    plan_type: str
    queries_today: int
    queries_month: int
    limit_daily: int
    limit_monthly: int
    daily_percentage: float
    monthly_percentage: float
    can_query: bool
    message: Optional[str] = None


# ===== Email Verification =====
class EmailVerificationRequest(BaseModel):
    """Request to verify email"""
    token: str


class EmailVerificationResponse(BaseModel):
    """Response after email verification"""
    success: bool
    message: str


class ResendVerificationRequest(BaseModel):
    """Request to resend verification email"""
    email: str


# ===== Company Info =====
class CompanyInfoUpdate(BaseModel):
    """Update company information"""
    company_name: Optional[str] = Field(None, max_length=200)
    company_cnpj: Optional[str] = Field(None, max_length=18)
    company_size: Optional[str] = None
    business_area: Optional[str] = None


# ===== Helper functions =====
def get_all_plans() -> list[PlanInfo]:
    """Get all available plans with their info"""
    plans = []
    
    plan_names = {
        PlanType.FREE: "Free",
        PlanType.PRO: "Pro",
        PlanType.BUSINESS: "Business",
        PlanType.ENTERPRISE: "Enterprise",
    }
    
    for plan_type, limits in PLAN_LIMITS.items():
        plans.append(PlanInfo(
            plan_type=plan_type.value,
            name=plan_names[plan_type],
            price_brl=limits["price_brl"],
            queries_per_month=limits["queries_per_month"],
            queries_per_day=limits["queries_per_day"],
            integrations=limits["integrations"],
            history_days=limits["history_days"],
            dashboards=limits["dashboards"],
            support=limits["support"],
            is_available=plan_type in [PlanType.FREE],  # Only FREE available now
        ))
    
    return plans
