"""Analytics Port — interface that all adapters must satisfy.

Product code targets this interface exclusively. Never import a
concrete adapter (PostHog, Mixpanel, …) outside the analytics package.
"""

from typing import Any, Dict, Optional, Protocol, runtime_checkable


@runtime_checkable
class AnalyticsPort(Protocol):
    """Port for product analytics (Ports & Adapters pattern)."""

    def track(
        self,
        event: str,
        *,
        user_id: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Fire a named event. Must never raise."""
        ...

    def identify(
        self,
        user_id: str,
        *,
        traits: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Associate traits with a user. Must never raise."""
        ...

    def shutdown(self) -> None:
        """Flush pending events and release resources."""
        ...
