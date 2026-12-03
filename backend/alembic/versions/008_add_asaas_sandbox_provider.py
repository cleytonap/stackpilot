"""Convert provider column from enum to varchar for flexibility

Revision ID: 008_asaas_sandbox
Revises: 007_add_providers
Create Date: 2024-12-01

Changes provider column from PostgreSQL enum to varchar(50).
This allows adding new providers without database migrations.
"""

from typing import Union
from alembic import op
import sqlalchemy as sa

# revision identifiers
revision: str = '008_asaas_sandbox'
down_revision: Union[str, None] = '007_add_providers'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Convert provider column from enum to varchar and normalize to lowercase"""
    # Check if provider column is still enum type
    connection = op.get_bind()
    result = connection.execute(sa.text(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'api_credentials' AND column_name = 'provider'"
    ))
    row = result.fetchone()
    
    # Only run migration if column is still enum
    if row and row[0] == 'USER-DEFINED':
        # Step 1: Add temporary varchar column
        op.add_column('api_credentials', sa.Column('provider_new', sa.String(50), nullable=True))
        
        # Step 2: Copy data from enum column to varchar (cast to text and lowercase)
        op.execute("UPDATE api_credentials SET provider_new = LOWER(provider::text)")
        
        # Step 3: Drop old enum column
        op.drop_column('api_credentials', 'provider')
        
        # Step 4: Rename new column to provider
        op.alter_column('api_credentials', 'provider_new', new_column_name='provider', nullable=False)
        
        # Step 5: Drop the enum type (cleanup)
        op.execute("DROP TYPE IF EXISTS apiprovider")


def downgrade() -> None:
    """
    Note: Downgrade would require recreating the enum type.
    For simplicity, this is a no-op.
    """
    pass
