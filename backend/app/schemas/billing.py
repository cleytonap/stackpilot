"""Billing API Schemas"""
from typing import Optional, List
from pydantic import BaseModel


class CheckoutRequest(BaseModel):
    """Request to create a checkout for upgrading."""
    plan: str  # "pro", "business", "enterprise"


class CheckoutResponse(BaseModel):
    """Checkout URL response."""
    checkout_url: str
    plan: str
    price_brl: float
    provider: str


class CancelRequest(BaseModel):
    """Request to cancel subscription."""
    confirm: bool = False


class DowngradeRequest(BaseModel):
    """Request to downgrade."""
    plan: str


class BillingPlan(BaseModel):
    """A plan in the billing context."""
    plan_type: str
    name: str
    price_brl: float
    queries_per_month: int
    queries_per_day: int
    integrations: int
    is_current: bool
    action: str  # "current", "upgrade", "downgrade"


class BillingUsage(BaseModel):
    """Current usage stats."""
    queries_today: int = 0
    queries_month: int = 0
    limit_daily: int = 0
    limit_monthly: int = 0


class BillingInfoResponse(BaseModel):
    """Full billing info for the workspace."""
    current_plan: str
    current_plan_name: str
    price_brl: float
    is_active: bool
    billing_provider: Optional[str] = None
    period_start: Optional[str] = None
    usage: BillingUsage
    available_plans: List[BillingPlan]
    history: List[dict] = []


class BillingEventResponse(BaseModel):
    """A billing event."""
    id: int
    event_type: str
    plan_from: Optional[str] = None
    plan_to: Optional[str] = None
    amount_brl: Optional[float] = None
    billing_provider: Optional[str] = None
    status: str
    created_at: Optional[str] = None
