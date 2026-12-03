"""Waitlist and Invite Endpoints"""
import httpx
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.db.session import get_db
from app.core.config import settings
from app.core.deps import get_current_active_user
from app.core.security import get_password_hash
from app.models.user import User
from app.models.lead import Lead, Invite
from app.schemas.lead import (
    LeadCreate, LeadResponse, LeadListResponse,
    InviteCreate, InviteResponse, InviteAccept
)
from app.schemas.user import UserResponse


router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


async def verify_recaptcha(token: str) -> bool:
    """Verify reCAPTCHA token with Google"""
    # Skip verification in development if no secret key
    if not settings.RECAPTCHA_SECRET_KEY:
        return True
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://www.google.com/recaptcha/api/siteverify",
            data={
                "secret": settings.RECAPTCHA_SECRET_KEY,
                "response": token
            }
        )
        result = response.json()
        return result.get("success", False)


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def create_lead(
    request: Request,
    lead_in: LeadCreate,
    db: Session = Depends(get_db)
):
    """
    Register a new lead in the waitlist
    """
    # Verify reCAPTCHA
    if not await verify_recaptcha(lead_in.captcha_token):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captcha inválido. Tente novamente."
        )
    
    # Check if email already exists in leads
    existing_lead = db.query(Lead).filter(Lead.email == lead_in.email).first()
    if existing_lead:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já está na lista de espera"
        )
    
    # Check if email already has an account
    existing_user = db.query(User).filter(User.email == lead_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já possui uma conta"
        )
    
    # Create lead
    lead = Lead(
        name=lead_in.name,
        email=lead_in.email,
        company=lead_in.company,
        status="pending"
    )
    
    db.add(lead)
    db.commit()
    db.refresh(lead)
    
    return lead


@router.get("", response_model=LeadListResponse)
async def list_leads(
    skip: int = 0,
    limit: int = 50,
    status: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List all leads (admin only)
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado"
        )
    
    query = db.query(Lead)
    if status:
        query = query.filter(Lead.status == status)
    
    total = query.count()
    leads = query.order_by(Lead.created_at.desc()).offset(skip).limit(limit).all()
    
    return {"leads": leads, "total": total}


# Invite endpoints
@router.post("/invites", response_model=InviteResponse, status_code=status.HTTP_201_CREATED)
async def create_invite(
    invite_in: InviteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Create an invite for a lead (admin only)
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado"
        )
    
    # Check if email already has an active invite
    existing_invite = db.query(Invite).filter(
        Invite.email == invite_in.email,
        Invite.is_used == False
    ).first()
    
    if existing_invite:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já possui um convite ativo"
        )
    
    # Create invite
    invite = Invite(
        token=Invite.generate_token(),
        email=invite_in.email,
        lead_id=invite_in.lead_id,
        expires_at=datetime.utcnow() + timedelta(days=7),
        created_by_user_id=current_user.id
    )
    
    db.add(invite)
    
    # Update lead status if linked
    if invite_in.lead_id:
        lead = db.query(Lead).filter(Lead.id == invite_in.lead_id).first()
        if lead:
            lead.status = "invited"
    
    db.commit()
    db.refresh(invite)
    
    # Add invite URL
    base_url = settings.FRONTEND_URL or "http://localhost:3000"
    invite.invite_url = f"{base_url}/invite/{invite.token}"
    
    return invite


@router.get("/invites/{token}", response_model=InviteResponse)
async def get_invite(
    token: str,
    db: Session = Depends(get_db)
):
    """
    Get invite details by token (public - for registration page)
    """
    invite = db.query(Invite).filter(Invite.token == token).first()
    
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Convite não encontrado"
        )
    
    if invite.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este convite já foi utilizado"
        )
    
    if invite.expires_at and invite.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este convite expirou"
        )
    
    return invite


@router.post("/invites/{token}/accept", response_model=UserResponse)
@limiter.limit("5/minute")
async def accept_invite(
    request: Request,
    token: str,
    data: InviteAccept,
    db: Session = Depends(get_db)
):
    """
    Accept an invite and create user account
    """
    invite = db.query(Invite).filter(Invite.token == token).first()
    
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Convite não encontrado"
        )
    
    if invite.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este convite já foi utilizado"
        )
    
    if invite.expires_at and invite.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este convite expirou"
        )
    
    # Check if email already has an account
    existing_user = db.query(User).filter(User.email == invite.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já possui uma conta"
        )
    
    # Create user
    user = User(
        email=invite.email,
        hashed_password=get_password_hash(data.password),
        full_name=data.full_name,
        is_active=True,
        is_superuser=False
    )
    
    db.add(user)
    
    # Mark invite as used
    invite.is_used = True
    invite.used_at = datetime.utcnow()
    
    # Update lead status if linked
    if invite.lead_id:
        lead = db.query(Lead).filter(Lead.id == invite.lead_id).first()
        if lead:
            lead.status = "converted"
    
    db.commit()
    db.refresh(user)
    
    return user
