"""
Email Verification Service

Handles email verification tokens and sending verification emails.
"""

import secrets
import logging
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.subscription import EmailVerification, Subscription, PlanType
from app.core.config import settings

logger = logging.getLogger(__name__)

# Token expiration time
VERIFICATION_TOKEN_EXPIRE_HOURS = 24


class EmailVerificationService:
    """
    Service for handling email verification.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_verification_token(self, user: User) -> str:
        """
        Create a new email verification token for a user.
        
        Args:
            user: User to create token for
            
        Returns:
            Verification token string
        """
        # Generate secure token
        token = secrets.token_urlsafe(32)
        
        # Create verification record
        verification = EmailVerification(
            user_id=user.id,
            token=token,
            expires_at=datetime.utcnow() + timedelta(hours=VERIFICATION_TOKEN_EXPIRE_HOURS)
        )
        
        self.db.add(verification)
        self.db.commit()
        
        return token
    
    def verify_email(self, token: str) -> tuple[bool, str, Optional[User]]:
        """
        Verify email using token.
        
        Args:
            token: Verification token
            
        Returns:
            Tuple of (success, message, user)
        """
        # Find verification record
        verification = self.db.query(EmailVerification).filter(
            EmailVerification.token == token
        ).first()
        
        if not verification:
            return False, "Token de verificação inválido.", None
        
        if not verification.is_valid():
            return False, "Token de verificação expirado. Solicite um novo.", None
        
        # Get user
        user = self.db.query(User).filter(User.id == verification.user_id).first()
        if not user:
            return False, "Usuário não encontrado.", None
        
        # Mark email as verified
        user.email_verified = True
        user.email_verified_at = datetime.utcnow()
        
        # Mark token as used
        verification.is_used = True
        verification.verified_at = datetime.utcnow()
        
        self.db.commit()
        
        logger.info(f"Email verified for user {user.email}")
        
        return True, "Email verificado com sucesso!", user
    
    def send_verification_email(self, user: User, token: str) -> bool:
        """
        Send verification email to user.
        
        Args:
            user: User to send email to
            token: Verification token
            
        Returns:
            True if email sent successfully
        """
        try:
            # Build verification URL
            frontend_url = getattr(settings, 'FRONTEND_URL', 'http://localhost:3000')
            verification_url = f"{frontend_url}/verify-email?token={token}"
            
            # Email content
            subject = "Verifique seu email - StackPilot"
            html_content = f"""
            <html>
            <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #4F46E5;">StackPilot</h1>
                </div>
                
                <h2>Olá, {user.full_name or 'usuário'}!</h2>
                
                <p>Obrigado por se cadastrar no StackPilot. Para ativar sua conta, clique no botão abaixo:</p>
                
                <div style="text-align: center; margin: 30px 0;">
                    <a href="{verification_url}" 
                       style="background-color: #4F46E5; color: white; padding: 12px 30px; 
                              text-decoration: none; border-radius: 8px; font-weight: bold;">
                        Verificar meu email
                    </a>
                </div>
                
                <p style="color: #666; font-size: 14px;">
                    Ou copie e cole este link no seu navegador:<br>
                    <a href="{verification_url}">{verification_url}</a>
                </p>
                
                <p style="color: #666; font-size: 14px;">
                    Este link expira em 24 horas.
                </p>
                
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                
                <p style="color: #999; font-size: 12px; text-align: center;">
                    Se você não criou uma conta no StackPilot, ignore este email.
                </p>
            </body>
            </html>
            """
            
            # Try to send via SendGrid if configured
            sendgrid_api_key = getattr(settings, 'SENDGRID_API_KEY', None)
            if sendgrid_api_key:
                return self._send_via_sendgrid(user.email, subject, html_content)
            
            # Log for development
            logger.info(f"[DEV] Verification email for {user.email}: {verification_url}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending verification email: {e}")
            return False
    
    def _send_via_sendgrid(self, to_email: str, subject: str, html_content: str) -> bool:
        """Send email via SendGrid"""
        try:
            from sendgrid import SendGridAPIClient
            from sendgrid.helpers.mail import Mail
            
            message = Mail(
                from_email=getattr(settings, 'SENDGRID_FROM_EMAIL', 'noreply@stackpilot.com.br'),
                to_emails=to_email,
                subject=subject,
                html_content=html_content
            )
            
            sg = SendGridAPIClient(settings.SENDGRID_API_KEY)
            response = sg.send(message)
            
            return response.status_code in [200, 201, 202]
            
        except Exception as e:
            logger.error(f"SendGrid error: {e}")
            return False
    
    def resend_verification(self, email: str) -> tuple[bool, str]:
        """
        Resend verification email.
        
        Args:
            email: User email
            
        Returns:
            Tuple of (success, message)
        """
        user = self.db.query(User).filter(User.email == email).first()
        
        if not user:
            # Don't reveal if email exists
            return True, "Se o email existir, enviaremos um novo link de verificação."
        
        if user.email_verified:
            return False, "Este email já foi verificado."
        
        # Create new token and send
        token = self.create_verification_token(user)
        self.send_verification_email(user, token)
        
        return True, "Email de verificação enviado!"


def create_subscription_for_user(db: Session, user_id: int, plan_type: PlanType = PlanType.FREE) -> Subscription:
    """
    Create a new subscription for a user.
    
    Args:
        db: Database session
        user_id: User ID
        plan_type: Plan type (default: FREE)
        
    Returns:
        Created subscription
    """
    subscription = Subscription(
        user_id=user_id,
        plan_type=plan_type.value,
        is_active=True,
        current_period_start=datetime.utcnow(),
    )
    
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    
    return subscription
