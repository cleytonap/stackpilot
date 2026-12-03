"""
MercadoPagoBilling — BillingProvider implementation for Mercado Pago.

Uses the Checkout Preferences API to generate external payment links.
Receives confirmation via IPN (Instant Payment Notification) webhooks.

Docs: https://www.mercadopago.com.br/developers/pt/reference/preferences
"""

import hashlib
import hmac
import httpx
import json
import logging
from typing import Optional

from app.core.config import settings
from .billing_provider import BillingProvider, CheckoutResult, PaymentEvent

logger = logging.getLogger(__name__)

MP_API = "https://api.mercadopago.com"


class MercadoPagoBilling(BillingProvider):
    """Mercado Pago billing via Checkout Preferences (external link)."""

    name = "mercadopago"

    @property
    def _access_token(self) -> str:
        return settings.BILLING_MERCADOPAGO_ACCESS_TOKEN

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
            "X-Idempotency-Key": "",  # set per request
        }

    # ------------------------------------------------------------------
    # create_checkout
    # ------------------------------------------------------------------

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
        """Create a MercadoPago Checkout Preference (payment link)."""

        import secrets
        idempotency = secrets.token_hex(16)

        body = {
            "items": [
                {
                    "title": f"StackPilot {plan_type.capitalize()} — Assinatura Mensal",
                    "description": f"Plano {plan_type.capitalize()} para {workspace_name}",
                    "quantity": 1,
                    "currency_id": "BRL",
                    "unit_price": price_brl,
                }
            ],
            "back_urls": {
                "success": success_url,
                "failure": failure_url,
                "pending": success_url,
            },
            "auto_return": "approved",
            "notification_url": webhook_url,
            "external_reference": json.dumps({
                "workspace_id": workspace_id,
                "plan": plan_type,
            }),
            "statement_descriptor": "STACKPILOT",
            "expires": True,
            "expiration_date_from": None,  # MP will set defaults
            "expiration_date_to": None,
        }

        # Remove None values
        body = {k: v for k, v in body.items() if v is not None}

        headers = {**self._headers, "X-Idempotency-Key": idempotency}

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{MP_API}/checkout/preferences",
                headers=headers,
                json=body,
            )
            logger.info(
                f"[MercadoPagoBilling] create_checkout ← status={resp.status_code} | "
                f"body={resp.text[:500]}"
            )
            resp.raise_for_status()
            data = resp.json()

        checkout_url = data.get("init_point", data.get("sandbox_init_point", ""))
        preference_id = data.get("id", "")

        return CheckoutResult(
            checkout_url=checkout_url,
            external_id=preference_id,
            provider=self.name,
        )

    # ------------------------------------------------------------------
    # handle_webhook
    # ------------------------------------------------------------------

    async def handle_webhook(self, payload: dict, headers: dict) -> Optional[PaymentEvent]:
        """Process MercadoPago IPN webhook.

        MP sends notifications with:
        - type: "payment" (interesting) or "merchant_order", "test", etc.
        - data.id: payment ID to look up
        """
        topic = payload.get("type") or payload.get("topic", "")
        data_id = (payload.get("data") or {}).get("id") or payload.get("data.id")

        if topic not in ("payment",):
            logger.info(f"[MercadoPagoBilling] Ignoring webhook topic={topic}")
            return None

        if not data_id:
            logger.warning("[MercadoPagoBilling] Webhook without data.id")
            return None

        # Fetch payment details from MP API
        payment_data = await self._get_payment(str(data_id))
        if not payment_data:
            return None

        status_map = {
            "approved": "approved",
            "authorized": "approved",
            "in_process": "pending",
            "in_mediation": "pending",
            "pending": "pending",
            "rejected": "rejected",
            "cancelled": "rejected",
            "refunded": "refunded",
            "charged_back": "refunded",
        }

        mp_status = payment_data.get("status", "")
        normalised_status = status_map.get(mp_status, "pending")

        return PaymentEvent(
            external_payment_id=str(data_id),
            status=normalised_status,
            amount=payment_data.get("transaction_amount"),
            provider=self.name,
            raw=payment_data,
        )

    async def _get_payment(self, payment_id: str) -> Optional[dict]:
        """Fetch payment details from MercadoPago API."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{MP_API}/v1/payments/{payment_id}",
                    headers=self._headers,
                )
                if resp.status_code != 200:
                    logger.error(
                        f"[MercadoPagoBilling] GET payment/{payment_id} "
                        f"← {resp.status_code}: {resp.text[:300]}"
                    )
                    return None
                return resp.json()
        except Exception as e:
            logger.error(f"[MercadoPagoBilling] Failed to fetch payment: {e}")
            return None

    # ------------------------------------------------------------------
    # cancel
    # ------------------------------------------------------------------

    async def cancel(self, billing_subscription_id: str) -> bool:
        """Cancel subscription.

        In V1 (no recurring), this is a no-op on the provider side —
        we just mark the subscription as cancelled in our DB.
        """
        logger.info(
            f"[MercadoPagoBilling] cancel called for {billing_subscription_id} "
            f"— no-op in V1 (no recurring subscriptions)"
        )
        return True

    # ------------------------------------------------------------------
    # Reconciliation — check if a preference was paid
    # ------------------------------------------------------------------

    async def check_preference_payment(
        self, preference_id: str, external_reference: str
    ) -> Optional[PaymentEvent]:
        """Search for payments related to a checkout preference.

        Used by daily reconciliation to catch missed webhooks.
        """
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                # Search payments by external_reference
                resp = await client.get(
                    f"{MP_API}/v1/payments/search",
                    headers=self._headers,
                    params={
                        "external_reference": external_reference,
                        "sort": "date_created",
                        "criteria": "desc",
                        "limit": 5,
                    },
                )
                if resp.status_code != 200:
                    logger.warning(
                        f"[MercadoPagoBilling] Payment search failed: {resp.status_code}"
                    )
                    return None

                data = resp.json()
                results = data.get("results", [])

                for payment in results:
                    if payment.get("status") == "approved":
                        return PaymentEvent(
                            external_payment_id=str(payment["id"]),
                            status="approved",
                            amount=payment.get("transaction_amount"),
                            provider=self.name,
                            raw=payment,
                        )
                    elif payment.get("status") in ("rejected", "cancelled"):
                        return PaymentEvent(
                            external_payment_id=str(payment["id"]),
                            status="rejected",
                            amount=payment.get("transaction_amount"),
                            provider=self.name,
                            raw=payment,
                        )

                return None

        except Exception as e:
            logger.error(f"[MercadoPagoBilling] Reconciliation search error: {e}")
            return None

