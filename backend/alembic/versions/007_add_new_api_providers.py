"""Add new API providers to enum

Revision ID: 007_add_providers
Revises: 004_dashboards
Create Date: 2024-12-01

Adds new providers to APIProvider enum:
- pagseguro
- mercadopago
- google_calendar
- email
- slack
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '007_add_providers'
down_revision: Union[str, None] = '004_dashboards'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add new enum values to apiprovider enum type"""
    # PostgreSQL requires ALTER TYPE to add new enum values
    # The COMMIT is needed because ALTER TYPE cannot run inside a transaction
    
    # Add new enum values one by one
    op.execute("ALTER TYPE apiprovider ADD VALUE IF NOT EXISTS 'pagseguro'")
    op.execute("ALTER TYPE apiprovider ADD VALUE IF NOT EXISTS 'mercadopago'")
    op.execute("ALTER TYPE apiprovider ADD VALUE IF NOT EXISTS 'google_calendar'")
    op.execute("ALTER TYPE apiprovider ADD VALUE IF NOT EXISTS 'email'")
    op.execute("ALTER TYPE apiprovider ADD VALUE IF NOT EXISTS 'slack'")


def downgrade() -> None:
    """
    Note: PostgreSQL does not support removing values from an enum type.
    To properly downgrade, you would need to:
    1. Create a new enum type without the values
    2. Update all rows using the old values
    3. Replace the column with the new type
    4. Drop the old type
    
    For simplicity, this is left as a no-op.
    """
    pass
