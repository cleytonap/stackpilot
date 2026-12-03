"""
Subscription Service

Handles subscription management, usage tracking, and limit enforcement.
Now supports workspace-based subscriptions for multi-user scenarios.
"""

import logging
from datetime import datetime, date
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.subscription import Subscription, PlanType, PLAN_LIMITS
from app.models.workspace import Workspace, WorkspaceMember

logger = logging.getLogger(__name__)


class SubscriptionService:
    """
    Service for managing subscriptions and enforcing limits.
    Supports both workspace-based (preferred) and legacy user-based subscriptions.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_user_subscription(self, user_id: int) -> Optional[Subscription]:
        """
        Get subscription for user, checking workspace first.
        
        Priority:
        1. User's current workspace subscription
        2. Any workspace subscription user belongs to
        3. Legacy user-based subscription
        4. Create new FREE subscription
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # Try current workspace subscription
        if user.current_workspace_id:
            subscription = self.db.query(Subscription).filter(
                Subscription.workspace_id == user.current_workspace_id
            ).first()
            if subscription:
                return subscription
        
        # Try any workspace subscription
        memberships = self.db.query(WorkspaceMember).filter(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.is_active == True
        ).all()
        
        for membership in memberships:
            subscription = self.db.query(Subscription).filter(
                Subscription.workspace_id == membership.workspace_id
            ).first()
            if subscription:
                return subscription
        
        # Try legacy user subscription
        subscription = self.db.query(Subscription).filter(
            Subscription.user_id == user_id,
            Subscription.workspace_id == None
        ).first()
        
        if subscription:
            return subscription
        
        # Create FREE subscription for user (legacy mode)
        subscription = Subscription(
            user_id=user_id,
            plan_type=PlanType.FREE.value,
            is_active=True,
            current_period_start=datetime.utcnow(),
        )
        self.db.add(subscription)
        self.db.commit()
        self.db.refresh(subscription)
        
        return subscription
    
    def get_workspace_subscription(self, workspace_id: int) -> Optional[Subscription]:
        """Get subscription for a specific workspace"""
        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()
        
        if not subscription:
            # Create FREE subscription for workspace
            subscription = Subscription(
                workspace_id=workspace_id,
                plan_type=PlanType.FREE.value,
                is_active=True,
                current_period_start=datetime.utcnow(),
            )
            self.db.add(subscription)
            self.db.commit()
            self.db.refresh(subscription)
        
        return subscription
    
    def check_query_limit(self, user_id: int) -> Tuple[bool, str]:
        """
        Check if user can make a query based on their plan limits.
        
        Args:
            user_id: User ID
            
        Returns:
            Tuple of (can_query, message)
        """
        subscription = self.get_user_subscription(user_id)
        
        if not subscription.is_active:
            return False, "Sua assinatura está inativa. Entre em contato com o suporte."
        
        # Reset counters if needed
        self._reset_counters_if_needed(subscription)
        
        return subscription.can_make_query()
    
    def increment_usage(self, user_id: int) -> None:
        """
        Increment query usage counters for user.
        
        Args:
            user_id: User ID
        """
        subscription = self.get_user_subscription(user_id)
        
        # Reset counters if needed
        self._reset_counters_if_needed(subscription)
        
        # Increment
        subscription.increment_query_count()
        self.db.commit()
    
    def _reset_counters_if_needed(self, subscription: Subscription) -> None:
        """Reset daily/monthly counters if period changed"""
        today = date.today()
        last_query = subscription.last_query_date
        
        if last_query:
            last_date = last_query.date()
            
            # Reset daily counter if new day
            if last_date != today:
                subscription.queries_used_today = 0
            
            # Reset monthly counter if new month
            if last_date.month != today.month or last_date.year != today.year:
                subscription.queries_used_this_month = 0
                subscription.current_period_start = datetime.utcnow()
    
    def get_usage_stats(self, user_id: int) -> dict:
        """
        Get usage statistics for user.
        
        Args:
            user_id: User ID
            
        Returns:
            Usage stats dictionary
        """
        subscription = self.get_user_subscription(user_id)
        self._reset_counters_if_needed(subscription)
        
        limits = subscription.limits
        
        return {
            "plan_type": subscription.plan_type,
            "plan_name": subscription.plan_type.upper(),
            "queries_today": subscription.queries_used_today,
            "queries_month": subscription.queries_used_this_month,
            "limit_daily": limits["queries_per_day"],
            "limit_monthly": limits["queries_per_month"],
            "daily_percentage": self._calculate_percentage(
                subscription.queries_used_today, 
                limits["queries_per_day"]
            ),
            "monthly_percentage": self._calculate_percentage(
                subscription.queries_used_this_month,
                limits["queries_per_month"]
            ),
            "integrations_limit": limits["integrations"],
            "history_days": limits["history_days"],
            "dashboards_limit": limits["dashboards"],
        }
    
    def _calculate_percentage(self, used: int, limit: int) -> float:
        """Calculate usage percentage"""
        if limit == -1:  # Unlimited
            return 0.0
        if limit == 0:
            return 100.0
        return min(100.0, round((used / limit) * 100, 1))
    
    def check_integration_limit(self, user_id: int, current_count: int) -> Tuple[bool, str]:
        """
        Check if user can add more integrations.
        
        Args:
            user_id: User ID
            current_count: Current number of integrations
            
        Returns:
            Tuple of (can_add, message)
        """
        subscription = self.get_user_subscription(user_id)
        limits = subscription.limits
        
        if limits["integrations"] == -1:
            return True, ""
        
        if current_count >= limits["integrations"]:
            return False, f"Você atingiu o limite de {limits['integrations']} integrações do plano {subscription.plan_type.upper()}. Faça upgrade para adicionar mais."
        
        return True, ""
    
    def get_warning_message(self, user_id: int) -> Optional[str]:
        """
        Get warning message if user is approaching limits.
        
        Args:
            user_id: User ID
            
        Returns:
            Warning message or None
        """
        subscription = self.get_user_subscription(user_id)
        self._reset_counters_if_needed(subscription)
        
        limits = subscription.limits
        
        # Check daily limit (80% warning)
        if limits["queries_per_day"] > 0:
            daily_pct = (subscription.queries_used_today / limits["queries_per_day"]) * 100
            if daily_pct >= 80 and daily_pct < 100:
                remaining = limits["queries_per_day"] - subscription.queries_used_today
                return f"⚠️ Você usou {int(daily_pct)}% do limite diário. Restam {remaining} consultas hoje."
        
        # Check monthly limit (80% warning)
        if limits["queries_per_month"] > 0:
            monthly_pct = (subscription.queries_used_this_month / limits["queries_per_month"]) * 100
            if monthly_pct >= 80 and monthly_pct < 100:
                remaining = limits["queries_per_month"] - subscription.queries_used_this_month
                return f"⚠️ Você usou {int(monthly_pct)}% do limite mensal. Restam {remaining} consultas este mês."
        
        return None


def get_plan_stats_by_type(db: Session) -> dict:
    """
    Get count of users by plan type for admin dashboard.
    
    Args:
        db: Database session
        
    Returns:
        Dictionary with plan counts
    """
    from sqlalchemy import func
    
    results = db.query(
        Subscription.plan_type,
        func.count(Subscription.id).label("count")
    ).group_by(Subscription.plan_type).all()
    
    stats = {plan.value: 0 for plan in PlanType}
    for plan_type, count in results:
        stats[plan_type] = count
    
    # Count users without subscription (assume FREE)
    total_subscriptions = sum(stats.values())
    total_users = db.query(User).count()
    stats["free"] += (total_users - total_subscriptions)
    
    return stats
