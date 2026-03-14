"""add DVA to statement_type enum

Revision ID: 0002_add_dva_statement_type
Revises: 0001_initial_schema
Create Date: 2026-03-13
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = '0002_add_dva_statement_type'
down_revision = '0001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE statement_type ADD VALUE IF NOT EXISTS 'DVA'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely in-place.
    pass
