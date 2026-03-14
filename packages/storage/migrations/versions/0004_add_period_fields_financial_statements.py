"""add period granularity to financial statements

Revision ID: 0004_period_fields_fs
Revises: 0003_add_fre_tables
Create Date: 2026-03-14
"""

from alembic import op
import sqlalchemy as sa


revision = '0004_period_fields_fs'
down_revision = '0003_add_fre_tables'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("financial_statements")}
    indexes = {idx["name"] for idx in inspector.get_indexes("financial_statements")}

    if "period_end_date" not in columns:
        op.add_column("financial_statements", sa.Column("period_end_date", sa.DateTime(timezone=True), nullable=True))
    if "fiscal_period" not in columns:
        op.add_column("financial_statements", sa.Column("fiscal_period", sa.String(length=8), nullable=True))
    if "ix_financial_statements_period_end_date" not in indexes:
        op.create_index("ix_financial_statements_period_end_date", "financial_statements", ["period_end_date"], unique=False)
    if "ix_financial_statements_fiscal_period" not in indexes:
        op.create_index("ix_financial_statements_fiscal_period", "financial_statements", ["fiscal_period"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("financial_statements")}
    indexes = {idx["name"] for idx in inspector.get_indexes("financial_statements")}

    if "ix_financial_statements_fiscal_period" in indexes:
        op.drop_index("ix_financial_statements_fiscal_period", table_name="financial_statements")
    if "ix_financial_statements_period_end_date" in indexes:
        op.drop_index("ix_financial_statements_period_end_date", table_name="financial_statements")
    if "fiscal_period" in columns:
        op.drop_column("financial_statements", "fiscal_period")
    if "period_end_date" in columns:
        op.drop_column("financial_statements", "period_end_date")
