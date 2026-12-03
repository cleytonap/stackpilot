"""Add subscriptions table and user company fields

Revision ID: 010_subscriptions
Revises: 009_admin_usage
Create Date: 2025-12-12

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '010_subscriptions'
down_revision = '009_admin_usage'
branch_labels = None
depends_on = None


def upgrade():
    # Add new fields to users table
    op.add_column('users', sa.Column('email_verified', sa.Boolean(), nullable=True, default=False))
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('company_name', sa.String(200), nullable=True))
    op.add_column('users', sa.Column('company_cnpj', sa.String(18), nullable=True))
    op.add_column('users', sa.Column('company_size', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('business_area', sa.String(50), nullable=True))
    
    # Set default value for existing users
    op.execute("UPDATE users SET email_verified = false WHERE email_verified IS NULL")
    
    # Create subscriptions table
    op.create_table(
        'subscriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('plan_type', sa.String(20), nullable=False, default='free'),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('stripe_customer_id', sa.String(100), nullable=True),
        sa.Column('stripe_subscription_id', sa.String(100), nullable=True),
        sa.Column('current_period_start', sa.DateTime(), nullable=True),
        sa.Column('current_period_end', sa.DateTime(), nullable=True),
        sa.Column('queries_used_this_month', sa.Integer(), nullable=False, default=0),
        sa.Column('queries_used_today', sa.Integer(), nullable=False, default=0),
        sa.Column('last_query_date', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_subscriptions_id', 'subscriptions', ['id'])
    op.create_index('ix_subscriptions_user_id', 'subscriptions', ['user_id'], unique=True)
    op.create_index('ix_subscriptions_plan_type', 'subscriptions', ['plan_type'])
    
    # Create email_verifications table
    op.create_table(
        'email_verifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token', sa.String(100), nullable=False),
        sa.Column('is_used', sa.Boolean(), nullable=False, default=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_email_verifications_id', 'email_verifications', ['id'])
    op.create_index('ix_email_verifications_user_id', 'email_verifications', ['user_id'])
    op.create_index('ix_email_verifications_token', 'email_verifications', ['token'], unique=True)
    
    # Create FREE subscriptions for existing users
    op.execute("""
        INSERT INTO subscriptions (user_id, plan_type, is_active, queries_used_this_month, queries_used_today, created_at, updated_at)
        SELECT id, 'free', true, 0, 0, NOW(), NOW()
        FROM users
        WHERE id NOT IN (SELECT user_id FROM subscriptions)
    """)


def downgrade():
    # Drop tables
    op.drop_table('email_verifications')
    op.drop_table('subscriptions')
    
    # Remove columns from users
    op.drop_column('users', 'business_area')
    op.drop_column('users', 'company_size')
    op.drop_column('users', 'company_cnpj')
    op.drop_column('users', 'company_name')
    op.drop_column('users', 'email_verified_at')
    op.drop_column('users', 'email_verified')
