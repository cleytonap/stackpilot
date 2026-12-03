"""Add admin role and usage logs tables

Revision ID: 009_admin_usage
Revises: 008_asaas_sandbox
Create Date: 2025-12-08

Creates:
- role column in users table
- usage_logs table for tracking API/LLM usage
- system_stats table for aggregated metrics
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '009_admin_usage'
down_revision: Union[str, None] = '008_asaas_sandbox'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add role column and create usage tracking tables"""
    
    # Check existing schema
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    columns = [col['name'] for col in inspector.get_columns('users')]
    tables = inspector.get_table_names()
    
    # Add role column to users table (if not exists)
    if 'role' not in columns:
        op.add_column('users', sa.Column('role', sa.String(20), nullable=True, server_default='user'))
    
    # Update existing superusers to have admin role
    op.execute("UPDATE users SET role = 'admin' WHERE is_superuser = true AND (role IS NULL OR role = 'user')")
    op.execute("UPDATE users SET role = 'user' WHERE role IS NULL")
    
    # Make role NOT NULL after setting defaults (only if nullable)
    try:
        op.alter_column('users', 'role', nullable=False)
    except Exception:
        pass  # Column might already be NOT NULL
    
    # Create usage_logs table (if not exists)
    if 'usage_logs' in tables:
        return  # Tables already exist, skip creation
    
    op.create_table(
        'usage_logs',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        
        # Usage type and details
        sa.Column('usage_type', sa.String(50), nullable=False, index=True),
        sa.Column('provider', sa.String(50), nullable=True),
        sa.Column('action', sa.String(100), nullable=True),
        
        # Token tracking
        sa.Column('input_tokens', sa.Integer(), default=0),
        sa.Column('output_tokens', sa.Integer(), default=0),
        sa.Column('total_tokens', sa.Integer(), default=0),
        
        # Cost tracking
        sa.Column('cost_usd', sa.Float(), default=0.0),
        
        # Request details
        sa.Column('model', sa.String(50), nullable=True),
        sa.Column('request_duration_ms', sa.Integer(), default=0),
        sa.Column('status', sa.String(20), default='success'),
        sa.Column('error_message', sa.Text(), nullable=True),
        
        # Extra data
        sa.Column('ip_address', sa.String(45), nullable=True),
        sa.Column('user_agent', sa.String(255), nullable=True),
        sa.Column('extra_data', sa.Text(), nullable=True),
        
        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), index=True),
    )
    
    # Create indexes for common queries
    op.create_index('ix_usage_logs_user_date', 'usage_logs', ['user_id', 'created_at'])
    op.create_index('ix_usage_logs_type_date', 'usage_logs', ['usage_type', 'created_at'])
    
    # Create system_stats table
    op.create_table(
        'system_stats',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('date', sa.DateTime(), nullable=False, unique=True, index=True),
        
        # User metrics
        sa.Column('total_users', sa.Integer(), default=0),
        sa.Column('active_users', sa.Integer(), default=0),
        sa.Column('new_users', sa.Integer(), default=0),
        
        # Usage metrics
        sa.Column('total_prompts', sa.Integer(), default=0),
        sa.Column('total_tokens', sa.Integer(), default=0),
        sa.Column('total_api_calls', sa.Integer(), default=0),
        
        # Cost metrics
        sa.Column('total_cost_usd', sa.Float(), default=0.0),
        
        # Provider breakdown (JSON)
        sa.Column('provider_usage', sa.Text(), nullable=True),
        
        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
    )


def downgrade() -> None:
    # Drop tables
    op.drop_table('system_stats')
    op.drop_index('ix_usage_logs_type_date', table_name='usage_logs')
    op.drop_index('ix_usage_logs_user_date', table_name='usage_logs')
    op.drop_table('usage_logs')
    
    # Remove role column
    op.drop_column('users', 'role')
