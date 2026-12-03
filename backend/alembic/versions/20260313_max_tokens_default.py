"""Update ai_configs.max_tokens default from 1000 to 4000

Revision ID: 20260313_max_tokens_default
Revises: 20260307_llm_temperature_default
Create Date: 2026-03-13

Rationale: The previous default of 1000 was too low for thinking models (e.g.
gemini-3-flash-preview), which consume max_output_tokens for both internal
reasoning and visible text. With 1000 tokens and ~900 consumed by thinking,
only ~100 tokens remained for the actual response, causing mid-sentence
truncation. The new default of 4000 (split: 2000 thinking + 2000 visible)
gives thinking models enough room to produce complete responses.
"""

from alembic import op


revision = '20260313_max_tokens_default'
down_revision = '20260307_llm_temperature_default'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('ai_configs', 'max_tokens', server_default='4000')
    op.execute(
        "UPDATE ai_configs SET max_tokens = 4000 WHERE max_tokens = 1000 OR max_tokens IS NULL"
    )


def downgrade() -> None:
    op.alter_column('ai_configs', 'max_tokens', server_default='1000')
    op.execute(
        "UPDATE ai_configs SET max_tokens = 1000 WHERE max_tokens = 4000"
    )
