"""Token cost tracking and quota enforcement schema changes

Revision ID: 20260224_token_cost_tracking
Revises: 20260220_connect_tokens
Create Date: 2026-02-24

Changes:
- workspaces: add timezone (VARCHAR 50, NOT NULL DEFAULT 'America/Sao_Paulo')
- usage_logs: make user_id nullable; add contact_id, channel_id (nullable FKs),
              provider_metadata (JSONB nullable)
- conversation_messages: add channel_id and partial unique index on
  (channel_id, provider_message_id) for idempotency safety-net
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers
revision = '20260224_token_cost_tracking'
down_revision = '20260220_connect_tokens'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- workspaces: timezone column ---
    op.add_column(
        'workspaces',
        sa.Column(
            'timezone',
            sa.String(50),
            nullable=False,
            server_default='America/Sao_Paulo',
        )
    )

    # --- usage_logs: make user_id nullable ---
    op.alter_column('usage_logs', 'user_id', nullable=True)

    # --- usage_logs: multi-channel attribution columns ---
    op.add_column(
        'usage_logs',
        sa.Column('contact_id', sa.Integer(), sa.ForeignKey('contacts.id', ondelete='SET NULL'), nullable=True)
    )
    op.add_column(
        'usage_logs',
        sa.Column('channel_id', sa.Integer(), sa.ForeignKey('channels.id', ondelete='SET NULL'), nullable=True)
    )
    op.add_column(
        'usage_logs',
        sa.Column('provider_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.create_index('ix_usage_logs_contact_date', 'usage_logs', ['contact_id', 'created_at'])
    op.create_index('ix_usage_logs_channel_date', 'usage_logs', ['channel_id', 'created_at'])

    # --- conversation_messages: add channel_id and composite unique index ---
    op.add_column(
        'conversation_messages',
        sa.Column('channel_id', sa.Integer(), nullable=True)
    )
    op.execute("""
        UPDATE conversation_messages cm
        SET channel_id = c.channel_id
        FROM conversations c
        WHERE cm.conversation_id = c.id
          AND cm.channel_id IS NULL
    """)
    op.alter_column('conversation_messages', 'channel_id', nullable=False)
    op.create_foreign_key(
        'fk_conversation_messages_channel_id',
        'conversation_messages',
        'channels',
        ['channel_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_index('ix_conversation_messages_channel_id', 'conversation_messages', ['channel_id'])

    # Prevents duplicates per channel; allows same provider_message_id across channels.
    # Partial (WHERE NOT NULL) because outbound messages have no provider_message_id.
    op.create_index(
        'uix_conv_msg_channel_provider_id',
        'conversation_messages',
        ['channel_id', 'provider_message_id'],
        unique=True,
        postgresql_where=sa.text('provider_message_id IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('uix_conv_msg_channel_provider_id', table_name='conversation_messages')
    op.drop_index('ix_conversation_messages_channel_id', table_name='conversation_messages')
    op.drop_constraint('fk_conversation_messages_channel_id', 'conversation_messages', type_='foreignkey')
    op.drop_column('conversation_messages', 'channel_id')
    op.drop_index('ix_usage_logs_channel_date', table_name='usage_logs')
    op.drop_index('ix_usage_logs_contact_date', table_name='usage_logs')
    op.drop_column('usage_logs', 'provider_metadata')
    op.drop_column('usage_logs', 'channel_id')
    op.drop_column('usage_logs', 'contact_id')
    op.alter_column('usage_logs', 'user_id', nullable=False)
    op.drop_column('workspaces', 'timezone')
