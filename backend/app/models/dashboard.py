"""Dashboard and Widget Models"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text, JSON, Enum
from sqlalchemy.orm import relationship
from app.db.base import Base
import secrets
import enum


class WidgetType(str, enum.Enum):
    """Types of widgets available"""
    KPI = "kpi"                    # Single value with comparison
    LINE_CHART = "line_chart"      # Time series
    BAR_CHART = "bar_chart"        # Comparisons
    PIE_CHART = "pie_chart"        # Distribution
    TABLE = "table"                # Data list
    GAUGE = "gauge"                # Progress/goal


class MetricType(str, enum.Enum):
    """Types of metrics that can be displayed"""
    # Balance metrics
    TOTAL_BALANCE = "total_balance"
    AVAILABLE_BALANCE = "available_balance"
    
    # Sales/Revenue metrics
    SALES_TODAY = "sales_today"
    SALES_WEEK = "sales_week"
    SALES_MONTH = "sales_month"
    SALES_COMPARISON = "sales_comparison"
    
    # Charges metrics
    CHARGES_PENDING = "charges_pending"
    CHARGES_OVERDUE = "charges_overdue"
    CHARGES_RECEIVED = "charges_received"
    
    # Customer metrics
    TOTAL_CUSTOMERS = "total_customers"
    NEW_CUSTOMERS = "new_customers"
    TOP_CUSTOMERS = "top_customers"
    
    # Performance metrics
    AVERAGE_TICKET = "average_ticket"
    TRANSACTION_COUNT = "transaction_count"
    
    # Charts
    SALES_BY_DAY = "sales_by_day"
    SALES_BY_PROVIDER = "sales_by_provider"
    SALES_BY_METHOD = "sales_by_method"
    
    # Tables
    RECENT_TRANSACTIONS = "recent_transactions"
    PENDING_CHARGES_LIST = "pending_charges_list"


class Dashboard(Base):
    """Dashboard model - contains widgets"""
    
    __tablename__ = "dashboards"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False, default="Meu Dashboard")
    description = Column(String, nullable=True)
    is_default = Column(Boolean, default=False)
    layout = Column(JSON, default=list)  # Grid layout configuration
    settings = Column(JSON, default=dict)  # Dashboard-level settings
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", backref="dashboards")
    widgets = relationship("Widget", back_populates="dashboard", cascade="all, delete-orphan")
    shares = relationship("DashboardShare", back_populates="dashboard", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Dashboard {self.name}>"


class Widget(Base):
    """Widget model - individual component in a dashboard"""
    
    __tablename__ = "widgets"
    
    id = Column(Integer, primary_key=True, index=True)
    dashboard_id = Column(Integer, ForeignKey("dashboards.id"), nullable=False)
    
    # Widget configuration
    name = Column(String, nullable=False)
    widget_type = Column(String, nullable=False)  # WidgetType enum value
    metric_type = Column(String, nullable=False)  # MetricType enum value
    
    # Position in grid (for future drag-and-drop)
    position_x = Column(Integer, default=0)
    position_y = Column(Integer, default=0)
    width = Column(Integer, default=1)  # Grid units
    height = Column(Integer, default=1)  # Grid units
    
    # Widget-specific settings
    config = Column(JSON, default=dict)  # {providers: [], period: "7d", show_comparison: true, ...}
    
    # Display order (for simple layout)
    order = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    dashboard = relationship("Dashboard", back_populates="widgets")
    
    def __repr__(self):
        return f"<Widget {self.name} ({self.widget_type})>"


class DashboardShare(Base):
    """Dashboard sharing model - view-only access links"""
    
    __tablename__ = "dashboard_shares"
    
    id = Column(Integer, primary_key=True, index=True)
    dashboard_id = Column(Integer, ForeignKey("dashboards.id"), nullable=False)
    
    token = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=True)  # Optional name for the share
    
    # Access control
    is_active = Column(Boolean, default=True)
    expires_at = Column(DateTime, nullable=True)  # Null = never expires
    password_hash = Column(String, nullable=True)  # Optional password protection
    
    # Tracking
    view_count = Column(Integer, default=0)
    last_viewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    dashboard = relationship("Dashboard", back_populates="shares")
    
    @staticmethod
    def generate_token():
        """Generate a secure share token"""
        return secrets.token_urlsafe(16)
    
    def __repr__(self):
        return f"<DashboardShare {self.token[:8]}...>"


class DashboardTemplate(Base):
    """Pre-built dashboard templates"""
    
    __tablename__ = "dashboard_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    thumbnail_url = Column(String, nullable=True)
    
    # Template configuration
    widgets_config = Column(JSON, nullable=False)  # List of widget configs
    layout = Column(JSON, default=list)
    
    # Metadata
    category = Column(String, default="general")  # general, sales, billing, etc.
    is_active = Column(Boolean, default=True)
    order = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<DashboardTemplate {self.name}>"
