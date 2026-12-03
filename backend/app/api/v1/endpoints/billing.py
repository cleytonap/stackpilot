"""
Billing Endpoints — Plan management, checkout, webhook, cancellation.

All endpoints are workspace-scoped (current workspace of the logged-in user).
The webhook endpoint is public (validated by provider signature).
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import get_current_active_user
from app.models.user import User
from app.models.workspace import WorkspaceMember, WorkspaceRole
from app.schemas.billing import (
    CheckoutRequest,
    CheckoutResponse,
    CancelRequest,
    DowngradeRequest,
    BillingInfoResponse,
    BillingUsage,
    BillingPlan,
)
from app.services.billing.billing_service import BillingService

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_workspace_id(user: User, db: Session) -> int:
    """Get workspace ID, requiring owner/admin role for billing actions."""
    if not user.current_workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Usuário não está associado a um workspace.",
        )
    return user.current_workspace_id


def _require_billing_permission(user: User, db: Session) -> int:
    """Require owner or admin role for billing mutations."""
    workspace_id = _get_workspace_id(user, db)

    membership = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user.id,
        WorkspaceMember.is_active == True,
    ).first()

    if not membership or membership.role not in (
        WorkspaceRole.OWNER.value,
        WorkspaceRole.ADMIN.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o dono ou admin do workspace pode gerenciar a assinatura.",
        )

    return workspace_id


# -----------------------------------------------------------------------
# GET /billing/current — billing info + plans + history
# -----------------------------------------------------------------------

@router.get("/current")
def get_billing_info(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get current billing info, available plans, and history."""
    workspace_id = _get_workspace_id(current_user, db)
    service = BillingService(db)

    info = service.get_billing_info(workspace_id)
    history = service.get_billing_history(workspace_id, limit=10)

    return {**info, "history": history}


# -----------------------------------------------------------------------
# POST /billing/checkout — create payment link for upgrade
# -----------------------------------------------------------------------

@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    body: CheckoutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a payment link for upgrading the workspace plan."""
    workspace_id = _require_billing_permission(current_user, db)
    service = BillingService(db)

    try:
        result = await service.create_checkout(
            workspace_id=workspace_id,
            target_plan=body.plan,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    return CheckoutResponse(**result)


# -----------------------------------------------------------------------
# POST /billing/webhook/{provider} — receive payment notifications
# -----------------------------------------------------------------------

@router.post("/webhook/{provider}")
async def billing_webhook(
    provider: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Receive payment webhook from billing provider (public endpoint)."""
    try:
        payload = await request.json()
    except Exception:
        # Some providers send form-encoded or query params
        payload = dict(request.query_params)

    headers = dict(request.headers)
    service = BillingService(db)

    try:
        result = await service.process_webhook(provider, payload, headers)
    except Exception as e:
        logger.error(f"[BillingWebhook] Error processing webhook: {e}", exc_info=True)
        # Return 200 to avoid retries from the provider
        return {"status": "error", "message": str(e)}

    return result


# -----------------------------------------------------------------------
# POST /billing/cancel — cancel subscription
# -----------------------------------------------------------------------

@router.post("/cancel")
async def cancel_subscription(
    body: CancelRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Cancel the current subscription. Workspace returns to Free plan."""
    if not body.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirme o cancelamento enviando { confirm: true }.",
        )

    workspace_id = _require_billing_permission(current_user, db)
    service = BillingService(db)

    try:
        result = await service.cancel_subscription(workspace_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    return result


# -----------------------------------------------------------------------
# POST /billing/downgrade — downgrade to a lower plan
# -----------------------------------------------------------------------

@router.post("/downgrade")
async def downgrade_plan(
    body: DowngradeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Downgrade workspace to a lower plan (immediate)."""
    workspace_id = _require_billing_permission(current_user, db)
    service = BillingService(db)

    try:
        result = await service.downgrade(workspace_id, body.plan)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    return result
