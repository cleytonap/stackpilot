"""
Admin API Endpoints

Provides administrative functions for:
- User management (CRUD)
- System statistics
- Usage monitoring
- Integration stats
"""

from datetime import datetime, timedelta
from typing import Dict, Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
import json

from app.db.session import get_db
from app.core.deps import get_current_admin_user
from app.core.security import get_password_hash
from app.core.config import settings
from app.models.user import User, UserRole
from app.models.api_credential import APICredential
from app.models.chat_message import ChatMessage
from app.models.usage_log import UsageLog, UsageType
from app.models.subscription import Subscription, PlanType
from app.schemas.admin import (
    UserCreate, UserUpdate, UserResponse, UserListResponse,
    SystemStatsResponse, UsageLogResponse, UsageListResponse,
    UsageFilterParams, DailyUsageStats, ProviderUsageStats,
    IntegrationStats, IntegrationStatsResponse, AdminDashboardResponse
)
from app.services.subscription_service import get_plan_stats_by_type

router = APIRouter()


# ==================== User Management ====================

@router.get("/users", response_model=UserListResponse)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    role: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """List all users with pagination and filters"""
    query = db.query(User)
    
    # Apply filters
    if search:
        query = query.filter(
            (User.email.ilike(f"%{search}%")) |
            (User.full_name.ilike(f"%{search}%"))
        )
    if role:
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)
    
    # Count total
    total = query.count()
    
    # Paginate
    users = query.order_by(desc(User.created_at)).offset((page - 1) * page_size).limit(page_size).all()
    
    # Enrich with stats
    user_responses = []
    for user in users:
        # Get usage stats
        prompt_count = db.query(func.count(UsageLog.id)).filter(
            UsageLog.user_id == user.id,
            UsageLog.usage_type == UsageType.LLM_PROMPT.value
        ).scalar() or 0
        
        integration_count = db.query(func.count(APICredential.id)).filter(
            APICredential.user_id == user.id
        ).scalar() or 0
        
        # Get last activity
        last_log = db.query(UsageLog.created_at).filter(
            UsageLog.user_id == user.id
        ).order_by(desc(UsageLog.created_at)).first()
        
        user_responses.append(UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role=user.role or UserRole.USER.value,
            created_at=user.created_at,
            updated_at=user.updated_at,
            total_prompts=prompt_count,
            total_integrations=integration_count,
            last_activity=last_log[0] if last_log else None
        ))
    
    return UserListResponse(
        users=user_responses,
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Get a specific user by ID"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Get usage stats
    prompt_count = db.query(func.count(UsageLog.id)).filter(
        UsageLog.user_id == user.id,
        UsageLog.usage_type == UsageType.LLM_PROMPT.value
    ).scalar() or 0
    
    integration_count = db.query(func.count(APICredential.id)).filter(
        APICredential.user_id == user.id
    ).scalar() or 0
    
    last_log = db.query(UsageLog.created_at).filter(
        UsageLog.user_id == user.id
    ).order_by(desc(UsageLog.created_at)).first()
    
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role=user.role or UserRole.USER.value,
        created_at=user.created_at,
        updated_at=user.updated_at,
        total_prompts=prompt_count,
        total_integrations=integration_count,
        last_activity=last_log[0] if last_log else None
    )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Create a new user"""
    # Check if email exists
    existing = db.query(User).filter(User.email == user_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    user = User(
        email=user_data.email,
        full_name=user_data.full_name,
        hashed_password=get_password_hash(user_data.password),
        is_active=user_data.is_active,
        role=user_data.role
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role=user.role,
        created_at=user.created_at,
        updated_at=user.updated_at,
        total_prompts=0,
        total_integrations=0,
        last_activity=None
    )


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Update a user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Prevent self-demotion from admin
    if user.id == admin.id and user_data.role and user_data.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=400, detail="Cannot remove your own admin role")
    
    # Update fields
    if user_data.email is not None:
        # Check email uniqueness
        existing = db.query(User).filter(User.email == user_data.email, User.id != user_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")
        user.email = user_data.email
    
    if user_data.full_name is not None:
        user.full_name = user_data.full_name
    if user_data.is_active is not None:
        user.is_active = user_data.is_active
    if user_data.role is not None:
        user.role = user_data.role
    if user_data.password is not None:
        user.hashed_password = get_password_hash(user_data.password)
    
    db.commit()
    db.refresh(user)
    
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role=user.role,
        created_at=user.created_at,
        updated_at=user.updated_at,
        total_prompts=0,
        total_integrations=0,
        last_activity=None
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Delete a user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Prevent self-deletion
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    
    db.delete(user)
    db.commit()


# ==================== System Statistics ====================

@router.get("/stats", response_model=SystemStatsResponse)
async def get_system_stats(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Get system-wide statistics"""
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    day_ago = now - timedelta(hours=24)
    
    # User stats
    total_users = db.query(func.count(User.id)).scalar() or 0
    
    # Active users (with activity in last 24h)
    active_users = db.query(func.count(func.distinct(UsageLog.user_id))).filter(
        UsageLog.created_at >= day_ago
    ).scalar() or 0
    
    # New users
    new_users_today = db.query(func.count(User.id)).filter(
        User.created_at >= today_start
    ).scalar() or 0
    
    new_users_week = db.query(func.count(User.id)).filter(
        User.created_at >= week_ago
    ).scalar() or 0
    
    # Prompt stats
    total_prompts_today = db.query(func.count(UsageLog.id)).filter(
        UsageLog.usage_type == UsageType.LLM_PROMPT.value,
        UsageLog.created_at >= today_start
    ).scalar() or 0
    
    total_prompts_week = db.query(func.count(UsageLog.id)).filter(
        UsageLog.usage_type == UsageType.LLM_PROMPT.value,
        UsageLog.created_at >= week_ago
    ).scalar() or 0
    
    total_prompts_month = db.query(func.count(UsageLog.id)).filter(
        UsageLog.usage_type == UsageType.LLM_PROMPT.value,
        UsageLog.created_at >= month_ago
    ).scalar() or 0
    
    # Token stats
    total_tokens_today = db.query(func.sum(UsageLog.total_tokens)).filter(
        UsageLog.created_at >= today_start
    ).scalar() or 0
    
    total_tokens_month = db.query(func.sum(UsageLog.total_tokens)).filter(
        UsageLog.created_at >= month_ago
    ).scalar() or 0
    
    # Cost stats
    estimated_cost_today = db.query(func.sum(UsageLog.cost_usd)).filter(
        UsageLog.created_at >= today_start
    ).scalar() or 0.0
    
    estimated_cost_month = db.query(func.sum(UsageLog.cost_usd)).filter(
        UsageLog.created_at >= month_ago
    ).scalar() or 0.0
    
    # Provider usage
    provider_stats = db.query(
        UsageLog.provider,
        func.count(UsageLog.id).label('total_calls'),
        func.sum(UsageLog.total_tokens).label('total_tokens'),
        func.sum(UsageLog.cost_usd).label('total_cost')
    ).filter(
        UsageLog.provider.isnot(None),
        UsageLog.created_at >= month_ago
    ).group_by(UsageLog.provider).all()
    
    provider_usage = [
        ProviderUsageStats(
            provider=p[0] or "unknown",
            total_calls=p[1] or 0,
            total_tokens=p[2] or 0,
            total_cost_usd=float(p[3] or 0)
        )
        for p in provider_stats
    ]
    
    # Daily usage (last 30 days)
    daily_stats = []
    for i in range(30):
        day = today_start - timedelta(days=i)
        next_day = day + timedelta(days=1)
        
        day_prompts = db.query(func.count(UsageLog.id)).filter(
            UsageLog.usage_type == UsageType.LLM_PROMPT.value,
            UsageLog.created_at >= day,
            UsageLog.created_at < next_day
        ).scalar() or 0
        
        day_tokens = db.query(func.sum(UsageLog.total_tokens)).filter(
            UsageLog.created_at >= day,
            UsageLog.created_at < next_day
        ).scalar() or 0
        
        day_cost = db.query(func.sum(UsageLog.cost_usd)).filter(
            UsageLog.created_at >= day,
            UsageLog.created_at < next_day
        ).scalar() or 0.0
        
        day_users = db.query(func.count(func.distinct(UsageLog.user_id))).filter(
            UsageLog.created_at >= day,
            UsageLog.created_at < next_day
        ).scalar() or 0
        
        daily_stats.append(DailyUsageStats(
            date=day.strftime("%Y-%m-%d"),
            total_prompts=day_prompts,
            total_tokens=day_tokens,
            total_cost_usd=float(day_cost),
            unique_users=day_users
        ))
    
    daily_stats.reverse()  # Oldest first
    
    # Top users by prompts (last 30 days)
    top_users_query = db.query(
        User.id,
        User.email,
        User.full_name,
        func.count(UsageLog.id).label('prompt_count'),
        func.sum(UsageLog.total_tokens).label('total_tokens')
    ).join(UsageLog, User.id == UsageLog.user_id).filter(
        UsageLog.usage_type == UsageType.LLM_PROMPT.value,
        UsageLog.created_at >= month_ago
    ).group_by(User.id, User.email, User.full_name).order_by(
        desc('prompt_count')
    ).limit(10).all()
    
    top_users = [
        {
            "id": u[0],
            "email": u[1],
            "full_name": u[2],
            "prompt_count": u[3],
            "total_tokens": u[4] or 0
        }
        for u in top_users_query
    ]
    
    return SystemStatsResponse(
        total_users=total_users,
        active_users=active_users,
        new_users_today=new_users_today,
        new_users_week=new_users_week,
        total_prompts_today=total_prompts_today,
        total_prompts_week=total_prompts_week,
        total_prompts_month=total_prompts_month,
        total_tokens_today=total_tokens_today,
        total_tokens_month=total_tokens_month,
        estimated_cost_today=float(estimated_cost_today),
        estimated_cost_month=float(estimated_cost_month),
        provider_usage=provider_usage,
        daily_usage=daily_stats,
        top_users=top_users
    )


