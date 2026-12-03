"""Merge owner_channel_flag and token_cost_tracking heads

Revision ID: 20260226_merge_heads
Revises: 20260224_owner_channel_flag, 20260224_token_cost_tracking
Create Date: 2026-02-26

"""

from alembic import op

revision = '20260226_merge_heads'
down_revision = ('20260224_owner_channel_flag', '20260224_token_cost_tracking')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
