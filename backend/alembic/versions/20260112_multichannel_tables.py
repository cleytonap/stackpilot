"""Add multichannel tables for customer service platform

Revision ID: multichannel_001
Revises: 011_workspaces
Create Date: 2026-01-12

Creates tables for:
- channels: WhatsApp, Instagram, and other channel configurations
- contacts: External contacts that interact via channels
- conversations: Chat sessions with contacts
- conversation_messages: Individual messages in conversations
- ai_configs: AI assistant configuration per workspace
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = 'multichannel_001'
down_revision = '011_workspaces'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create channels table
    op.create_table(
        'channels',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('channel_type', sa.String(50), nullable=False),
        sa.Column('provider', sa.String(50), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('identifier', sa.String(100), nullable=True),
        sa.Column('encrypted_token', sa.Text(), nullable=False),
        sa.Column('webhook_secret', sa.String(255), nullable=True),
        sa.Column('provider_config', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(50), default='pending'),
        sa.Column('status_message', sa.String(500), nullable=True),
        sa.Column('last_health_check', sa.DateTime(), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('auto_reply_enabled', sa.Boolean(), default=True),
        sa.Column('operating_hours_enabled', sa.Boolean(), default=False),
        sa.Column('operating_hours', sa.JSON(), nullable=True),
        sa.Column('out_of_hours_message', sa.Text(), nullable=True),
        sa.Column('webhook_url', sa.String(500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_channels_id', 'channels', ['id'])
    op.create_index('ix_channels_workspace_id', 'channels', ['workspace_id'])
    
    # Create contacts table
    op.create_table(
        'contacts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('channel_type', sa.String(50), nullable=False),
        sa.Column('channel_identifier', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('profile_picture_url', sa.String(500), nullable=True),
        sa.Column('customer_mapping', sa.JSON(), nullable=True),
        sa.Column('collected_data', sa.JSON(), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=True),
        sa.Column('total_conversations', sa.Integer(), default=0),
        sa.Column('total_messages', sa.Integer(), default=0),
        sa.Column('first_contact_at', sa.DateTime(), nullable=True),
        sa.Column('last_contact_at', sa.DateTime(), nullable=True),
        sa.Column('language', sa.String(10), default='pt-BR'),
        sa.Column('timezone', sa.String(50), nullable=True),
        sa.Column('is_blocked', sa.Boolean(), default=False),
        sa.Column('blocked_reason', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_contacts_id', 'contacts', ['id'])
    op.create_index('ix_contacts_workspace_id', 'contacts', ['workspace_id'])
    op.create_index('ix_contacts_channel_identifier', 'contacts', ['channel_identifier'])
    
    # Create conversations table
    op.create_table(
        'conversations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('channel_id', sa.Integer(), nullable=False),
        sa.Column('contact_id', sa.Integer(), nullable=False),
        sa.Column('assigned_user_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(50), default='active'),
        sa.Column('priority', sa.String(50), default='normal'),
        sa.Column('message_count', sa.Integer(), default=0),
        sa.Column('ai_message_count', sa.Integer(), default=0),
        sa.Column('human_message_count', sa.Integer(), default=0),
        sa.Column('context_summary', sa.Text(), nullable=True),
        sa.Column('detected_intent', sa.String(100), nullable=True),
        sa.Column('detected_sentiment', sa.String(50), nullable=True),
        sa.Column('pending_action', sa.JSON(), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('first_response_time_seconds', sa.Integer(), nullable=True),
        sa.Column('resolution_time_seconds', sa.Integer(), nullable=True),
        sa.Column('csat_score', sa.Integer(), nullable=True),
        sa.Column('session_started_at', sa.DateTime(), nullable=True),
        sa.Column('session_expires_at', sa.DateTime(), nullable=True),
        sa.Column('is_session_active', sa.Boolean(), default=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('last_message_at', sa.DateTime(), nullable=True),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['channel_id'], ['channels.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['contact_id'], ['contacts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assigned_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_conversations_id', 'conversations', ['id'])
    op.create_index('ix_conversations_workspace_id', 'conversations', ['workspace_id'])
    op.create_index('ix_conversations_channel_id', 'conversations', ['channel_id'])
    op.create_index('ix_conversations_contact_id', 'conversations', ['contact_id'])
    op.create_index('ix_conversations_assigned_user_id', 'conversations', ['assigned_user_id'])
    
    # Create conversation_messages table
    op.create_table(
        'conversation_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('direction', sa.String(50), nullable=False),
        sa.Column('sender', sa.String(50), nullable=False),
        sa.Column('sender_user_id', sa.Integer(), nullable=True),
        sa.Column('content_type', sa.String(50), default='text'),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('media_url', sa.String(500), nullable=True),
        sa.Column('media_mime_type', sa.String(100), nullable=True),
        sa.Column('provider_message_id', sa.String(255), nullable=True),
        sa.Column('provider_status', sa.String(50), nullable=True),
        sa.Column('status', sa.String(50), default='pending'),
        sa.Column('status_updated_at', sa.DateTime(), nullable=True),
        sa.Column('error_message', sa.String(500), nullable=True),
        sa.Column('ai_metadata', sa.JSON(), nullable=True),
        sa.Column('action_executed', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sender_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_conversation_messages_id', 'conversation_messages', ['id'])
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'])
    
    # Create ai_configs table
    op.create_table(
        'ai_configs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('is_enabled', sa.Boolean(), default=True),
        sa.Column('assistant_name', sa.String(100), default='Assistente'),
        sa.Column('tone_of_voice', sa.String(50), default='cordial'),
        sa.Column('system_prompt', sa.Text(), nullable=True),
        sa.Column('business_info', sa.Text(), nullable=True),
        sa.Column('action_policies', sa.JSON(), nullable=True),
        sa.Column('limits', sa.JSON(), nullable=True),
        sa.Column('fallback_message', sa.Text(), nullable=True),
        sa.Column('fallback_notify_email', sa.String(255), nullable=True),
        sa.Column('fallback_notify_whatsapp', sa.String(20), nullable=True),
        sa.Column('handoff_keywords', sa.JSON(), nullable=True),
        sa.Column('handoff_message', sa.Text(), nullable=True),
        sa.Column('greeting_message', sa.Text(), nullable=True),
        sa.Column('out_of_hours_message', sa.Text(), nullable=True),
        sa.Column('preferred_model', sa.String(50), default='gpt-4'),
        sa.Column('temperature', sa.Float(), default=0.7),
        sa.Column('max_tokens', sa.Integer(), default=1000),
        sa.Column('language', sa.String(10), default='pt-BR'),
        sa.Column('total_conversations', sa.Integer(), default=0),
        sa.Column('total_messages_sent', sa.Integer(), default=0),
        sa.Column('total_actions_executed', sa.Integer(), default=0),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id')
    )
    op.create_index('ix_ai_configs_id', 'ai_configs', ['id'])
    op.create_index('ix_ai_configs_workspace_id', 'ai_configs', ['workspace_id'])


def downgrade() -> None:
    op.drop_table('conversation_messages')
    op.drop_table('conversations')
    op.drop_table('contacts')
    op.drop_table('channels')
    op.drop_table('ai_configs')
