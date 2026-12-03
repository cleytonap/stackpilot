"""clear pending_action legacy data

Revision ID: 20260430_clear_pending_action
Revises: 20260402_billing
Create Date: 2026-04-30

Limpa qualquer JSON legado em conversation.pending_action antes do
ConfirmationService começar a escrever no novo formato.
Idempotente — seguro rodar múltiplas vezes.
"""
from alembic import op


revision = "20260430_clear_pending_action"
down_revision = "20260402_billing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE conversations SET pending_action = NULL WHERE pending_action IS NOT NULL")


def downgrade() -> None:
    pass  # irreversível por design — dados legados não precisam ser restaurados
