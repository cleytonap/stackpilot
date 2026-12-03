"""Update ai_configs.temperature default from 0.7 to 0.2

Revision ID: 20260307_llm_temperature_default
Revises: 20260226_merge_heads
Create Date: 2026-03-07

"""

from alembic import op

revision = '20260307_llm_temperature_default'
down_revision = '20260226_merge_heads'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('ai_configs', 'temperature', server_default='0.2')
    op.execute(
        "UPDATE ai_configs SET temperature = 0.2 WHERE temperature = 0.7 OR temperature IS NULL"
    )


def downgrade() -> None:
    op.alter_column('ai_configs', 'temperature', server_default='0.7')
    op.execute(
        "UPDATE ai_configs SET temperature = 0.7 WHERE temperature = 0.2"
    )
