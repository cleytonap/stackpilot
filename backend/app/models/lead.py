"""Lead and Invite Models"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.db.base import Base
import secrets


class Lead(Base):
    """Lead model for waitlist signups"""
    
    __tablename__ = "leads"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    company = Column(String, nullable=True)
    status = Column(String, default="pending")  # pending, invited, converted
    source = Column(String, default="waitlist")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    invites = relationship("Invite", back_populates="lead", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Lead {self.email}>"


class Invite(Base):
    """Invite model for generating unique registration links"""
    
    __tablename__ = "invites"
    
    id = Column(Integer, primary_key=True, index=True)
    token = Column(String, unique=True, index=True, nullable=False)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True)
    email = Column(String, index=True, nullable=False)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    used_at = Column(DateTime, nullable=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Relationships
    lead = relationship("Lead", back_populates="invites")
    
    @staticmethod
    def generate_token():
        """Generate a secure unique token"""
        return secrets.token_urlsafe(32)
    
    def __repr__(self):
        return f"<Invite {self.token[:8]}... for {self.email}>"


class PasswordReset(Base):
    """Password reset token model"""
    
    __tablename__ = "password_resets"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String, unique=True, index=True, nullable=False)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    used_at = Column(DateTime, nullable=True)
    
    @staticmethod
    def generate_token():
        """Generate a secure unique token"""
        return secrets.token_urlsafe(32)
    
    def __repr__(self):
        return f"<PasswordReset for user {self.user_id}>"
