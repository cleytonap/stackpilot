"""
BillingProvider — Abstract interface for payment providers.

This is the core abstraction that decouples StackPilot from any specific
payment provider.  To add a new provider:

1. Create a class that implements ``BillingProvider``
2. Register it in ``get_billing_provider()``
3. Set ``BILLING_PROVIDER=<name>`` in .env

The rest of the system (BillingService, API endpoints, frontend) never
touches provider-specific code.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CheckoutResult:
    """Returned by create_checkout — contains the payment URL."""
    checkout_url: str
    external_id: str  # Provider-specific ID (preference ID, session ID, etc.)
    provider: str


@dataclass
class PaymentEvent:
    """Normalised payment event returned by handle_webhook."""
    external_payment_id: str
    status: str  # "approved", "pending", "rejected", "refunded"
    amount: Optional[float] = None
    provider: str = ""
    raw: dict = field(default_factory=dict)


class BillingProvider(ABC):
    """Abstract billing provider interface."""

    name: str = ""

    @abstractmethod
    async def create_checkout(
        self,
        *,
        plan_type: str,
        price_brl: float,
        workspace_id: int,
        workspace_name: str,
        success_url: str,
        failure_url: str,
        webhook_url: str,
    ) -> CheckoutResult:
        """Create an external checkout/payment link.

        Returns a ``CheckoutResult`` with the URL the user should be
        redirected to.
        """

    @abstractmethod
    async def handle_webhook(self, payload: dict, headers: dict) -> Optional[PaymentEvent]:
        """Process an incoming webhook from the provider.

        Returns a normalised ``PaymentEvent`` or ``None`` if the event
        is not payment-related (e.g. a test ping).
        """

    @abstractmethod
    async def cancel(self, billing_subscription_id: str) -> bool:
        """Cancel a subscription/recurring payment.  Returns True on success."""
