"""Analytics abstraction layer — Ports & Adapters pattern.

Usage anywhere in product code::

    from app.services.analytics import get_analytics

    get_analytics().track("event_name", user_id="123", properties={"key": "val"})
    get_analytics().identify("123", traits={"email": "a@b.com"})

The concrete adapter (PostHog, Noop, …) is selected once at startup based
on configuration.  Product code never imports a concrete adapter directly.
"""

import logging
from typing import Optional

from app.services.analytics.protocol import AnalyticsPort
from app.services.analytics.noop_adapter import NoopAdapter

logger = logging.getLogger(__name__)

_instance: Optional[AnalyticsPort] = None


def init_analytics() -> AnalyticsPort:
    """Initialize the analytics singleton. Called once from app lifespan."""
    global _instance
    from app.core.config import settings

    api_key = settings.POSTHOG_API_KEY
    if api_key:
        from app.services.analytics.posthog_adapter import PostHogAdapter

        host = settings.POSTHOG_HOST
        _instance = PostHogAdapter(api_key=api_key, host=host)
    else:
        _instance = NoopAdapter()
        logger.info("[Analytics] No POSTHOG_API_KEY — using NoopAdapter")

    return _instance


def get_analytics() -> AnalyticsPort:
    """Get the analytics singleton. Lazily initializes if needed."""
    global _instance
    if _instance is None:
        return init_analytics()
    return _instance


def close_analytics() -> None:
    """Shutdown analytics. Called from app lifespan."""
    global _instance
    if _instance is not None:
        _instance.shutdown()
        _instance = None
