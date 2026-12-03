"""Dashboard Endpoints"""
import logging
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.db.session import get_db
from app.core.deps import get_current_active_user
from app.core.security import get_password_hash, verify_password
from app.core.config import settings
from app.models.user import User
from app.models.dashboard import Dashboard, Widget, DashboardShare, DashboardTemplate, WidgetType, MetricType
from app.schemas.dashboard import (
    DashboardCreate, DashboardUpdate, DashboardResponse, DashboardListResponse,
    WidgetCreate, WidgetUpdate, WidgetResponse,
    DashboardShareCreate, DashboardShareResponse,
    MetricsResponse, MetricRequest, MetricValue,
    DashboardTemplateResponse, TemplateListResponse
)
from app.services.metrics_aggregator import MetricsAggregator

logger = logging.getLogger(__name__)
router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


# ==================== Dashboard CRUD ====================

@router.get("", response_model=DashboardListResponse)
async def list_dashboards(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List all dashboards for current user"""
    dashboards = db.query(Dashboard).filter(
        Dashboard.user_id == current_user.id
    ).order_by(Dashboard.is_default.desc(), Dashboard.created_at.desc()).all()
    
    return {"dashboards": dashboards, "total": len(dashboards)}


@router.post("", response_model=DashboardResponse, status_code=status.HTTP_201_CREATED)
async def create_dashboard(
    dashboard_in: DashboardCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new dashboard"""
    # Check if user has no dashboards (make first one default)
    existing_count = db.query(Dashboard).filter(
        Dashboard.user_id == current_user.id
    ).count()
    
    dashboard = Dashboard(
        user_id=current_user.id,
        name=dashboard_in.name,
        description=dashboard_in.description,
        is_default=(existing_count == 0)
    )
    
    db.add(dashboard)
    db.commit()
    db.refresh(dashboard)
    
    # If created from template, add widgets
    if dashboard_in.template_id:
        template = db.query(DashboardTemplate).filter(
            DashboardTemplate.id == dashboard_in.template_id
        ).first()
        
        if template:
            for widget_config in template.widgets_config:
                widget = Widget(
                    dashboard_id=dashboard.id,
                    name=widget_config.get("name", "Widget"),
                    widget_type=widget_config.get("widget_type", "kpi"),
                    metric_type=widget_config.get("metric_type", "total_balance"),
                    config=widget_config.get("config", {}),
                    order=widget_config.get("order", 0),
                    width=widget_config.get("width", 1),
                    height=widget_config.get("height", 1)
                )
                db.add(widget)
            db.commit()
            db.refresh(dashboard)
    
    return dashboard


@router.get("/{dashboard_id}", response_model=DashboardResponse)
async def get_dashboard(
    dashboard_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get a specific dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    return dashboard


@router.put("/{dashboard_id}", response_model=DashboardResponse)
async def update_dashboard(
    dashboard_id: int,
    dashboard_in: DashboardUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update a dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    # Update fields
    update_data = dashboard_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(dashboard, field, value)
    
    # If setting as default, unset others
    if dashboard_in.is_default:
        db.query(Dashboard).filter(
            Dashboard.user_id == current_user.id,
            Dashboard.id != dashboard_id
        ).update({"is_default": False})
    
    db.commit()
    db.refresh(dashboard)
    
    return dashboard


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dashboard(
    dashboard_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    db.delete(dashboard)
    db.commit()


# ==================== Widget CRUD ====================

@router.post("/{dashboard_id}/widgets", response_model=WidgetResponse, status_code=status.HTTP_201_CREATED)
async def create_widget(
    dashboard_id: int,
    widget_in: WidgetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Add a widget to a dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    widget = Widget(
        dashboard_id=dashboard_id,
        name=widget_in.name,
        widget_type=widget_in.widget_type,
        metric_type=widget_in.metric_type,
        config=widget_in.config.model_dump(),
        order=widget_in.order,
        position_x=widget_in.position_x,
        position_y=widget_in.position_y,
        width=widget_in.width,
        height=widget_in.height
    )
    
    db.add(widget)
    db.commit()
    db.refresh(widget)
    
    return widget


@router.put("/{dashboard_id}/widgets/{widget_id}", response_model=WidgetResponse)
async def update_widget(
    dashboard_id: int,
    widget_id: int,
    widget_in: WidgetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update a widget"""
    widget = db.query(Widget).join(Dashboard).filter(
        Widget.id == widget_id,
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not widget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Widget não encontrado"
        )
    
    update_data = widget_in.model_dump(exclude_unset=True)
    if "config" in update_data and update_data["config"]:
        update_data["config"] = update_data["config"].model_dump() if hasattr(update_data["config"], 'model_dump') else update_data["config"]
    
    for field, value in update_data.items():
        setattr(widget, field, value)
    
    db.commit()
    db.refresh(widget)
    
    return widget


@router.delete("/{dashboard_id}/widgets/{widget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_widget(
    dashboard_id: int,
    widget_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a widget"""
    widget = db.query(Widget).join(Dashboard).filter(
        Widget.id == widget_id,
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not widget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Widget não encontrado"
        )
    
    db.delete(widget)
    db.commit()


# ==================== Metrics ====================

@router.get("/{dashboard_id}/metrics", response_model=MetricsResponse)
@limiter.limit("30/minute")  # Rate limit to prevent abuse
async def get_dashboard_metrics(
    request: Request,
    dashboard_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get all metrics for a dashboard.
    This is the main endpoint called by the frontend to populate widgets.
    """
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    # Get metrics needed by widgets
    metrics_needed = list(set(w.metric_type for w in dashboard.widgets))
    
    if not metrics_needed:
        return MetricsResponse(
            timestamp=datetime.utcnow(),
            metrics={},
            errors=["Nenhum widget configurado"]
        )
    
    # Aggregate metrics
    aggregator = MetricsAggregator(db, current_user.id)
    result = await aggregator.get_all_metrics(metrics=metrics_needed)
    
    # Convert to response format
    metrics_dict = {}
    for metric_type, metric_result in result.metrics.items():
        metrics_dict[metric_type] = MetricValue(
            value=metric_result.value,
            comparison_value=metric_result.comparison_value,
            comparison_percentage=metric_result.comparison_percentage,
            provider_breakdown=metric_result.provider_breakdown,
            metadata=metric_result.metadata,
            error=metric_result.error
        )
    
    return MetricsResponse(
        timestamp=result.timestamp,
        metrics=metrics_dict,
        errors=result.errors,
        cache_ttl_seconds=60  # 1 minute cache
    )


@router.post("/metrics", response_model=MetricsResponse)
@limiter.limit("30/minute")
async def get_specific_metrics(
    request: Request,
    metric_request: MetricRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get specific metrics (not tied to a dashboard).
    Useful for custom queries or preview.
    """
    aggregator = MetricsAggregator(db, current_user.id)
    result = await aggregator.get_all_metrics(
        metrics=metric_request.metrics,
        include_comparison=metric_request.include_comparison
    )
    
    metrics_dict = {}
    for metric_type, metric_result in result.metrics.items():
        metrics_dict[metric_type] = MetricValue(
            value=metric_result.value,
            comparison_value=metric_result.comparison_value,
            comparison_percentage=metric_result.comparison_percentage,
            provider_breakdown=metric_result.provider_breakdown,
            metadata=metric_result.metadata,
            error=metric_result.error
        )
    
    return MetricsResponse(
        timestamp=result.timestamp,
        metrics=metrics_dict,
        errors=result.errors,
        cache_ttl_seconds=60
    )


# ==================== Sharing ====================

@router.post("/{dashboard_id}/share", response_model=DashboardShareResponse, status_code=status.HTTP_201_CREATED)
async def create_share_link(
    dashboard_id: int,
    share_in: DashboardShareCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Create a share link for a dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    # Calculate expiration
    expires_at = None
    if share_in.expires_in_days:
        expires_at = datetime.utcnow() + timedelta(days=share_in.expires_in_days)
    
    # Hash password if provided
    password_hash = None
    if share_in.password:
        password_hash = get_password_hash(share_in.password)
    
    share = DashboardShare(
        dashboard_id=dashboard_id,
        token=DashboardShare.generate_token(),
        name=share_in.name,
        expires_at=expires_at,
        password_hash=password_hash,
        created_by_user_id=current_user.id
    )
    
    db.add(share)
    db.commit()
    db.refresh(share)
    
    # Add share_url to response
    base_url = settings.FRONTEND_URL or "http://localhost:3000"
    share.share_url = f"{base_url}/shared/{share.token}"
    share.has_password = password_hash is not None
    
    return share


@router.get("/{dashboard_id}/shares", response_model=List[DashboardShareResponse])
async def list_share_links(
    dashboard_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List all share links for a dashboard"""
    dashboard = db.query(Dashboard).filter(
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard não encontrado"
        )
    
    shares = db.query(DashboardShare).filter(
        DashboardShare.dashboard_id == dashboard_id
    ).all()
    
    base_url = settings.FRONTEND_URL or "http://localhost:3000"
    for share in shares:
        share.share_url = f"{base_url}/shared/{share.token}"
        share.has_password = share.password_hash is not None
    
    return shares


@router.delete("/{dashboard_id}/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_share_link(
    dashboard_id: int,
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a share link"""
    share = db.query(DashboardShare).join(Dashboard).filter(
        DashboardShare.id == share_id,
        Dashboard.id == dashboard_id,
        Dashboard.user_id == current_user.id
    ).first()
    
    if not share:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link não encontrado"
        )
    
    db.delete(share)
    db.commit()


# ==================== Public Shared Dashboard ====================

@router.get("/shared/{token}")
async def get_shared_dashboard(
    token: str,
    password: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Access a shared dashboard (public endpoint).
    Returns dashboard structure and metrics.
    """
    share = db.query(DashboardShare).filter(
        DashboardShare.token == token,
        DashboardShare.is_active == True
    ).first()
    
    if not share:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link inválido ou expirado"
        )
    
    # Check expiration
    if share.expires_at and share.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Este link expirou"
        )
    
    # Check password
    if share.password_hash:
        if not password or not verify_password(password, share.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Senha incorreta"
            )
    
    # Update view count
    share.view_count += 1
    share.last_viewed_at = datetime.utcnow()
    db.commit()
    
    # Get dashboard and metrics
    dashboard = share.dashboard
    
    # Get metrics
    aggregator = MetricsAggregator(db, dashboard.user_id)
    metrics_needed = list(set(w.metric_type for w in dashboard.widgets))
    result = await aggregator.get_all_metrics(metrics=metrics_needed)
    
    # Build response
    metrics_dict = {}
    for metric_type, metric_result in result.metrics.items():
        metrics_dict[metric_type] = {
            "value": metric_result.value,
            "comparison_value": metric_result.comparison_value,
            "comparison_percentage": metric_result.comparison_percentage,
            "metadata": metric_result.metadata,
            "error": metric_result.error
        }
    
    return {
        "dashboard": {
            "name": dashboard.name,
            "description": dashboard.description,
            "widgets": [
                {
                    "id": w.id,
                    "name": w.name,
                    "widget_type": w.widget_type,
                    "metric_type": w.metric_type,
                    "config": w.config,
                    "order": w.order,
                    "width": w.width,
                    "height": w.height
                }
                for w in dashboard.widgets
            ]
        },
        "metrics": metrics_dict,
        "timestamp": result.timestamp.isoformat(),
        "is_shared": True
    }


# ==================== Templates ====================

@router.get("/templates", response_model=TemplateListResponse)
async def list_templates(
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List available dashboard templates"""
    query = db.query(DashboardTemplate).filter(DashboardTemplate.is_active == True)
    
    if category:
        query = query.filter(DashboardTemplate.category == category)
    
    templates = query.order_by(DashboardTemplate.order).all()
    
    return {"templates": templates}


# ==================== Quick Setup ====================

@router.post("/quick-setup", response_model=DashboardResponse)
async def quick_setup_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Create a default dashboard with standard widgets.
    Called when user has no dashboards.
    """
    # Check if user already has a dashboard
    existing = db.query(Dashboard).filter(
        Dashboard.user_id == current_user.id
    ).first()
    
    if existing:
        return existing
    
    # Create dashboard with default widgets
    dashboard = Dashboard(
        user_id=current_user.id,
        name="Dashboard Principal",
        description="Visão geral dos seus pagamentos",
        is_default=True
    )
    db.add(dashboard)
    db.commit()
    db.refresh(dashboard)
    
    # Add default widgets
    default_widgets = [
        # Row 1 - KPIs
        {"name": "Saldo Total", "widget_type": "kpi", "metric_type": "total_balance", "order": 0, "width": 1, "height": 1},
        {"name": "Vendas Hoje", "widget_type": "kpi", "metric_type": "sales_today", "order": 1, "width": 1, "height": 1},
        {"name": "Vendas na Semana", "widget_type": "kpi", "metric_type": "sales_week", "order": 2, "width": 1, "height": 1},
        {"name": "Ticket Médio", "widget_type": "kpi", "metric_type": "average_ticket", "order": 3, "width": 1, "height": 1},
        
        # Row 2 - Charts
        {"name": "Vendas por Dia", "widget_type": "line_chart", "metric_type": "sales_by_day", "order": 4, "width": 2, "height": 1},
        {"name": "Vendas por Provedor", "widget_type": "pie_chart", "metric_type": "sales_by_provider", "order": 5, "width": 1, "height": 1},
        
        # Row 3 - Status
        {"name": "Cobranças Pendentes", "widget_type": "kpi", "metric_type": "charges_pending", "order": 6, "width": 1, "height": 1},
        {"name": "Cobranças Vencidas", "widget_type": "kpi", "metric_type": "charges_overdue", "order": 7, "width": 1, "height": 1},
        
        # Row 4 - Table
        {"name": "Últimas Transações", "widget_type": "table", "metric_type": "recent_transactions", "order": 8, "width": 3, "height": 1},
    ]
    
    for widget_config in default_widgets:
        widget = Widget(
            dashboard_id=dashboard.id,
            name=widget_config["name"],
            widget_type=widget_config["widget_type"],
            metric_type=widget_config["metric_type"],
            config={"show_comparison": True, "period": "week"},
            order=widget_config["order"],
            width=widget_config["width"],
            height=widget_config["height"]
        )
        db.add(widget)
    
    db.commit()
    db.refresh(dashboard)
    
    return dashboard
