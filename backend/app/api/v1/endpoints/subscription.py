"""Subscription and Plans Endpoints"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import get_current_active_user
from app.models.user import User
from app.models.subscription import PlanType, PLAN_LIMITS
from app.schemas.subscription import (
    PlanInfo, PlansListResponse, SubscriptionResponse, SubscriptionUsage,
    get_all_plans
)
from app.services.subscription_service import SubscriptionService

router = APIRouter()


@router.get("/plans", response_model=PlansListResponse)
def list_plans():
    """
    List all available subscription plans.
    
    Returns plan details including pricing, limits, and features.
    This endpoint is public (no auth required).
    """
    plans = get_all_plans()
    return PlansListResponse(plans=plans)


@router.get("/plans/{plan_type}", response_model=PlanInfo)
def get_plan_details(plan_type: str):
    """
    Get details for a specific plan.
    """
    try:
        plan = PlanType(plan_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Plan '{plan_type}' not found"
        )
    
    limits = PLAN_LIMITS[plan]
    plan_names = {
        PlanType.FREE: "Free",
        PlanType.PRO: "Pro",
        PlanType.BUSINESS: "Business",
        PlanType.ENTERPRISE: "Enterprise",
    }
    
    return PlanInfo(
        plan_type=plan.value,
        name=plan_names[plan],
        price_brl=limits["price_brl"],
        queries_per_month=limits["queries_per_month"],
        queries_per_day=limits["queries_per_day"],
        integrations=limits["integrations"],
        history_days=limits["history_days"],
        dashboards=limits["dashboards"],
        support=limits["support"],
        is_available=plan in [PlanType.FREE],
    )


@router.get("/my-subscription", response_model=SubscriptionUsage)
def get_my_subscription(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current user's subscription and usage info.
    """
    subscription_service = SubscriptionService(db)
    stats = subscription_service.get_usage_stats(current_user.id)
    
    can_query, message = subscription_service.check_query_limit(current_user.id)
    
    return SubscriptionUsage(
        plan_type=stats["plan_type"],
        queries_today=stats["queries_today"],
        queries_month=stats["queries_month"],
        limit_daily=stats["limit_daily"],
        limit_monthly=stats["limit_monthly"],
        daily_percentage=stats["daily_percentage"],
        monthly_percentage=stats["monthly_percentage"],
        can_query=can_query,
        message=message if not can_query else None,
    )


@router.get("/usage")
def get_usage_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get detailed usage statistics for current user.
    """
    subscription_service = SubscriptionService(db)
    return subscription_service.get_usage_stats(current_user.id)
