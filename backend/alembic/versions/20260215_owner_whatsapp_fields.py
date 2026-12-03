"""Add WhatsApp fields to User and user_id to Contact

Revision ID: 20260215_owner_wa
Revises: 20260112_kb
Create Date: 2026-02-15

Adds:
- users.whatsapp_phone: Phone number for owner-facing WhatsApp bot
- users.whatsapp_verified: Whether the phone was verified
- users.whatsapp_verified_at: Timestamp of verification
- contacts.user_id: FK to users table for owner linking
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '20260215_owner_wa'
down_revision = '20260112_kb'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add WhatsApp fields to users table
    op.add_column('users', sa.Column('whatsapp_phone', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('whatsapp_verified', sa.Boolean(), server_default='false'))
    op.add_column('users', sa.Column('whatsapp_verified_at', sa.DateTime(), nullable=True))
    op.create_index('ix_users_whatsapp_phone', 'users', ['whatsapp_phone'], unique=True)

    # Add user_id to contacts table (owner linking)
    op.add_column('contacts', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_contacts_user_id',
        'contacts', 'users',
        ['user_id'], ['id'],
        ondelete='SET NULL'
    )
    op.create_index('ix_contacts_user_id', 'contacts', ['user_id'])


def downgrade() -> None:
    # Remove user_id from contacts
    op.drop_index('ix_contacts_user_id', table_name='contacts')
    op.drop_constraint('fk_contacts_user_id', 'contacts', type_='foreignkey')
    op.drop_column('contacts', 'user_id')

    # Remove WhatsApp fields from users
    op.drop_index('ix_users_whatsapp_phone', table_name='users')
    op.drop_column('users', 'whatsapp_verified_at')
    op.drop_column('users', 'whatsapp_verified')
    op.drop_column('users', 'whatsapp_phone')
