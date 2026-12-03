"""Add user_feedbacks table

Revision ID: 20260318_user_feedbacks
Revises: 20260318_funnel_tracking_fields
Create Date: 2026-03-18
"""

import sqlalchemy as sa
from alembic import op


revision = '20260318_user_feedbacks'
down_revision = '20260318_funnel_tracking_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'user_feedbacks',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('contact_id', sa.Integer(), sa.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('trigger', sa.String(50), server_default='proactive'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table('user_feedbacks')
