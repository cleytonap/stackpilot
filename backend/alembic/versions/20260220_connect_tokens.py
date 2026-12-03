"""Add connect_tokens table for secure API key submission

Revision ID: 20260220_connect_tokens
Revises: 20260215_owner_wa
Create Date: 2026-02-20

Adds:
- connect_tokens: Temporary tokens for secure API key submission via web link
  during WhatsApp onboarding flow.
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '20260220_connect_tokens'
down_revision = '20260215_owner_wa'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'connect_tokens',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(50), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used', sa.Boolean(), server_default='false'),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index('ix_connect_tokens_user_id', 'connect_tokens', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_connect_tokens_user_id', table_name='connect_tokens')
    op.drop_table('connect_tokens')
