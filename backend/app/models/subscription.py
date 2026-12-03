"""Subscription and Plan Models"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Float, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.db.base import Base
import enum


class PlanType(str, enum.Enum):
    """Available subscription plans"""
    FREE = "free"
    PRO = "pro"
    BUSINESS = "business"
    ENTERPRISE = "enterprise"


class CompanySize(str, enum.Enum):
    """Company size options"""
    SOLO = "solo"           # 1 pessoa (MEI/autônomo)
    MICRO = "micro"         # 2-9 funcionários
    SMALL = "small"         # 10-49 funcionários
    MEDIUM = "medium"       # 50-199 funcionários
    LARGE = "large"         # 200+ funcionários


class BusinessArea(str, enum.Enum):
    """Business area options"""
    ECOMMERCE = "ecommerce"
    SERVICES = "services"
    SAAS = "saas"
    RETAIL = "retail"
    FOOD = "food"
    HEALTH = "health"
    EDUCATION = "education"
    FINANCE = "finance"
    MARKETING = "marketing"
    CONSULTING = "consulting"
    OTHER = "other"


# Plan limits configuration
PLAN_LIMITS = {
    PlanType.FREE: {
        "queries_per_month": 50,
        "queries_per_day": 20,
        "integrations": 2,
        "history_days": 7,
        "dashboards": 1,
        "support": "community",
        "price_brl": 0,
    },
    PlanType.PRO: {
        "queries_per_month": 500,
        "queries_per_day": 50,
        "integrations": 5,
        "history_days": 30,
        "dashboards": 5,
        "support": "email_48h",
        "price_brl": 49,
    },
    PlanType.BUSINESS: {
        "queries_per_month": 2000,
        "queries_per_day": 200,
        "integrations": -1,  # Unlimited
        "history_days": 90,
        "dashboards": -1,  # Unlimited
        "support": "email_24h",
        "price_brl": 149,
    },
    PlanType.ENTERPRISE: {
        "queries_per_month": -1,  # Unlimited
        "queries_per_day": -1,
        "integrations": -1,
        "history_days": 365,
        "dashboards": -1,
        "support": "dedicated",
        "price_brl": 499,
    },
}


class Subscription(Base):
    """
    Workspace subscription model.
    
    Tracks the workspace's current plan and subscription status.
    Subscription is per workspace, allowing all members to share the plan limits.
    """
    
    __tablename__ = "subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Can be linked to workspace (preferred) or user (legacy/solo)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)  # Legacy, kept for migration
    
    # Plan info
    plan_type = Column(String(20), default=PlanType.FREE.value, nullable=False, index=True)
    
    # Subscription status
    is_active = Column(Boolean, default=True)
    
    # Billing — provider-agnostic fields
    billing_provider = Column(String(30), nullable=True)  # "mercadopago", "stripe", etc
    billing_customer_id = Column(String(100), nullable=True)
    billing_subscription_id = Column(String(100), nullable=True)
    
    # Period
    current_period_start = Column(DateTime, default=datetime.utcnow)
    current_period_end = Column(DateTime, nullable=True)
    
    # Scheduled plan change (downgrade/cancel happens at end of period)
    scheduled_plan_change = Column(String(20), nullable=True)  # Plan to switch to
    scheduled_change_date = Column(DateTime, nullable=True)     # When to apply
    
    # Usage tracking (reset monthly) - shared across workspace members
    queries_used_this_month = Column(Integer, default=0)
    queries_used_today = Column(Integer, default=0)
    last_query_date = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="subscription")
    
    def __repr__(self):
        return f"<Subscription(user_id={self.user_id}, plan={self.plan_type})>"
    
    @property
    def limits(self) -> dict:
        """Get limits for current plan"""
        plan = PlanType(self.plan_type)
        return PLAN_LIMITS.get(plan, PLAN_LIMITS[PlanType.FREE])
    
    def can_make_query(self) -> tuple[bool, str]:
        """
        Check if user can make a query based on their plan limits.
        
        Returns:
            Tuple of (can_query, reason_if_not)
        """
        limits = self.limits
        
        # Check daily limit
        if limits["queries_per_day"] != -1:
            if self.queries_used_today >= limits["queries_per_day"]:
                return False, f"Você atingiu o limite diário de {limits['queries_per_day']} consultas do plano {self.plan_type.upper()}. Seu limite será renovado amanhã às 00:00."
        
        # Check monthly limit
        if limits["queries_per_month"] != -1:
            if self.queries_used_this_month >= limits["queries_per_month"]:
                return False, f"Você atingiu o limite mensal de {limits['queries_per_month']} consultas do plano {self.plan_type.upper()}. Faça upgrade para continuar usando."
        
        return True, ""
    
    def increment_query_count(self):
        """Increment query counters"""
        from datetime import date
        
        today = date.today()
        last_query = self.last_query_date.date() if self.last_query_date else None
        
        # Reset daily counter if new day
        if last_query != today:
            self.queries_used_today = 0
        
        # Reset monthly counter if new month
        if last_query and last_query.month != today.month:
            self.queries_used_this_month = 0
        
        self.queries_used_today += 1
        self.queries_used_this_month += 1
        self.last_query_date = datetime.utcnow()
    
    def get_usage_percentage(self) -> dict:
        """Get usage percentage for display"""
        limits = self.limits
        
        daily_pct = 0
        monthly_pct = 0
        
        if limits["queries_per_day"] > 0:
            daily_pct = min(100, (self.queries_used_today / limits["queries_per_day"]) * 100)
        
        if limits["queries_per_month"] > 0:
            monthly_pct = min(100, (self.queries_used_this_month / limits["queries_per_month"]) * 100)
        
        return {
            "daily": round(daily_pct, 1),
            "monthly": round(monthly_pct, 1),
            "queries_today": self.queries_used_today,
            "queries_month": self.queries_used_this_month,
            "limit_daily": limits["queries_per_day"],
            "limit_monthly": limits["queries_per_month"],
        }


class EmailVerification(Base):
    """
    Email verification tokens.
    
    Used to verify user email addresses during registration.
    """
    
    __tablename__ = "email_verifications"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token = Column(String(100), unique=True, nullable=False, index=True)
    
    # Status
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", backref="email_verifications")
    
    def __repr__(self):
        return f"<EmailVerification(user_id={self.user_id}, used={self.is_used})>"
    
    def is_valid(self) -> bool:
        """Check if token is still valid"""
        if self.is_used:
            return False
        if datetime.utcnow() > self.expires_at:
            return False
        return True
