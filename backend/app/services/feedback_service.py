"""FeedbackService — saves feedback to DB, fires analytics event, notifies Slack."""

import logging
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user_feedback import UserFeedback
from app.services.analytics import get_analytics

logger = logging.getLogger(__name__)


class FeedbackService:
    """Handles user feedback: persists to DB, fires analytics, posts to Slack."""

    def __init__(self, db: Session):
        self.db = db

    async def record_feedback(
        self,
        contact_id: int,
        rating: int,
        comment: Optional[str] = None,
        user_id: Optional[int] = None,
        user_name: Optional[str] = None,
        trigger: str = "proactive",
    ) -> UserFeedback:
        """Save feedback and notify team."""
        feedback = UserFeedback(
            contact_id=contact_id,
            user_id=user_id,
            rating=rating,
            comment=comment,
            trigger=trigger,
        )
        self.db.add(feedback)
        self.db.flush()

        analytics_user_id = str(user_id) if user_id else str(contact_id)
        get_analytics().track(
            "feedback_received",
            user_id=analytics_user_id,
            properties={"rating": rating, "comment": comment, "trigger": trigger},
        )

        await self._notify_slack(analytics_user_id, rating, comment, user_name)

        return feedback

    @staticmethod
    async def _notify_slack(
        user_id: str,
        rating: int,
        comment: Optional[str],
        user_name: Optional[str] = None,
    ) -> None:
        webhook_url = settings.SLACK_FEEDBACK_WEBHOOK_URL
        if not webhook_url:
            return

        try:
            stars = "★" * rating + "☆" * (5 - rating)
            who = user_name or f"user {user_id}"
            text = f"*Novo feedback* de {who}\n{stars} ({rating}/5)"
            if comment:
                text += f"\n> {comment}"

            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(webhook_url, json={"text": text})
        except Exception as e:
            logger.error("[FeedbackService] Slack notify failed: %s", e)
