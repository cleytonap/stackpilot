"""Database Initialization"""
from sqlalchemy.orm import Session
from app.core.security import get_password_hash
from app.models.user import User


def init_db(db: Session) -> None:
    """
    Initialize database with test user
    
    Args:
        db: Database session
    """
    # Check if test user exists
    test_user = db.query(User).filter(User.email == "teste@stackpilot.com").first()
    
    if not test_user:
        # Create test user
        test_user = User(
            email="teste@stackpilot.com",
            hashed_password=get_password_hash("teste123"),
            full_name="Usuário Teste",
            is_active=True,
            is_superuser=False
        )
        db.add(test_user)
        db.commit()
        db.refresh(test_user)
        print(f"✅ Test user created: {test_user.email}")
    else:
        print(f"✅ Test user already exists: {test_user.email}")