# ==================== Usage Logs ====================

@router.get("/usage", response_model=UsageListResponse)
async def list_usage_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user_id: Optional[int] = None,
    usage_type: Optional[str] = None,
    provider: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """List usage logs with filters"""
    query = db.query(UsageLog)
    
    # Apply filters
    if user_id:
        query = query.filter(UsageLog.user_id == user_id)
    if usage_type:
        query = query.filter(UsageLog.usage_type == usage_type)
    if provider:
        query = query.filter(UsageLog.provider == provider)
    if start_date:
        query = query.filter(UsageLog.created_at >= start_date)
    if end_date:
        query = query.filter(UsageLog.created_at <= end_date)
    
    # Count and aggregate
    total = query.count()
    total_tokens = query.with_entities(func.sum(UsageLog.total_tokens)).scalar() or 0
    total_cost = query.with_entities(func.sum(UsageLog.cost_usd)).scalar() or 0.0
    
    # Paginate
    logs = query.order_by(desc(UsageLog.created_at)).offset((page - 1) * page_size).limit(page_size).all()
    
    return UsageListResponse(
        logs=[UsageLogResponse.model_validate(log) for log in logs],
        total=total,
        page=page,
        page_size=page_size,
        total_tokens=total_tokens,
        total_cost=float(total_cost)
    )


