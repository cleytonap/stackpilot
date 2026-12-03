"""Add signup_source to contacts for funnel tracking

Revision ID: 20260318_funnel_tracking_fields
Revises: 20260313_max_tokens_default
Create Date: 2026-03-18

Tracks acquisition channel (site, instagram, linkedin, indicacao, direct)
parsed from the first WhatsApp message.
"""

import sqlalchemy as sa
from alembic import op


revision = '20260318_funnel_tracking_fields'
down_revision = '20260313_max_tokens_default'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('contacts', sa.Column('signup_source', sa.String(50), nullable=True))
    op.create_index('ix_contacts_signup_source', 'contacts', ['signup_source'])


def downgrade() -> None:
    op.drop_index('ix_contacts_signup_source', table_name='contacts')
    op.drop_column('contacts', 'signup_source')
