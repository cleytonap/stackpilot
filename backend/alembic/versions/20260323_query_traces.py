"""Create query_traces table for full interaction audit

Revision ID: 20260323_query_traces
Revises: 20260318_user_feedbacks
Create Date: 2026-03-23

One row per user query — captures the complete flow:
user question → tool calls (with API responses) → LLM response.
Enables admins to debug hallucinations and track system behaviour.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '20260323_query_traces'
down_revision = '20260318_user_feedbacks'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'query_traces',

        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),

        # Identity
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=True),
        sa.Column('contact_id', sa.Integer(), sa.ForeignKey('contacts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('channel_id', sa.Integer(), sa.ForeignKey('channels.id', ondelete='SET NULL'), nullable=True),
        sa.Column('conversation_id', sa.Integer(), sa.ForeignKey('conversations.id', ondelete='SET NULL'), nullable=True),

        # Query & response
        sa.Column('user_query', sa.Text(), nullable=False),
        sa.Column('trace', postgresql.JSONB(), nullable=False),
        sa.Column('response_content', sa.Text(), nullable=False),

        # LLM metadata
        sa.Column('model', sa.String(100), nullable=True),
        sa.Column('llm_provider', sa.String(50), nullable=True),
        sa.Column('input_tokens', sa.Integer(), server_default='0'),
        sa.Column('output_tokens', sa.Integer(), server_default='0'),
        sa.Column('total_cost_usd', sa.Float(), server_default='0.0'),
        sa.Column('execution_time_ms', sa.Integer(), server_default='0'),
        sa.Column('rounds_executed', sa.Integer(), server_default='0'),
        sa.Column('llm_calls_count', sa.Integer(), server_default='0'),
        sa.Column('terminated_reason', sa.String(50), server_default='natural'),

        # Tool summary
        sa.Column('tool_calls_made', postgresql.JSONB(), server_default='[]'),
        sa.Column('providers_used', postgresql.JSONB(), server_default='[]'),

        # Verification
        sa.Column('confidence_score', sa.Float(), server_default='1.0'),
        sa.Column('has_unverified_data', sa.Boolean(), server_default='false'),
        sa.Column('provenance_summary', postgresql.JSONB(), nullable=True),

        # Status
        sa.Column('is_failed', sa.Boolean(), server_default='false'),
        sa.Column('is_owner_channel', sa.Boolean(), server_default='false'),

        # Message links
        sa.Column('inbound_message_id', sa.Integer(), sa.ForeignKey('conversation_messages.id', ondelete='SET NULL'), nullable=True),
        sa.Column('outbound_message_id', sa.Integer(), sa.ForeignKey('conversation_messages.id', ondelete='SET NULL'), nullable=True),

        # Provider metadata
        sa.Column('provider_metadata', postgresql.JSONB(), nullable=True),

        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Indexes for common query patterns
    op.create_index('ix_query_traces_id', 'query_traces', ['id'])
    op.create_index('ix_query_traces_created_at', 'query_traces', ['created_at'])
    op.create_index('ix_query_traces_user_date', 'query_traces', ['user_id', 'created_at'])
    op.create_index('ix_query_traces_conversation', 'query_traces', ['conversation_id', 'created_at'])
    op.create_index('ix_query_traces_channel', 'query_traces', ['channel_id', 'created_at'])
    op.create_index('ix_query_traces_failed', 'query_traces', ['is_failed', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_query_traces_failed', table_name='query_traces')
    op.drop_index('ix_query_traces_channel', table_name='query_traces')
    op.drop_index('ix_query_traces_conversation', table_name='query_traces')
    op.drop_index('ix_query_traces_user_date', table_name='query_traces')
    op.drop_index('ix_query_traces_created_at', table_name='query_traces')
    op.drop_index('ix_query_traces_id', table_name='query_traces')
    op.drop_table('query_traces')