# ==================== Integration Stats ====================

@router.get("/integrations", response_model=IntegrationStatsResponse)
async def get_integration_stats(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Get integration statistics by provider"""
    stats = db.query(
        APICredential.provider,
        func.count(func.distinct(APICredential.user_id)).label('total_users'),
        func.count(APICredential.id).label('total_credentials')
    ).group_by(APICredential.provider).all()
    
    integrations = [
        IntegrationStats(
            provider=s[0],
            total_users=s[1],
            total_credentials=s[2]
        )
        for s in stats
    ]
    
    total = db.query(func.count(APICredential.id)).scalar() or 0
    
    return IntegrationStatsResponse(
        integrations=integrations,
        total_integrations=total
    )


# ==================== Plan Statistics ====================

@router.get("/plans/stats")
async def get_plan_statistics(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Get user count by subscription plan"""
    plan_stats = get_plan_stats_by_type(db)
    
    total_users = db.query(func.count(User.id)).scalar() or 0
    
    return {
        "plans": plan_stats,
        "total_users": total_users,
        "distribution": {
            plan: round((count / total_users * 100) if total_users > 0 else 0, 1)
            for plan, count in plan_stats.items()
        }
    }


# ==================== LLM Statistics ====================

@router.get("/llm/stats")
async def get_llm_statistics(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user)
):
    """Get LLM usage statistics and account balances"""
    month_ago = datetime.utcnow() - timedelta(days=30)
    
    # LLM usage by provider and model
    llm_stats = db.query(
        UsageLog.provider,
        UsageLog.model,
        func.count(UsageLog.id).label('total_calls'),
        func.sum(UsageLog.input_tokens).label('input_tokens'),
        func.sum(UsageLog.output_tokens).label('output_tokens'),
        func.sum(UsageLog.total_tokens).label('total_tokens'),
        func.sum(UsageLog.cost_usd).label('total_cost'),
        func.avg(UsageLog.request_duration_ms).label('avg_duration')
    ).filter(
        UsageLog.usage_type == UsageType.LLM_PROMPT.value,
        UsageLog.created_at >= month_ago
    ).group_by(UsageLog.provider, UsageLog.model).all()
    
    providers = {}
    for stat in llm_stats:
        provider = stat[0] or "unknown"
        model = stat[1] or "unknown"
        
        if provider not in providers:
            providers[provider] = {
                "models": {},
                "total_calls": 0,
                "total_tokens": 0,
                "total_cost": 0.0
            }
        
        providers[provider]["models"][model] = {
            "calls": stat[2] or 0,
            "input_tokens": stat[3] or 0,
            "output_tokens": stat[4] or 0,
            "total_tokens": stat[5] or 0,
            "cost_usd": float(stat[6] or 0),
            "avg_duration_ms": int(stat[7] or 0)
        }
        providers[provider]["total_calls"] += stat[2] or 0
        providers[provider]["total_tokens"] += stat[5] or 0
        providers[provider]["total_cost"] += float(stat[6] or 0)
    
    # Get API keys status (just check if configured, not actual balance)
    api_keys_status = {
        "openai": bool(getattr(settings, 'OPENAI_API_KEY', None)),
        "anthropic": bool(getattr(settings, 'ANTHROPIC_API_KEY', None)),
        "google": bool(getattr(settings, 'GOOGLE_API_KEY', None)),
    }
    
    # Calculate totals
    total_cost_month = sum(p["total_cost"] for p in providers.values())
    total_tokens_month = sum(p["total_tokens"] for p in providers.values())
    total_calls_month = sum(p["total_calls"] for p in providers.values())
    
    return {
        "providers": providers,
        "api_keys_configured": api_keys_status,
        "summary": {
            "total_calls_30d": total_calls_month,
            "total_tokens_30d": total_tokens_month,
            "total_cost_30d": round(total_cost_month, 4),
            "avg_cost_per_call": round(total_cost_month / total_calls_month, 6) if total_calls_month > 0 else 0
        }
    }


