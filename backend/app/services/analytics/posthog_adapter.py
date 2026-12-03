"""PostHog adapter — concrete implementation of AnalyticsPort."""

import logging
from typing import Any, Dict, Optional

from posthog import Posthog

logger = logging.getLogger(__name__)


class PostHogAdapter:
    """Sends events to PostHog Cloud (or self-hosted instance)."""

    def __init__(self, api_key: str, host: str = "https://us.i.posthog.com"):
        self._client = Posthog(api_key, host=host)
        logger.info("[Analytics/PostHog] Initialized (host=%s)", host)

    def track(
        self,
        event: str,
        *,
        user_id: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        try:
            distinct_id = user_id or "anonymous"
            self._client.capture(distinct_id, event, properties=properties or {})
        except Exception as e:
            logger.error("[Analytics/PostHog] track() failed: %s", e)

    def identify(
        self,
        user_id: str,
        *,
        traits: Optional[Dict[str, Any]] = None,
    ) -> None:
        try:
            self._client.identify(user_id, properties=traits or {})
        except Exception as e:
            logger.error("[Analytics/PostHog] identify() failed: %s", e)

    def shutdown(self) -> None:
        try:
            self._client.shutdown()
            logger.info("[Analytics/PostHog] Shutdown complete")
        except Exception as e:
            logger.error("[Analytics/PostHog] shutdown() failed: %s", e)
