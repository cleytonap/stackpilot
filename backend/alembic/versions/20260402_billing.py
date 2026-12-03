"""billing_events_and_generic_fields

Rename Stripe-specific columns to provider-agnostic names
and create billing_events table for audit trail.

Revision ID: 20260402_billing
Revises: 20260323_query_traces
Create Date: 2026-04-02
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '20260402_billing'
down_revision = '20260323_query_traces'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Rename Stripe columns → generic in subscriptions
    with op.batch_alter_table('subscriptions') as batch_op:
        # Add new columns
        batch_op.add_column(sa.Column('billing_provider', sa.String(30), nullable=True))
        batch_op.add_column(sa.Column('billing_customer_id', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('billing_subscription_id', sa.String(100), nullable=True))
        # Scheduled plan changes (downgrade/cancel at end of period)
        batch_op.add_column(sa.Column('scheduled_plan_change', sa.String(20), nullable=True))
        batch_op.add_column(sa.Column('scheduled_change_date', sa.DateTime(), nullable=True))

    # Copy data from old columns (if any)
    op.execute("""
        UPDATE subscriptions
        SET billing_customer_id = stripe_customer_id,
            billing_subscription_id = stripe_subscription_id,
            billing_provider = CASE
                WHEN stripe_customer_id IS NOT NULL THEN 'stripe'
                ELSE NULL
            END
        WHERE stripe_customer_id IS NOT NULL
           OR stripe_subscription_id IS NOT NULL
    """)

    # Drop old columns
    with op.batch_alter_table('subscriptions') as batch_op:
        batch_op.drop_column('stripe_customer_id')
        batch_op.drop_column('stripe_subscription_id')

    # 2. Create billing_events table
    op.create_table(
        'billing_events',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('event_type', sa.String(30), nullable=False, index=True),
        sa.Column('plan_from', sa.String(20), nullable=True),
        sa.Column('plan_to', sa.String(20), nullable=True),
        sa.Column('amount_brl', sa.Float(), nullable=True),
        sa.Column('billing_provider', sa.String(30), nullable=True),
        sa.Column('external_payment_id', sa.String(200), nullable=True),
        sa.Column('external_checkout_url', sa.Text(), nullable=True),
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('metadata_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
    )


def downgrade() -> None:
    # Drop billing_events
    op.drop_table('billing_events')

    # Re-add Stripe columns
    with op.batch_alter_table('subscriptions') as batch_op:
        batch_op.add_column(sa.Column('stripe_customer_id', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('stripe_subscription_id', sa.String(100), nullable=True))

    # Copy data back
    op.execute("""
        UPDATE subscriptions
        SET stripe_customer_id = billing_customer_id,
            stripe_subscription_id = billing_subscription_id
        WHERE billing_provider = 'stripe'
    """)

    # Drop generic columns
    with op.batch_alter_table('subscriptions') as batch_op:
        batch_op.drop_column('billing_provider')
        batch_op.drop_column('billing_customer_id')
        batch_op.drop_column('billing_subscription_id')
        batch_op.drop_column('scheduled_plan_change')
        batch_op.drop_column('scheduled_change_date')