# ==================== Tool Call Logs (usage_logs) ====================

@router.get("/tool-calls")
async def list_tool_calls(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user_id: Optional[int] = None,
    provider: Optional[str] = None,
    action: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    List individual tool call logs (usage_type = agent_action).

    Complementary to /traces: shows each API call individually,
    useful for debugging specific provider calls and tracking errors.
    """
    query = db.query(UsageLog).filter(
        UsageLog.usage_type == UsageType.AGENT_ACTION.value
    )

    if user_id:
        query = query.filter(UsageLog.user_id == user_id)
    if provider:
        query = query.filter(UsageLog.provider == provider)
    if action:
        query = query.filter(UsageLog.action == action)
    if status_filter:
        query = query.filter(UsageLog.status == status_filter)
    if search:
        query = query.filter(
            (UsageLog.action.ilike(f"%{search}%")) |
            (UsageLog.provider.ilike(f"%{search}%")) |
            (UsageLog.extra_data.ilike(f"%{search}%"))
        )

    total = query.count()
    logs = (
        query.order_by(desc(UsageLog.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    user_ids_set = list({log.user_id for log in logs if log.user_id})
    users_map: Dict = {}
    if user_ids_set:
        user_rows = db.query(User.id, User.email, User.full_name).filter(
            User.id.in_(user_ids_set)
        ).all()
        users_map = {u[0]: {"email": u[1], "full_name": u[2]} for u in user_rows}

    items = []
    for log in logs:
        extra = {}
        if log.extra_data:
            try:
                extra = json.loads(log.extra_data)
            except (json.JSONDecodeError, TypeError):
                extra = {"raw": log.extra_data}

        user_info = users_map.get(log.user_id, {})
        items.append({
            "id": log.id,
            "created_at": log.created_at.isoformat() + "Z",
            "user_id": log.user_id,
            "user_email": user_info.get("email"),
            "user_name": user_info.get("full_name"),
            "provider": log.provider,
            "action": log.action,
            "status": log.status,
            "error_message": log.error_message,
            "duration_ms": log.request_duration_ms,
            "tool_name": extra.get("tool_name"),
            "arguments": extra.get("arguments", {}),
            "response_preview": extra.get("response_preview"),
            "workspace_id": extra.get("workspace_id"),
            "user_query": extra.get("user_query"),
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ==================== Onboarding Tools (testing) ====================

@router.post("/users/{user_id}/reset-phone", status_code=status.HTTP_200_OK)
async def reset_user_phone(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Clear the WhatsApp phone link for a user and reset the associated contact's
    onboarding state, so the number can go through onboarding again.
    """
    from app.models.contact import Contact

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    phone = user.whatsapp_phone

    # Clear phone on the User record
    user.whatsapp_phone = None
    user.whatsapp_verified = False
    user.whatsapp_verified_at = None

    # Unlink + reset the Contact that pointed to this user
    contacts = db.query(Contact).filter(Contact.user_id == user_id).all()
    for contact in contacts:
        contact.user_id = None
        contact.collected_data = {}
        contact.signup_source = None

    db.commit()

    return {
        "user_id": user_id,
        "phone_cleared": phone,
        "contacts_reset": len(contacts),
        "message": f"Número {phone or '(nenhum)'} removido. O contato pode passar pelo onboarding novamente.",
    }


@router.post("/users/{user_id}/reset-connections", status_code=status.HTTP_200_OK)
async def reset_user_connections(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Delete all API credentials (integrations) for a user.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    deleted = db.query(APICredential).filter(APICredential.user_id == user_id).delete()
    db.commit()

    return {
        "user_id": user_id,
        "credentials_deleted": deleted,
        "message": f"{deleted} conexão(ões) removida(s).",
    }




class OnboardingResetRequest(BaseModel):
    phone: str  # E.g. "+5511999990000"
    hard: bool = False  # If True, also deletes the User account entirely


class OnboardingResetResponse(BaseModel):
    phone: str
    contact_reset: bool
    user_unlinked: bool
    user_deleted: bool
    message: str


@router.post("/reset-onboarding", response_model=OnboardingResetResponse)
async def reset_onboarding(
    request: OnboardingResetRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Reset onboarding state for a phone number.

    Useful during beta testing to let a number go through onboarding again.

    - **phone**: WhatsApp number in international format (+5548...)
    - **hard** (default False):
      - False → soft reset: clears onboarding state + unlinks user from contact.
        The User account is kept; only the Contact link is cleared.
      - True → hard reset: also deletes the User and all their data
        (credentials, workspace, etc.). Use to simulate a completely new person.
    """
    from app.models.contact import Contact
    from app.models.workspace import WorkspaceMember, Workspace

    # Normalize phone: strip spaces/dashes
    phone = request.phone.strip().replace(" ", "").replace("-", "")

    # Find contact by channel_identifier
    contact = db.query(Contact).filter(
        Contact.channel_type == "whatsapp",
        Contact.channel_identifier == phone,
    ).first()

    if not contact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Nenhum contato encontrado para o número {phone}."
        )

    user_id = contact.user_id
    user_deleted = False
    user_unlinked = False

    if user_id:
        user = db.query(User).filter(User.id == user_id).first()

        if user:
            # Always clear the WhatsApp link from the user
            user.whatsapp_phone = None
            user.whatsapp_verified = False
            user.whatsapp_verified_at = None
            user_unlinked = True

            if request.hard:
                # Delete User and cascade (credentials, workspace membership)
                # WorkspaceMember cascade handled by ORM
                db.delete(user)
                user_deleted = True
                user_unlinked = False  # deleted, not just unlinked

    # Reset contact
    contact.user_id = None
    contact.collected_data = {}
    contact.name = None
    contact.signup_source = None

    db.commit()

    action = "deletado" if user_deleted else ("desvinculado" if user_unlinked else "sem user vinculado")
    return OnboardingResetResponse(
        phone=phone,
        contact_reset=True,
        user_unlinked=user_unlinked,
        user_deleted=user_deleted,
        message=(
            f"Onboarding resetado para {phone}. "
            f"User: {action}. "
            "O número pode passar pelo onboarding novamente."
        ),
    )


# ==================== Query Traces (Audit) ====================

@router.get("/traces")
async def list_traces(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user_id: Optional[int] = None,
    contact_id: Optional[int] = None,
    conversation_id: Optional[int] = None,
    channel_id: Optional[int] = None,
    is_failed: Optional[bool] = None,
    is_owner_channel: Optional[bool] = None,
    provider: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    List full interaction traces with filters.

    Each trace captures the complete flow: user question → tool calls
    (with API responses) → LLM response. Use this to debug hallucinations
    and track system behavior.
    """
    from app.models.query_trace import QueryTrace
    from app.models.contact import Contact

    query = db.query(QueryTrace)

    if user_id is not None:
        query = query.filter(QueryTrace.user_id == user_id)
    if contact_id is not None:
        query = query.filter(QueryTrace.contact_id == contact_id)
    if conversation_id is not None:
        query = query.filter(QueryTrace.conversation_id == conversation_id)
    if channel_id is not None:
        query = query.filter(QueryTrace.channel_id == channel_id)
    if is_failed is not None:
        query = query.filter(QueryTrace.is_failed == is_failed)
    if is_owner_channel is not None:
        query = query.filter(QueryTrace.is_owner_channel == is_owner_channel)
    if start_date:
        query = query.filter(QueryTrace.created_at >= start_date)
    if end_date:
        query = query.filter(QueryTrace.created_at <= end_date)
    if provider:
        # Search in JSONB array providers_used
        query = query.filter(QueryTrace.providers_used.op("@>")(json.dumps([provider])))
    if search:
        query = query.filter(
            (QueryTrace.user_query.ilike(f"%{search}%"))
            | (QueryTrace.response_content.ilike(f"%{search}%"))
        )

    total = query.count()
    traces = (
        query.order_by(desc(QueryTrace.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Batch-fetch user/contact info for enrichment
    user_ids = {t.user_id for t in traces if t.user_id}
    contact_ids = {t.contact_id for t in traces if t.contact_id}

    users_map: Dict[int, Dict] = {}
    if user_ids:
        for u in db.query(User).filter(User.id.in_(user_ids)).all():
            users_map[u.id] = {"email": u.email, "full_name": u.full_name}

    contacts_map: Dict[int, str] = {}
    if contact_ids:
        for c in db.query(Contact).filter(Contact.id.in_(contact_ids)).all():
            contacts_map[c.id] = c.channel_identifier

    items = []
    for t in traces:
        user_info = users_map.get(t.user_id, {})
        items.append({
            "id": t.id,
            "created_at": t.created_at.isoformat() + "Z" if t.created_at else None,
            "user_id": t.user_id,
            "user_email": user_info.get("email"),
            "user_name": user_info.get("full_name"),
            "contact_phone": contacts_map.get(t.contact_id),
            "conversation_id": t.conversation_id,
            "user_query": t.user_query,
            "response_preview": (t.response_content[:200] + "...") if t.response_content and len(t.response_content) > 200 else t.response_content,
            "tool_calls_made": t.tool_calls_made or [],
            "providers_used": t.providers_used or [],
            "model": t.model,
            "execution_time_ms": t.execution_time_ms,
            "rounds_executed": t.rounds_executed,
            "terminated_reason": t.terminated_reason,
            "is_failed": t.is_failed,
            "is_owner_channel": t.is_owner_channel,
            "confidence_score": t.confidence_score,
            "has_unverified_data": t.has_unverified_data,
            "total_cost_usd": t.total_cost_usd,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/traces/{trace_id}")
async def get_trace_detail(
    trace_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Get full trace detail including expanded steps.

    The trace field contains the complete execution flow:
    - step type "user_query": what the user asked
    - step type "tool_call": tool name, arguments, and FULL API response
    - step type "assistant_response": what the LLM told the user

    Compare tool_call results with assistant_response to detect hallucinations.
    """
    from app.models.query_trace import QueryTrace
    from app.models.contact import Contact

    trace = db.query(QueryTrace).filter(QueryTrace.id == trace_id).first()
    if not trace:
        raise HTTPException(status_code=404, detail="Trace not found")

    user_info = {}
    if trace.user_id:
        user = db.query(User).filter(User.id == trace.user_id).first()
        if user:
            user_info = {"email": user.email, "full_name": user.full_name}

    contact_phone = None
    if trace.contact_id:
        contact = db.query(Contact).filter(Contact.id == trace.contact_id).first()
        if contact:
            contact_phone = contact.channel_identifier

    return {
        "id": trace.id,
        "created_at": trace.created_at.isoformat() + "Z" if trace.created_at else None,
        # Identity
        "user_id": trace.user_id,
        "user_email": user_info.get("email"),
        "user_name": user_info.get("full_name"),
        "contact_id": trace.contact_id,
        "contact_phone": contact_phone,
        "channel_id": trace.channel_id,
        "conversation_id": trace.conversation_id,
        "is_owner_channel": trace.is_owner_channel,
        # Query & response
        "user_query": trace.user_query,
        "response_content": trace.response_content,
        "trace": trace.trace,
        # Provenance
        "provenance_summary": trace.provenance_summary,
        "confidence_score": trace.confidence_score,
        "has_unverified_data": trace.has_unverified_data,
        # LLM metadata
        "model": trace.model,
        "llm_provider": trace.llm_provider,
        "input_tokens": trace.input_tokens,
        "output_tokens": trace.output_tokens,
        "total_cost_usd": trace.total_cost_usd,
        "execution_time_ms": trace.execution_time_ms,
        "rounds_executed": trace.rounds_executed,
        "llm_calls_count": trace.llm_calls_count,
        "terminated_reason": trace.terminated_reason,
        "provider_metadata": trace.provider_metadata,
        # Tools
        "tool_calls_made": trace.tool_calls_made or [],
        "providers_used": trace.providers_used or [],
        # Status
        "is_failed": trace.is_failed,
        # Message links
        "inbound_message_id": trace.inbound_message_id,
        "outbound_message_id": trace.outbound_message_id,
    }


@router.get("/traces/session/{conversation_id}")
async def get_session_traces(
    conversation_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Get all traces for a conversation (session view)."""
    from app.models.query_trace import QueryTrace

    traces = (
        db.query(QueryTrace)
        .filter(QueryTrace.conversation_id == conversation_id)
        .order_by(QueryTrace.created_at)
        .all()
    )

    return {
        "conversation_id": conversation_id,
        "total": len(traces),
        "traces": [
            {
                "id": t.id,
                "created_at": t.created_at.isoformat() + "Z" if t.created_at else None,
                "user_query": t.user_query,
                "response_preview": (t.response_content[:200] + "...") if t.response_content and len(t.response_content) > 200 else t.response_content,
                "tool_calls_made": t.tool_calls_made or [],
                "providers_used": t.providers_used or [],
                "execution_time_ms": t.execution_time_ms,
                "rounds_executed": t.rounds_executed,
                "terminated_reason": t.terminated_reason,
                "is_failed": t.is_failed,
                "confidence_score": t.confidence_score,
                "total_cost_usd": t.total_cost_usd,
            }
            for t in traces
        ],
    }


@router.get("/traces/user/{user_id}")
async def get_user_traces(
    user_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Get all traces for a specific user."""
    from app.models.query_trace import QueryTrace

    query = db.query(QueryTrace).filter(QueryTrace.user_id == user_id)
    total = query.count()

    traces = (
        query.order_by(desc(QueryTrace.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "user_id": user_id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "traces": [
            {
                "id": t.id,
                "created_at": t.created_at.isoformat() + "Z" if t.created_at else None,
                "user_query": t.user_query,
                "response_preview": (t.response_content[:200] + "...") if t.response_content and len(t.response_content) > 200 else t.response_content,
                "tool_calls_made": t.tool_calls_made or [],
                "providers_used": t.providers_used or [],
                "execution_time_ms": t.execution_time_ms,
                "rounds_executed": t.rounds_executed,
                "terminated_reason": t.terminated_reason,
                "is_failed": t.is_failed,
                "confidence_score": t.confidence_score,
                "total_cost_usd": t.total_cost_usd,
                "conversation_id": t.conversation_id,
            }
            for t in traces
        ],
    }


# ==================== Feedback ====================

@router.get("/feedbacks")
async def list_feedbacks(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    rating: Optional[int] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """List user feedbacks with optional rating filter."""
    from app.models.user_feedback import UserFeedback
    from app.models.contact import Contact

    query = db.query(UserFeedback)
    if rating:
        query = query.filter(UserFeedback.rating == rating)

    total = query.count()
    avg_rating = db.query(func.avg(UserFeedback.rating)).scalar()

    feedbacks = (
        query.order_by(desc(UserFeedback.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Enrich with contact/user info
    items = []
    for fb in feedbacks:
        contact = db.query(Contact).filter(Contact.id == fb.contact_id).first()
        user = db.query(User).filter(User.id == fb.user_id).first() if fb.user_id else None
        items.append({
            "id": fb.id,
            "rating": fb.rating,
            "comment": fb.comment,
            "trigger": fb.trigger,
            "created_at": fb.created_at.isoformat() + "Z" if fb.created_at else None,
            "contact_name": contact.get_display_name() if contact else None,
            "contact_phone": contact.channel_identifier if contact else None,
            "user_email": user.email if user else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "avg_rating": round(float(avg_rating), 1) if avg_rating else None,
    }


# ==================== Billing Stats (Admin) ====================

@router.get("/billing/stats")
async def get_billing_stats(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Get billing statistics: revenue, MRR, plan distribution, recent events."""
    from app.services.billing.billing_service import BillingService
    service = BillingService(db)
    return service.get_admin_billing_stats()


@router.post("/billing/reconcile")
async def trigger_reconciliation(
    hours_back: int = Query(48, ge=1, le=168, description="Horas para verificar checkouts pendentes"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Trigger manual reconciliation — check MercadoPago for missed webhook payments.

    Queries all pending checkouts from the last `hours_back` hours and
    verifies if they were actually paid. If so, upgrades the workspace.
    """
    from app.services.billing.billing_service import BillingService
    service = BillingService(db)

    results = await service.reconcile_pending_checkouts(hours_back=hours_back)
    scheduled = service.apply_scheduled_changes()

    return {
        "reconciled_payments": results,
        "scheduled_changes_applied": scheduled,
        "summary": {
            "payments_found": len(results),
            "plan_changes_applied": len(scheduled),
        },
    }


@router.post("/billing/apply-scheduled")
async def apply_scheduled_changes(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Apply all scheduled plan changes (downgrades/cancellations) that are past due."""
    from app.services.billing.billing_service import BillingService
    service = BillingService(db)
    results = service.apply_scheduled_changes()
    return {
        "applied": results,
        "count": len(results),
    }

