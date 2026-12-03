"""UserFeedback Model — stores satisfaction ratings and comments from users."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.db.base import Base


class UserFeedback(Base):
    """Feedback coletado proativamente pelo bot ou enviado pelo usuário."""

    __tablename__ = "user_feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    rating = Column(Integer, nullable=False)  # 1-5
    comment = Column(Text, nullable=True)
    trigger = Column(String(50), default="proactive")  # "proactive", "user_initiated"
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    contact = relationship("Contact")
    user = relationship("User")
