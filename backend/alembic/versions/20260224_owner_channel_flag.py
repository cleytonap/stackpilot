"""Add is_owner_channel flag to channels table

Revision ID: 20260224_owner_channel_flag
Revises: 20260220_connect_tokens
Create Date: 2026-02-24

Adds:
- channels.is_owner_channel: Boolean flag distinguishing the StackPilot owner
  bot (the platform's own WhatsApp number used for onboarding SME owners) from
  B2B customer service channels (workspace owner's bot for their end-customers).

Data migration: sets Channel ID 4 (the StackPilot Meta Cloud channel) to TRUE.
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '20260224_owner_channel_flag'
down_revision = '20260220_connect_tokens'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'channels',
        sa.Column('is_owner_channel', sa.Boolean(), server_default='false', nullable=False)
    )

    # Mark the StackPilot owner bot channel (ID 4) as the owner channel.
    # This is the Meta Cloud API number used to onboard SME owners.
    op.execute("UPDATE channels SET is_owner_channel = TRUE WHERE id = 4")


def downgrade() -> None:
    op.drop_column('channels', 'is_owner_channel')
