"""Authentication Endpoints"""
import httpx
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.db.session import get_db
from app.core.security import verify_password, get_password_hash, create_access_token
from app.core.deps import get_current_active_user
from app.core.config import settings
from app.models.user import User
from app.models.subscription import Subscription, PlanType
from app.schemas.auth import LoginRequest, Token
from app.schemas.user import UserCreate, UserResponse
from app.schemas.subscription import EmailVerificationRequest, EmailVerificationResponse, ResendVerificationRequest
from app.services.email_verification import EmailVerificationService
from app.services.workspace_service import create_default_workspace_for_user

logger = logging.getLogger(__name__)

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


async def verify_recaptcha(token: str) -> bool:
    """Verify reCAPTCHA token with Google"""
    if not token:
        return False
    
    secret_key = getattr(settings, 'RECAPTCHA_SECRET_KEY', None)
    if not secret_key:
        # Skip verification in development
        logger.warning("RECAPTCHA_SECRET_KEY not set, skipping verification")
        return True
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://www.google.com/recaptcha/api/siteverify",
                data={
                    "secret": secret_key,
                    "response": token
                }
            )
            result = response.json()
            return result.get("success", False)
    except Exception as e:
        logger.error(f"reCAPTCHA verification error: {e}")
        return False


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")  # Max 5 registrations per minute per IP
async def register(
    request: Request,
    user_in: UserCreate,
    db: Session = Depends(get_db)
):
    """
    Register a new user with email verification
    
    Args:
        user_in: User registration data
        db: Database session
        
    Returns:
        Created user
        
    Raises:
        HTTPException: If email already exists or captcha fails
    """
    # Verify reCAPTCHA
    if user_in.captcha_token:
        is_valid = await verify_recaptcha(user_in.captcha_token)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Captcha verification failed"
            )
    
    # Check if user exists
    existing_user = db.query(User).filter(User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Create new user with company info
    user = User(
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        company_name=user_in.company_name,
        company_cnpj=user_in.company_cnpj,
        company_size=user_in.company_size,
        business_area=user_in.business_area,
        is_active=True,
        is_superuser=False,
        email_verified=False,
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    # Create default workspace (includes FREE subscription)
    create_default_workspace_for_user(db, user)
    
    # Create email verification token and send email
    email_service = EmailVerificationService(db)
    token = email_service.create_verification_token(user)
    email_service.send_verification_email(user, token)
    
    logger.info(f"New user registered: {user.email}")
    
    return user


@router.post("/verify-email", response_model=EmailVerificationResponse)
@limiter.limit("10/minute")
def verify_email(
    request: Request,
    data: EmailVerificationRequest,
    db: Session = Depends(get_db)
):
    """
    Verify user email with token
    """
    email_service = EmailVerificationService(db)
    success, message, user = email_service.verify_email(data.token)
    
    return EmailVerificationResponse(success=success, message=message)


@router.post("/resend-verification", response_model=EmailVerificationResponse)
@limiter.limit("3/minute")
def resend_verification(
    request: Request,
    data: ResendVerificationRequest,
    db: Session = Depends(get_db)
):
    """
    Resend email verification
    """
    email_service = EmailVerificationService(db)
    success, message = email_service.resend_verification(data.email)
    
    return EmailVerificationResponse(success=success, message=message)


@router.post("/login", response_model=Token)
@limiter.limit("10/minute")  # Max 10 login attempts per minute per IP
def login(
    request: Request,
    credentials: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    Login and get access token
    
    Args:
        credentials: Login credentials
        db: Database session
        
    Returns:
        JWT access token
        
    Raises:
        HTTPException: If credentials are invalid
    """
    # Find user
    user = db.query(User).filter(User.email == credentials.email).first()
    
    # Verify user and password
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user"
        )
    
    # Create access token
    access_token = create_access_token(data={"sub": str(user.id)})
    
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def get_current_user_info(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current user information
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Current user data
    """
    return current_user


@router.post("/logout")
def logout():
    """
    Logout (client-side token removal)
    
    Note: With JWT, logout is handled client-side by removing the token.
    This endpoint exists for API completeness.
    
    Returns:
        Success message
    """
    return {"message": "Successfully logged out"}
