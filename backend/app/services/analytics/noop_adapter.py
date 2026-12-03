"""No-op analytics adapter for dev/test environments."""

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class NoopAdapter:
    """Logs events at DEBUG level. Active when no analytics provider is configured."""

    def track(
        self,
        event: str,
        *,
        user_id: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        logger.debug("[Analytics/Noop] track(%s, user=%s, props=%s)", event, user_id, properties)

    def identify(
        self,
        user_id: str,
        *,
        traits: Optional[Dict[str, Any]] = None,
    ) -> None:
        logger.debug("[Analytics/Noop] identify(%s, traits=%s)", user_id, traits)

    def shutdown(self) -> None:
        pass
