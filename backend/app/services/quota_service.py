"""
QuotaService — Atomic quota enforcement for workspace daily limits.

Design principles (from token_cost_design.md):
- Debit-First (Reserve): increment counter BEFORE calling AI; refund on failure.
- Atomic reserve: uses PostgreSQL SELECT FOR UPDATE to prevent TOCTOU races.
- O(1) fast rejection: Redis `limit_exceeded:{workspace_id}` flag checked first.
- Idempotency: Redis SET NX on `idempotent:{channel_id}:{msg_id}` (24h TTL).
- Timezone-aware reset: daily counter is reset based on workspace.timezone.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Tuple

import pytz
import redis.asyncio as aioredis
from sqlalchemy.orm import Session

from app.models.subscription import Subscription

logger = logging.getLogger(__name__)

# Redis key templates
_LIMIT_EXCEEDED_KEY = "limit_exceeded:{workspace_id}"
_IDEMPOTENT_KEY = "idempotent:{channel_id}:{msg_id}"
_shared_redis_client: Optional[aioredis.Redis] = None


class QuotaExceededError(Exception):
    """Raised when a workspace has exhausted its daily quota."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class QuotaService:
    """
    Service responsible for:
    1. Webhook idempotency checks (deduplication via Redis).
    2. Atomic quota reservation (debit-first) with PostgreSQL row locking.
    3. Quota refunds on AI processing failures.
    4. Timezone-aware daily counter resets.
    5. Building UX messages for quota-exceeded scenarios.
    """

    def __init__(self, db: Session, redis_client: aioredis.Redis):
        self.db = db
        self.redis = redis_client

    # ------------------------------------------------------------------
    # Idempotency
    # ------------------------------------------------------------------

    async def is_duplicate(self, channel_id: int, provider_message_id: str) -> bool:
        """
        Check idempotency for an inbound message.

        Uses Redis SET NX: if the key already exists the message was already
        processed (duplicate webhook); if it was just created, it is new.

        Args:
            channel_id: DB id of the channel (scopes dedup to the channel).
            provider_message_id: The provider's unique message ID.

        Returns:
            True if this is a duplicate (already processed), False if new.
        """
        key = _IDEMPOTENT_KEY.format(channel_id=channel_id, msg_id=provider_message_id)
        # SET NX: returns True if key was set (new), None/False if already existed
        result = await self.redis.set(key, "1", nx=True, ex=86400)  # 24h TTL
        return result is None  # None → key existed → duplicate

    # ------------------------------------------------------------------
    # Quota reserve / refund
    # ------------------------------------------------------------------

    async def check_limit_exceeded_cache(self, workspace_id: int) -> Tuple[bool, Optional[str]]:
        """
        Fast Redis-only check for exhausted quota flag.

        Returns:
            (True, message) if workspace is currently flagged as exhausted.
            (False, None) otherwise.
        """
        exceeded_key = _LIMIT_EXCEEDED_KEY.format(workspace_id=workspace_id)
        if await self.redis.get(exceeded_key):
            tz_str = self._get_workspace_timezone(workspace_id)
            msg = self._build_limit_message(workspace_id, tz_str)
            return True, msg
        return False, None

    async def try_reserve_quota(self, workspace_id: int) -> Tuple[bool, Optional[str]]:
        """
        Attempt to atomically reserve one quota unit (debit-first pattern).

        Flow:
          1. Fast path: check `limit_exceeded:{workspace_id}` flag in Redis.
          2. Slow path: SELECT FOR UPDATE on subscription row, check + increment.
          3. On limit reached: set Redis flag with TTL until workspace midnight.

        Returns:
            (True, None)           — quota reserved, caller may proceed.
            (False, user_message)  — quota exceeded, caller should return message.
        """
        # Fast path: O(1) Redis check
        exceeded_key = _LIMIT_EXCEEDED_KEY.format(workspace_id=workspace_id)
        is_exceeded, msg = await self.check_limit_exceeded_cache(workspace_id)
        if is_exceeded:
            return False, msg

        # Slow path: atomic DB reserve
        try:
            subscription = (
                self.db.query(Subscription)
                .with_for_update()
                .filter(Subscription.workspace_id == workspace_id)
                .first()
            )

            if not subscription:
                # No subscription record — no limit applied
                return True, None

            tz_str = self._get_workspace_timezone(workspace_id)

            # Reset daily counter if the workspace's local day has changed
            self._maybe_reset_daily_counter(subscription, tz_str)

            can, _ = subscription.can_make_query()
            if not can:
                # Set Redis fast-rejection flag until workspace midnight
                ttl = self._seconds_until_midnight(tz_str)
                await self.redis.set(exceeded_key, "1", ex=ttl)
                msg = self._build_limit_message(workspace_id, tz_str, subscription)
                self.db.rollback()
                return False, msg

            # Debit: increment and commit (releases row lock)
            subscription.queries_used_today += 1
            subscription.queries_used_this_month += 1
            subscription.last_query_date = datetime.utcnow()
            self.db.commit()
            return True, None

        except Exception as e:
            logger.error(f"[QuotaService] Error reserving quota for workspace {workspace_id}: {e}")
            self.db.rollback()
            # Fail-open: allow the request on unexpected DB errors
            return True, None

    async def refund_quota(self, workspace_id: int) -> None:
        """
        Refund a previously reserved quota unit (called on AI processing failure).

        Decrements both daily and monthly counters and clears the Redis
        limit_exceeded flag (we're back under limit after the refund).
        """
        try:
            subscription = (
                self.db.query(Subscription)
                .with_for_update()
                .filter(Subscription.workspace_id == workspace_id)
                .first()
            )
            if subscription:
                if subscription.queries_used_today > 0:
                    subscription.queries_used_today -= 1
                if subscription.queries_used_this_month > 0:
                    subscription.queries_used_this_month -= 1
                # Clear flag so the next request hits the DB check instead of
                # being fast-rejected by a now-stale Redis flag
                await self.redis.delete(
                    _LIMIT_EXCEEDED_KEY.format(workspace_id=workspace_id)
                )
                self.db.commit()
        except Exception as e:
            logger.error(f"[QuotaService] Failed to refund quota for workspace {workspace_id}: {e}")
            self.db.rollback()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_workspace_timezone(self, workspace_id: int) -> str:
        """Return the workspace's configured timezone (defaults to Sao Paulo)."""
        from app.models.workspace import Workspace
        workspace = (
            self.db.query(Workspace)
            .filter(Workspace.id == workspace_id)
            .first()
        )
        if workspace and getattr(workspace, "timezone", None):
            return workspace.timezone
        return "America/Sao_Paulo"

    def _maybe_reset_daily_counter(self, subscription: Subscription, tz_str: str) -> None:
        """
        Reset `queries_used_today` if the workspace's local date has advanced.

        This replaces the old `date.today()` (server-timezone) logic in
        `Subscription.increment_query_count()` with a timezone-aware check.
        """
        if not subscription.last_query_date:
            return  # Never queried → counter already at 0

        try:
            tz = pytz.timezone(tz_str)
            today_ws = datetime.now(tz).date()
            # last_query_date is stored as naive UTC — make it timezone-aware
            last_utc = subscription.last_query_date.replace(tzinfo=pytz.utc)
            last_ws = last_utc.astimezone(tz).date()
            if last_ws != today_ws:
                subscription.queries_used_today = 0
            if last_ws.month != today_ws.month or last_ws.year != today_ws.year:
                subscription.queries_used_this_month = 0
        except Exception as e:
            logger.warning(f"[QuotaService] Timezone reset failed ({tz_str}): {e}")

    def _seconds_until_midnight(self, tz_str: str) -> int:
        """Return seconds until 00:00 of the next day in the given timezone (min 60s)."""
        try:
            tz = pytz.timezone(tz_str)
            now = datetime.now(tz)
            tomorrow_midnight = (now + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            secs = int((tomorrow_midnight - now).total_seconds())
            return max(secs, 60)
        except Exception:
            return 86400  # Fallback: 24h

    def _build_limit_message(
        self,
        workspace_id: int,
        tz_str: str,
        subscription: Optional[Subscription] = None,
    ) -> str:
        """
        Build the user-facing WhatsApp message for quota exceeded.

        Includes dynamic reset time and optional fallback contact.
        """
        # Human-readable timezone label
        tz_labels = {
            "America/Sao_Paulo": "horário de Brasília",
            "America/Manaus": "horário de Manaus",
            "America/Belem": "horário de Belém",
            "America/New_York": "horário de Nova York",
            "America/Los_Angeles": "horário do Pacífico",
            "America/Chicago": "horário do Centro (EUA)",
            "Europe/London": "horário de Londres",
            "Europe/Lisbon": "horário de Lisboa",
            "UTC": "UTC",
        }
        tz_label = tz_labels.get(tz_str, tz_str)

        # Fallback contact from ai_config
        fallback_contact: Optional[str] = None
        try:
            from app.models.ai_config import AIConfig
            ai_config = (
                self.db.query(AIConfig)
                .filter(AIConfig.workspace_id == workspace_id)
                .first()
            )
            if ai_config:
                fallback_contact = ai_config.fallback_notify_whatsapp
        except Exception:
            pass

        msg = (
            "Você atingiu o limite de atendimentos de hoje pelo assistente virtual.\n\n"
            f"Seu limite será renovado amanhã às 00:00 ({tz_label}).\n"
            "Mais informações: https://www.stackpilot-ai.com/"
        )

        if fallback_contact:
            msg += f"\n\nPara casos urgentes, entre em contato: {fallback_contact}"

        return msg


def _create_redis_client() -> aioredis.Redis:
    """Create the shared Redis client used by quota enforcement."""
    from app.core.config import settings
    return aioredis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )


def get_shared_quota_redis() -> aioredis.Redis:
    """Get (or lazily create) the shared Redis client for quota service."""
    global _shared_redis_client
    if _shared_redis_client is None:
        _shared_redis_client = _create_redis_client()
    return _shared_redis_client


async def init_quota_redis() -> None:
    """Initialize shared quota Redis connection during app startup."""
    get_shared_quota_redis()


async def close_quota_redis() -> None:
    """Close shared quota Redis connection during app shutdown."""
    global _shared_redis_client
    if _shared_redis_client is not None:
        await _shared_redis_client.aclose()
        _shared_redis_client = None


def get_quota_service(db: Session, redis_client: Optional[aioredis.Redis] = None) -> QuotaService:
    """
    Factory that creates a QuotaService with the shared Redis connection.

    Uses lifecycle-managed shared connection when available.
    """
    return QuotaService(db=db, redis_client=redis_client or get_shared_quota_redis())
