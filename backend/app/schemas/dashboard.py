"""Dashboard Schemas"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# ==================== Widget Schemas ====================

class WidgetConfig(BaseModel):
    """Configuration for a widget"""
    providers: List[str] = Field(default_factory=list, description="Provider filter, empty = all")
    period: str = Field(default="week", description="Period: today, week, month")
    show_comparison: bool = Field(default=True, description="Show comparison with previous period")
    chart_type: Optional[str] = None  # For chart widgets
    limit: int = Field(default=10, description="Limit for list widgets")


class WidgetCreate(BaseModel):
    """Schema for creating a widget"""
    name: str
    widget_type: str  # kpi, line_chart, bar_chart, pie_chart, table, gauge
    metric_type: str  # MetricType enum value
    config: WidgetConfig = Field(default_factory=WidgetConfig)
    order: int = 0
    position_x: int = 0
    position_y: int = 0
    width: int = 1
    height: int = 1


class WidgetUpdate(BaseModel):
    """Schema for updating a widget"""
    name: Optional[str] = None
    widget_type: Optional[str] = None
    metric_type: Optional[str] = None
    config: Optional[WidgetConfig] = None
    order: Optional[int] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None


class WidgetResponse(BaseModel):
    """Widget response schema"""
    id: int
    dashboard_id: int
    name: str
    widget_type: str
    metric_type: str
    config: Dict[str, Any]
    order: int
    position_x: int
    position_y: int
    width: int
    height: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ==================== Dashboard Schemas ====================

class DashboardCreate(BaseModel):
    """Schema for creating a dashboard"""
    name: str = "Meu Dashboard"
    description: Optional[str] = None
    template_id: Optional[int] = None  # Create from template


class DashboardUpdate(BaseModel):
    """Schema for updating a dashboard"""
    name: Optional[str] = None
    description: Optional[str] = None
    layout: Optional[List[Dict]] = None
    settings: Optional[Dict[str, Any]] = None
    is_default: Optional[bool] = None


class DashboardResponse(BaseModel):
    """Dashboard response schema"""
    id: int
    user_id: int
    name: str
    description: Optional[str]
    is_default: bool
    layout: List[Dict]
    settings: Dict[str, Any]
    widgets: List[WidgetResponse]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DashboardListResponse(BaseModel):
    """List of dashboards"""
    dashboards: List[DashboardResponse]
    total: int


# ==================== Share Schemas ====================

class DashboardShareCreate(BaseModel):
    """Schema for creating a share link"""
    name: Optional[str] = None
    expires_in_days: Optional[int] = None  # Null = never expires
    password: Optional[str] = None  # Optional password protection


class DashboardShareResponse(BaseModel):
    """Share link response"""
    id: int
    dashboard_id: int
    token: str
    name: Optional[str]
    is_active: bool
    expires_at: Optional[datetime]
    has_password: bool
    view_count: int
    share_url: str
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== Metrics Schemas ====================

class MetricValue(BaseModel):
    """Single metric value with optional comparison"""
    value: Any
    comparison_value: Optional[Any] = None
    comparison_percentage: Optional[float] = None
    provider_breakdown: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None


class MetricsResponse(BaseModel):
    """Response with all metrics for a dashboard"""
    timestamp: datetime
    metrics: Dict[str, MetricValue]
    errors: List[str] = Field(default_factory=list)
    cache_ttl_seconds: int = 60  # Time until next refresh


class MetricRequest(BaseModel):
    """Request specific metrics"""
    metrics: Optional[List[str]] = None  # None = all metrics
    include_comparison: bool = True


# ==================== Template Schemas ====================

class TemplateWidgetConfig(BaseModel):
    """Widget config in a template"""
    name: str
    widget_type: str
    metric_type: str
    config: WidgetConfig = Field(default_factory=WidgetConfig)
    order: int = 0
    width: int = 1
    height: int = 1


class DashboardTemplateResponse(BaseModel):
    """Dashboard template response"""
    id: int
    name: str
    description: Optional[str]
    thumbnail_url: Optional[str]
    category: str
    widgets_config: List[TemplateWidgetConfig]

    class Config:
        from_attributes = True


class TemplateListResponse(BaseModel):
    """List of templates"""
    templates: List[DashboardTemplateResponse]
