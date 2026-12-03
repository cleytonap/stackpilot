"""Password Reset Endpoints"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.db.session import get_db
from app.core.config import settings
from app.core.security import get_password_hash
from app.models.user import User
from app.models.lead import PasswordReset
from app.schemas.lead import PasswordResetRequest, PasswordResetConfirm, PasswordResetResponse


router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


async def send_password_reset_email(email: str, token: str, name: str = None):
    """
    Send password reset email
    TODO: Implement with SendGrid or other email provider
    """
    import logging
    logger = logging.getLogger(__name__)
    
    reset_url = f"{settings.FRONTEND_URL or 'http://localhost:3000'}/reset-password/{token}"
    
    # For now, just log the reset URL (implement email sending later)
    logger.info(f"[PasswordReset] Reset URL for {email}: {reset_url}")
    
    # TODO: Implement actual email sending with SendGrid
    # from app.agents.email import EmailAgent
    # agent = EmailAgent()
    # await agent.send_email(
    #     to=email,
    #     subject="Redefinição de senha - StackPilot",
    #     body=f"Olá {name or 'usuário'},\n\nClique no link abaixo para redefinir sua senha:\n{reset_url}\n\nEste link expira em 1 hora."
    # )


@router.post("/request", response_model=PasswordResetResponse)
@limiter.limit("3/minute")
async def request_password_reset(
    request: Request,
    data: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Request a password reset email
    """
    # Find user
    user = db.query(User).filter(User.email == data.email).first()
    
    # Always return success to prevent email enumeration
    if not user:
        return {"message": "Se o e-mail existir, você receberá um link de redefinição"}
    
    # Invalidate any existing reset tokens for this user
    db.query(PasswordReset).filter(
        PasswordReset.user_id == user.id,
        PasswordReset.is_used == False
    ).update({"is_used": True})
    
    # Create new reset token
    reset = PasswordReset(
        user_id=user.id,
        token=PasswordReset.generate_token(),
        expires_at=datetime.utcnow() + timedelta(hours=1)
    )
    
    db.add(reset)
    db.commit()
    db.refresh(reset)
    
    # Send email in background
    background_tasks.add_task(
        send_password_reset_email,
        user.email,
        reset.token,
        user.full_name
    )
    
    return {"message": "Se o e-mail existir, você receberá um link de redefinição"}


@router.get("/verify/{token}", response_model=PasswordResetResponse)
async def verify_reset_token(
    token: str,
    db: Session = Depends(get_db)
):
    """
    Verify if a password reset token is valid
    """
    reset = db.query(PasswordReset).filter(PasswordReset.token == token).first()
    
    if not reset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Token inválido ou expirado"
        )
    
    if reset.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este link já foi utilizado"
        )
    
    if reset.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este link expirou"
        )
    
    return {"message": "Token válido"}


@router.post("/confirm", response_model=PasswordResetResponse)
@limiter.limit("5/minute")
async def confirm_password_reset(
    request: Request,
    data: PasswordResetConfirm,
    db: Session = Depends(get_db)
):
    """
    Confirm password reset with new password
    """
    reset = db.query(PasswordReset).filter(PasswordReset.token == data.token).first()
    
    if not reset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Token inválido"
        )
    
    if reset.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este link já foi utilizado"
        )
    
    if reset.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este link expirou"
        )
    
    # Validate password
    if len(data.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A senha deve ter pelo menos 6 caracteres"
        )
    
    # Update user password
    user = db.query(User).filter(User.id == reset.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado"
        )
    
    user.hashed_password = get_password_hash(data.new_password)
    
    # Mark reset token as used
    reset.is_used = True
    reset.used_at = datetime.utcnow()
    
    db.commit()
    
    return {"message": "Senha alterada com sucesso"}
