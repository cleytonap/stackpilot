"""Add workspaces for multi-user support

Revision ID: 011_workspaces
Revises: 010_subscriptions
Create Date: 2025-12-12

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '011_workspaces'
down_revision = '010_subscriptions'
branch_labels = None
depends_on = None


def upgrade():
    # Create workspaces table
    op.create_table(
        'workspaces',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('slug', sa.String(100), nullable=False),
        sa.Column('company_name', sa.String(200), nullable=True),
        sa.Column('company_cnpj', sa.String(18), nullable=True),
        sa.Column('company_size', sa.String(20), nullable=True),
        sa.Column('business_area', sa.String(50), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('settings', sa.Text(), nullable=True),
        sa.Column('invite_token', sa.String(64), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_workspaces_id', 'workspaces', ['id'])
    op.create_index('ix_workspaces_slug', 'workspaces', ['slug'], unique=True)
    op.create_index('ix_workspaces_invite_token', 'workspaces', ['invite_token'], unique=True)
    
    # Create workspace_members table
    op.create_table(
        'workspace_members',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(20), nullable=False, default='member'),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('invited_by', sa.Integer(), nullable=True),
        sa.Column('invited_at', sa.DateTime(), nullable=True),
        sa.Column('joined_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invited_by'], ['users.id'], ondelete='SET NULL'),
        sa.UniqueConstraint('workspace_id', 'user_id', name='uq_workspace_member'),
    )
    op.create_index('ix_workspace_members_id', 'workspace_members', ['id'])
    op.create_index('ix_workspace_members_workspace_id', 'workspace_members', ['workspace_id'])
    op.create_index('ix_workspace_members_user_id', 'workspace_members', ['user_id'])
    
    # Create workspace_invites table
    op.create_table(
        'workspace_invites',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('role', sa.String(20), nullable=False, default='member'),
        sa.Column('token', sa.String(100), nullable=False),
        sa.Column('is_used', sa.Boolean(), nullable=False, default=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('invited_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invited_by'], ['users.id'], ondelete='SET NULL'),
    )
    op.create_index('ix_workspace_invites_id', 'workspace_invites', ['id'])
    op.create_index('ix_workspace_invites_workspace_id', 'workspace_invites', ['workspace_id'])
    op.create_index('ix_workspace_invites_email', 'workspace_invites', ['email'])
    op.create_index('ix_workspace_invites_token', 'workspace_invites', ['token'], unique=True)
    
    # Add workspace_id to subscriptions (already has user_id from previous migration)
    op.add_column('subscriptions', sa.Column('workspace_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_subscriptions_workspace_id',
        'subscriptions', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_subscriptions_workspace_id', 'subscriptions', ['workspace_id'], unique=True)
    
    # Add workspace_id to api_credentials
    op.add_column('api_credentials', sa.Column('workspace_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_api_credentials_workspace_id',
        'api_credentials', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_api_credentials_workspace_id', 'api_credentials', ['workspace_id'])
    
    # Add current_workspace_id to users
    op.add_column('users', sa.Column('current_workspace_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_users_current_workspace_id',
        'users', 'workspaces',
        ['current_workspace_id'], ['id'],
        ondelete='SET NULL'
    )


def downgrade():
    # Remove foreign keys and columns
    op.drop_constraint('fk_users_current_workspace_id', 'users', type_='foreignkey')
    op.drop_column('users', 'current_workspace_id')
    
    op.drop_index('ix_api_credentials_workspace_id', 'api_credentials')
    op.drop_constraint('fk_api_credentials_workspace_id', 'api_credentials', type_='foreignkey')
    op.drop_column('api_credentials', 'workspace_id')
    
    op.drop_index('ix_subscriptions_workspace_id', 'subscriptions')
    op.drop_constraint('fk_subscriptions_workspace_id', 'subscriptions', type_='foreignkey')
    op.drop_column('subscriptions', 'workspace_id')
    
    # Drop tables
    op.drop_table('workspace_invites')
    op.drop_table('workspace_members')
    op.drop_table('workspaces')
