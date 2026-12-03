"""
BillingService — Orchestrates billing flows, provider-agnostic.

This service sits between the API endpoints and the BillingProvider
implementations.  It handles:

- Checkout creation (upgrade)
- Webhook processing (payment confirmed → plan change)
- Cancellation (scheduled for end of period)
- Downgrade (scheduled for end of period)
- Billing history
- Daily reconciliation (poll provider for missed webhooks)

The service never imports provider-specific code directly; instead it
obtains a ``BillingProvider`` via ``get_billing_provider()``.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.subscription import Subscription, PlanType, PLAN_LIMITS
from app.models.billing_event import BillingEvent
from app.models.workspace import Workspace, WorkspaceMember
from .billing_provider import BillingProvider, CheckoutResult, PaymentEvent

logger = logging.getLogger(__name__)

# Plans available for purchase right now
PURCHASABLE_PLANS = {PlanType.PRO}


# ---------------------------------------------------------------------------
# Provider factory
# ---------------------------------------------------------------------------

def get_billing_provider() -> BillingProvider:
    """Return the configured BillingProvider instance."""
    provider_name = settings.BILLING_PROVIDER.lower()

    if provider_name == "mercadopago":
        from .mercadopago_billing import MercadoPagoBilling
        return MercadoPagoBilling()

    # Future:
    # if provider_name == "stripe":
    #     from .stripe_billing import StripeBilling
    #     return StripeBilling()

    raise ValueError(f"Unknown BILLING_PROVIDER: {provider_name}")


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class BillingService:
    """Provider-agnostic billing orchestration."""

    def __init__(self, db: Session):
        self.db = db
        self.provider: BillingProvider = get_billing_provider()

    # ------------------------------------------------------------------
    # Checkout (upgrade)
    # ------------------------------------------------------------------

    async def create_checkout(
        self,
        workspace_id: int,
        target_plan: str,
    ) -> dict:
        """Generate an external payment link for upgrading a workspace.

        Returns dict with checkout_url, plan, price.
        """
        # Validate plan
        try:
            plan = PlanType(target_plan)
        except ValueError:
            raise ValueError(f"Plano inválido: {target_plan}")

        if plan == PlanType.FREE:
            raise ValueError("Não é possível fazer checkout para o plano Free.")

        if plan not in PURCHASABLE_PLANS:
            raise ValueError(
                f"O plano {target_plan.capitalize()} ainda não está disponível para compra. "
                f"Planos disponíveis: {', '.join(p.value.capitalize() for p in PURCHASABLE_PLANS)}"
            )

        limits = PLAN_LIMITS[plan]
        price = limits["price_brl"]

        if price <= 0:
            raise ValueError("Plano sem preço configurado.")

        # Get workspace
        workspace = self.db.query(Workspace).filter(Workspace.id == workspace_id).first()
        if not workspace:
            raise ValueError("Workspace não encontrado.")

        # Get current subscription
        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()

        current_plan = subscription.plan_type if subscription else PlanType.FREE.value

        if current_plan == target_plan:
            raise ValueError(f"Workspace já está no plano {target_plan}.")

        # Build URLs
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        if "localhost" in frontend_url:
            api_base = "http://localhost:8000"
        else:
            api_base = frontend_url.replace(":3000", ":8000") if ":3000" in frontend_url else frontend_url

        success_url = f"{frontend_url}/dashboard/billing?status=success&plan={target_plan}"
        failure_url = f"{frontend_url}/dashboard/billing?status=failure&plan={target_plan}"
        webhook_url = f"{api_base}/api/v1/billing/webhook/{self.provider.name}"

        # Create checkout via provider
        result: CheckoutResult = await self.provider.create_checkout(
            plan_type=target_plan,
            price_brl=float(price),
            workspace_id=workspace_id,
            workspace_name=workspace.name or workspace.slug,
            success_url=success_url,
            failure_url=failure_url,
            webhook_url=webhook_url,
        )

        # Log billing event
        event = BillingEvent(
            workspace_id=workspace_id,
            event_type="checkout_created",
            plan_from=current_plan,
            plan_to=target_plan,
            amount_brl=float(price),
            billing_provider=self.provider.name,
            external_payment_id=result.external_id,
            external_checkout_url=result.checkout_url,
            status="pending",
        )
        self.db.add(event)
        self.db.commit()

        logger.info(
            f"[BillingService] Checkout created: workspace={workspace_id}, "
            f"plan={current_plan}→{target_plan}, provider={self.provider.name}"
        )

        return {
            "checkout_url": result.checkout_url,
            "plan": target_plan,
            "price_brl": price,
            "provider": self.provider.name,
        }

    # ------------------------------------------------------------------
    # Webhook processing
    # ------------------------------------------------------------------

    async def process_webhook(self, provider_name: str, payload: dict, headers: dict) -> dict:
        """Process incoming webhook from a billing provider.

        If payment is approved, upgrade the workspace plan.
        """
        if provider_name != self.provider.name:
            logger.warning(f"[BillingService] Provider mismatch: {provider_name} != {self.provider.name}")
            return {"status": "ignored", "reason": "provider_mismatch"}

        event: Optional[PaymentEvent] = await self.provider.handle_webhook(payload, headers)
        if event is None:
            return {"status": "ignored", "reason": "not_a_payment_event"}

        logger.info(
            f"[BillingService] Webhook event: status={event.status}, "
            f"payment={event.external_payment_id}, amount={event.amount}"
        )

        if event.status != "approved":
            # Log non-approved events
            self._log_webhook_event(event)
            return {"status": "received", "payment_status": event.status}

        # Payment approved — upgrade
        return self._apply_payment(event)

    def _apply_payment(self, event: PaymentEvent) -> dict:
        """Apply an approved payment: find workspace, upgrade plan."""
        external_ref = event.raw.get("external_reference", "")
        try:
            ref_data = json.loads(external_ref)
            workspace_id = ref_data.get("workspace_id")
            target_plan = ref_data.get("plan")
        except (json.JSONDecodeError, TypeError):
            workspace_id = None
            target_plan = None

        if not workspace_id or not target_plan:
            logger.error(f"[BillingService] Cannot extract workspace/plan from external_reference: {external_ref}")
            return {"status": "error", "reason": "invalid_external_reference"}

        # Check for duplicate processing
        existing = self.db.query(BillingEvent).filter(
            BillingEvent.external_payment_id == event.external_payment_id,
            BillingEvent.event_type == "payment_confirmed",
            BillingEvent.status == "confirmed",
        ).first()
        if existing:
            logger.info(f"[BillingService] Payment {event.external_payment_id} already processed")
            return {"status": "already_processed"}

        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()

        old_plan = subscription.plan_type if subscription else PlanType.FREE.value

        if not subscription:
            subscription = Subscription(
                workspace_id=workspace_id,
                plan_type=target_plan,
                is_active=True,
                billing_provider=self.provider.name,
                billing_subscription_id=event.external_payment_id,
                current_period_start=datetime.utcnow(),
                current_period_end=datetime.utcnow() + timedelta(days=30),
            )
            self.db.add(subscription)
        else:
            subscription.plan_type = target_plan
            subscription.is_active = True
            subscription.billing_provider = self.provider.name
            subscription.billing_subscription_id = event.external_payment_id
            subscription.current_period_start = datetime.utcnow()
            subscription.current_period_end = datetime.utcnow() + timedelta(days=30)
            # Clear any scheduled changes (user re-upgraded)
            subscription.scheduled_plan_change = None
            subscription.scheduled_change_date = None

        # Log billing event
        billing_event = BillingEvent(
            workspace_id=workspace_id,
            event_type="payment_confirmed",
            plan_from=old_plan,
            plan_to=target_plan,
            amount_brl=event.amount,
            billing_provider=self.provider.name,
            external_payment_id=event.external_payment_id,
            status="confirmed",
        )
        self.db.add(billing_event)
        self.db.commit()

        logger.info(f"[BillingService] ✅ Workspace {workspace_id} upgraded to {target_plan}")
        return {"status": "upgraded", "workspace_id": workspace_id, "plan": target_plan}

    def _log_webhook_event(self, event: PaymentEvent):
        """Log a non-approved webhook event."""
        external_ref = event.raw.get("external_reference", "")
        try:
            ref_data = json.loads(external_ref)
            workspace_id = ref_data.get("workspace_id")
        except (json.JSONDecodeError, TypeError):
            workspace_id = None

        if workspace_id:
            be = BillingEvent(
                workspace_id=workspace_id,
                event_type="payment_failed" if event.status == "rejected" else "payment_pending",
                external_payment_id=event.external_payment_id,
                amount_brl=event.amount,
                billing_provider=event.provider,
                status=event.status,
            )
            self.db.add(be)
            self.db.commit()

    # ------------------------------------------------------------------
    # Cancel (scheduled for end of period)
    # ------------------------------------------------------------------

    async def cancel_subscription(self, workspace_id: int) -> dict:
        """Schedule cancellation — workspace goes back to Free at period end."""
        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()

        if not subscription:
            raise ValueError("Assinatura não encontrada.")

        old_plan = subscription.plan_type
        if old_plan == PlanType.FREE.value:
            raise ValueError("Workspace já está no plano Free.")

        # Schedule for end of period (or immediately if no period end set)
        if subscription.current_period_end and subscription.current_period_end > datetime.utcnow():
            subscription.scheduled_plan_change = PlanType.FREE.value
            subscription.scheduled_change_date = subscription.current_period_end
            effective_date = subscription.current_period_end.isoformat()
            logger.info(
                f"[BillingService] Cancellation scheduled: workspace={workspace_id}, "
                f"at={effective_date}"
            )
        else:
            # No active period — cancel immediately
            subscription.plan_type = PlanType.FREE.value
            subscription.billing_subscription_id = None
            subscription.scheduled_plan_change = None
            subscription.scheduled_change_date = None
            effective_date = datetime.utcnow().isoformat()

        # Cancel on provider side (no-op in V1)
        if subscription.billing_subscription_id:
            await self.provider.cancel(subscription.billing_subscription_id)

        event = BillingEvent(
            workspace_id=workspace_id,
            event_type="cancellation",
            plan_from=old_plan,
            plan_to=PlanType.FREE.value,
            billing_provider=self.provider.name,
            status="scheduled" if subscription.scheduled_plan_change else "confirmed",
        )
        self.db.add(event)
        self.db.commit()

        return {
            "success": True,
            "previous_plan": old_plan,
            "current_plan": subscription.plan_type,
            "scheduled_change": subscription.scheduled_plan_change,
            "effective_date": effective_date,
        }

    # ------------------------------------------------------------------
    # Downgrade (scheduled for end of period)
    # ------------------------------------------------------------------

    async def downgrade(self, workspace_id: int, target_plan: str) -> dict:
        """Schedule a downgrade to a lower plan (at end of period)."""
        try:
            plan = PlanType(target_plan)
        except ValueError:
            raise ValueError(f"Plano inválido: {target_plan}")

        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()

        if not subscription:
            raise ValueError("Assinatura não encontrada.")

        old_plan = subscription.plan_type
        if not self._is_downgrade(old_plan, target_plan):
            raise ValueError(f"O plano {target_plan} não é um downgrade de {old_plan}.")

        # Schedule for end of period
        if subscription.current_period_end and subscription.current_period_end > datetime.utcnow():
            subscription.scheduled_plan_change = target_plan
            subscription.scheduled_change_date = subscription.current_period_end
            effective_date = subscription.current_period_end.isoformat()
        else:
            # No active period — apply immediately
            subscription.plan_type = target_plan
            subscription.scheduled_plan_change = None
            subscription.scheduled_change_date = None
            effective_date = datetime.utcnow().isoformat()

        event = BillingEvent(
            workspace_id=workspace_id,
            event_type="downgrade",
            plan_from=old_plan,
            plan_to=target_plan,
            billing_provider=self.provider.name,
            status="scheduled" if subscription.scheduled_plan_change else "confirmed",
        )
        self.db.add(event)
        self.db.commit()

        logger.info(f"[BillingService] Downgrade: workspace={workspace_id}, {old_plan}→{target_plan} (effective={effective_date})")

        return {
            "success": True,
            "previous_plan": old_plan,
            "current_plan": subscription.plan_type,
            "scheduled_change": subscription.scheduled_plan_change,
            "effective_date": effective_date,
        }

    # ------------------------------------------------------------------
    # Apply scheduled changes (called by daily cron / reconciliation)
    # ------------------------------------------------------------------

    def apply_scheduled_changes(self) -> List[dict]:
        """Apply all scheduled plan changes that are past due.

        Should be called daily (e.g., via admin endpoint or cron).
        """
        now = datetime.utcnow()
        due = (
            self.db.query(Subscription)
            .filter(
                Subscription.scheduled_plan_change.isnot(None),
                Subscription.scheduled_change_date <= now,
            )
            .all()
        )

        results = []
        for sub in due:
            old_plan = sub.plan_type
            new_plan = sub.scheduled_plan_change

            sub.plan_type = new_plan
            sub.scheduled_plan_change = None
            sub.scheduled_change_date = None

            event = BillingEvent(
                workspace_id=sub.workspace_id,
                event_type="scheduled_change_applied",
                plan_from=old_plan,
                plan_to=new_plan,
                status="confirmed",
            )
            self.db.add(event)

            results.append({
                "workspace_id": sub.workspace_id,
                "from": old_plan,
                "to": new_plan,
            })
            logger.info(f"[BillingService] Scheduled change applied: workspace={sub.workspace_id} {old_plan}→{new_plan}")

        if results:
            self.db.commit()

        return results

    # ------------------------------------------------------------------
    # Daily reconciliation — poll provider for missed webhooks
    # ------------------------------------------------------------------

    async def reconcile_pending_checkouts(self, hours_back: int = 48) -> List[dict]:
        """Check pending checkouts against provider to catch missed webhooks.

        Queries billing_events with status='pending' and event_type='checkout_created'
        from the last `hours_back` hours. For each, checks with the provider if
        the payment actually went through.
        """
        cutoff = datetime.utcnow() - timedelta(hours=hours_back)
        pending = (
            self.db.query(BillingEvent)
            .filter(
                BillingEvent.event_type == "checkout_created",
                BillingEvent.status == "pending",
                BillingEvent.created_at >= cutoff,
            )
            .all()
        )

        if not pending:
            return []

        results = []
        for checkout_event in pending:
            # Try to find the payment via the provider
            payment_event = await self._check_preference_payments(checkout_event)
            if payment_event and payment_event.status == "approved":
                # Payment found! Apply it
                result = self._apply_payment(payment_event)
                # Mark the checkout event as reconciled
                checkout_event.status = "reconciled"
                self.db.commit()
                results.append({
                    "checkout_id": checkout_event.id,
                    "workspace_id": checkout_event.workspace_id,
                    "plan": checkout_event.plan_to,
                    "result": result,
                })
                logger.info(
                    f"[BillingService] ✅ Reconciled: checkout={checkout_event.id}, "
                    f"workspace={checkout_event.workspace_id}"
                )
            elif payment_event and payment_event.status == "rejected":
                checkout_event.status = "failed"
                self.db.commit()

        return results

    async def _check_preference_payments(self, checkout_event: BillingEvent) -> Optional[PaymentEvent]:
        """Check if a specific checkout preference has been paid.

        For MercadoPago, we search payments by external_reference.
        """
        if not checkout_event.external_payment_id:
            return None

        # Use the provider to look up the payment by preference ID
        try:
            from .mercadopago_billing import MercadoPagoBilling
            if isinstance(self.provider, MercadoPagoBilling):
                return await self.provider.check_preference_payment(
                    preference_id=checkout_event.external_payment_id,
                    external_reference=json.dumps({
                        "workspace_id": checkout_event.workspace_id,
                        "plan": checkout_event.plan_to,
                    })
                )
        except Exception as e:
            logger.error(f"[BillingService] Reconciliation error: {e}")

        return None

    # ------------------------------------------------------------------
    # Get billing info
    # ------------------------------------------------------------------

    def get_billing_info(self, workspace_id: int) -> dict:
        """Get current billing info for a workspace."""
        subscription = self.db.query(Subscription).filter(
            Subscription.workspace_id == workspace_id
        ).first()

        plan_type = subscription.plan_type if subscription else PlanType.FREE.value
        limits = PLAN_LIMITS.get(PlanType(plan_type), PLAN_LIMITS[PlanType.FREE])

        # Usage
        usage = {}
        if subscription:
            usage = {
                "queries_today": subscription.queries_used_today,
                "queries_month": subscription.queries_used_this_month,
                "limit_daily": limits["queries_per_day"],
                "limit_monthly": limits["queries_per_month"],
            }

        # Available plans
        plan_order = [PlanType.FREE, PlanType.PRO, PlanType.BUSINESS, PlanType.ENTERPRISE]
        current_idx = next(
            (i for i, p in enumerate(plan_order) if p.value == plan_type), 0
        )

        available_plans = []
        for p in plan_order:
            p_limits = PLAN_LIMITS[p]
            p_idx = plan_order.index(p)
            available_plans.append({
                "plan_type": p.value,
                "name": p.value.capitalize(),
                "price_brl": p_limits["price_brl"],
                "queries_per_month": p_limits["queries_per_month"],
                "queries_per_day": p_limits["queries_per_day"],
                "integrations": p_limits["integrations"],
                "is_current": p.value == plan_type,
                "is_purchasable": p in PURCHASABLE_PLANS,
                "action": (
                    "current" if p.value == plan_type
                    else "upgrade" if p_idx > current_idx
                    else "downgrade" if p_idx < current_idx
                    else "current"
                ),
            })

        # Scheduled change info
        scheduled = None
        if subscription and subscription.scheduled_plan_change:
            scheduled = {
                "target_plan": subscription.scheduled_plan_change,
                "effective_date": subscription.scheduled_change_date.isoformat() if subscription.scheduled_change_date else None,
            }

        return {
            "current_plan": plan_type,
            "current_plan_name": plan_type.capitalize(),
            "price_brl": limits["price_brl"],
            "is_active": subscription.is_active if subscription else True,
            "billing_provider": subscription.billing_provider if subscription else None,
            "period_start": subscription.current_period_start.isoformat() if subscription and subscription.current_period_start else None,
            "period_end": subscription.current_period_end.isoformat() if subscription and subscription.current_period_end else None,
            "scheduled_change": scheduled,
            "usage": usage,
            "available_plans": available_plans,
        }

    def get_billing_history(self, workspace_id: int, limit: int = 20) -> List[dict]:
        """Get billing event history for a workspace."""
        events = (
            self.db.query(BillingEvent)
            .filter(BillingEvent.workspace_id == workspace_id)
            .order_by(BillingEvent.created_at.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "id": e.id,
                "event_type": e.event_type,
                "plan_from": e.plan_from,
                "plan_to": e.plan_to,
                "amount_brl": e.amount_brl,
                "billing_provider": e.billing_provider,
                "status": e.status,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ]

    # ------------------------------------------------------------------
    # Admin stats
    # ------------------------------------------------------------------

    def get_admin_billing_stats(self) -> dict:
        """Get billing stats for admin dashboard."""
        from sqlalchemy import func

        # Revenue
        total_revenue = self.db.query(
            func.sum(BillingEvent.amount_brl)
        ).filter(
            BillingEvent.event_type == "payment_confirmed",
            BillingEvent.status == "confirmed",
        ).scalar() or 0.0

        revenue_30d = self.db.query(
            func.sum(BillingEvent.amount_brl)
        ).filter(
            BillingEvent.event_type == "payment_confirmed",
            BillingEvent.status == "confirmed",
            BillingEvent.created_at >= datetime.utcnow() - timedelta(days=30),
        ).scalar() or 0.0

        # Plan distribution
        plan_counts = self.db.query(
            Subscription.plan_type,
            func.count(Subscription.id),
        ).filter(
            Subscription.is_active == True,
        ).group_by(Subscription.plan_type).all()

        plans = {p.value: 0 for p in PlanType}
        for plan_type, count in plan_counts:
            plans[plan_type] = count

        # Active paid subscriptions
        paid_active = self.db.query(func.count(Subscription.id)).filter(
            Subscription.is_active == True,
            Subscription.plan_type != PlanType.FREE.value,
        ).scalar() or 0

        # Pending cancellations
        pending_cancellations = self.db.query(func.count(Subscription.id)).filter(
            Subscription.scheduled_plan_change == PlanType.FREE.value,
        ).scalar() or 0

        # MRR (Monthly Recurring Revenue)
        mrr = 0.0
        for plan_type, count in plan_counts:
            if plan_type != PlanType.FREE.value:
                plan_price = PLAN_LIMITS.get(PlanType(plan_type), {}).get("price_brl", 0)
                mrr += plan_price * count

        # Recent events
        recent_events = (
            self.db.query(BillingEvent)
            .order_by(BillingEvent.created_at.desc())
            .limit(20)
            .all()
        )

        recent = []
        for e in recent_events:
            workspace = self.db.query(Workspace).filter(Workspace.id == e.workspace_id).first()
            recent.append({
                "id": e.id,
                "event_type": e.event_type,
                "plan_from": e.plan_from,
                "plan_to": e.plan_to,
                "amount_brl": e.amount_brl,
                "status": e.status,
                "workspace_name": workspace.name if workspace else f"#{e.workspace_id}",
                "created_at": e.created_at.isoformat() if e.created_at else None,
            })

        return {
            "revenue": {
                "total": float(total_revenue),
                "last_30_days": float(revenue_30d),
                "mrr": float(mrr),
            },
            "subscriptions": {
                "plans": plans,
                "paid_active": paid_active,
                "pending_cancellations": pending_cancellations,
            },
            "recent_events": recent,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _is_upgrade(self, current: str, target: str) -> bool:
        order = {PlanType.FREE.value: 0, PlanType.PRO.value: 1, PlanType.BUSINESS.value: 2, PlanType.ENTERPRISE.value: 3}
        return order.get(target, 0) > order.get(current, 0)

    def _is_downgrade(self, current: str, target: str) -> bool:
        order = {PlanType.FREE.value: 0, PlanType.PRO.value: 1, PlanType.BUSINESS.value: 2, PlanType.ENTERPRISE.value: 3}
        return order.get(target, 0) < order.get(current, 0)
