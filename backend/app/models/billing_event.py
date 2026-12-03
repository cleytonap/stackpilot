"""
BillingEvent model — provider-agnostic audit log for billing events.

Every upgrade, downgrade, payment, and cancellation is captured here
so we can reconstruct the billing history regardless of provider.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.db.base import Base


class BillingEvent(Base):
    """
    Provider-agnostic billing event log.

    Captures every billing action so we can:
    - Show billing history in the UI
    - Audit payment flows
    - Reconcile with provider dashboards
    """

    __tablename__ = "billing_events"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # What happened
    event_type = Column(String(30), nullable=False, index=True)
    # Values: upgrade, downgrade, cancellation, payment_confirmed,
    #         payment_failed, checkout_created

    # Plan transition
    plan_from = Column(String(20), nullable=True)
    plan_to = Column(String(20), nullable=True)

    # Money
    amount_brl = Column(Float, nullable=True)

    # Provider info (desacoplado)
    billing_provider = Column(String(30), nullable=True)  # "mercadopago", "stripe"
    external_payment_id = Column(String(200), nullable=True)
    external_checkout_url = Column(Text, nullable=True)

    # Status
    status = Column(String(20), default="pending")  # pending, confirmed, failed, cancelled

    # Extra context (JSON)
    metadata_json = Column(Text, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace")

    def __repr__(self):
        return (
            f"<BillingEvent(id={self.id}, workspace={self.workspace_id}, "
            f"type={self.event_type}, plan={self.plan_from}→{self.plan_to})>"
        )
