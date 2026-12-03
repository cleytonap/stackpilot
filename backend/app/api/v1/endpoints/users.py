"""
User Profile Endpoints - Manage user profile settings

Includes WhatsApp phone linking for the owner-facing bot.
"""

import re
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.core.deps import get_current_active_user, get_db
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


class WhatsAppPhoneRequest(BaseModel):
    """Request to link a WhatsApp phone number."""
    phone: str

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        # Strip spaces, dashes, parentheses
        cleaned = re.sub(r"[\s\-\(\)]+", "", v)
        # Must start with + and have 10-15 digits
        if not re.match(r"^\+\d{10,15}$", cleaned):
            raise ValueError(
                "Formato inválido. Use o formato internacional: +5511999999999"
            )
        return cleaned


class WhatsAppPhoneResponse(BaseModel):
    """Response after linking phone."""
    phone: str
    verified: bool
    message: str


@router.get("/me/whatsapp-phone")
async def get_whatsapp_phone(
    current_user: User = Depends(get_current_active_user),
):
    """Get the current user's linked WhatsApp phone number."""
    return {
        "phone": current_user.whatsapp_phone,
        "verified": current_user.whatsapp_verified,
        "verified_at": current_user.whatsapp_verified_at.isoformat() if current_user.whatsapp_verified_at else None,
    }


@router.post("/me/whatsapp-phone", response_model=WhatsAppPhoneResponse)
async def link_whatsapp_phone(
    request: WhatsAppPhoneRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """
    Link a WhatsApp phone number to the current user.

    This enables the owner-facing WhatsApp bot: the user can send
    messages to the StackPilot WhatsApp number and query their
    connected APIs (Asaas, MercadoPago, etc.).
    """
    # Check if phone is already taken by another user
    existing = db.query(User).filter(
        User.whatsapp_phone == request.phone,
        User.id != current_user.id
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este número já está vinculado a outra conta."
        )

    current_user.whatsapp_phone = request.phone
    current_user.whatsapp_verified = False
    current_user.whatsapp_verified_at = None
    db.commit()

    logger.info(f"User {current_user.id} linked WhatsApp phone: {request.phone}")

    return WhatsAppPhoneResponse(
        phone=request.phone,
        verified=False,
        message="Número vinculado. Envie uma mensagem para o bot para verificar."
    )


@router.post("/me/whatsapp-phone/verify")
async def verify_whatsapp_phone(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """
    Mark the user's WhatsApp phone as verified.

    Called after the user successfully sends a message to the bot
    and receives a response (proving they own the number).
    """
    if not current_user.whatsapp_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum número vinculado. Vincule primeiro via POST /users/me/whatsapp-phone."
        )

    current_user.whatsapp_verified = True
    current_user.whatsapp_verified_at = datetime.utcnow()
    db.commit()

    logger.info(f"User {current_user.id} verified WhatsApp phone: {current_user.whatsapp_phone}")

    return {
        "phone": current_user.whatsapp_phone,
        "verified": True,
        "verified_at": current_user.whatsapp_verified_at.isoformat(),
    }


@router.delete("/me/whatsapp-phone")
async def unlink_whatsapp_phone(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Remove the linked WhatsApp phone number."""
    current_user.whatsapp_phone = None
    current_user.whatsapp_verified = False
    current_user.whatsapp_verified_at = None
    db.commit()

    logger.info(f"User {current_user.id} unlinked WhatsApp phone")

    return {"message": "Número desvinculado com sucesso."}
