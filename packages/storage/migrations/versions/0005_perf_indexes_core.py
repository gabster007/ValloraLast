"""add missing performance indexes for core analytics paths

Revision ID: 0005_perf_indexes_core
Revises: 0004_period_fields_fs
Create Date: 2026-03-14
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_perf_indexes_core"
down_revision = "0004_period_fields_fs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    fs_indexes = {idx["name"] for idx in inspector.get_indexes("financial_statements")}
    pd_indexes = {idx["name"] for idx in inspector.get_indexes("prices_daily")}

    if "ix_financial_statements_company_stmt_year_period" not in fs_indexes:
        op.create_index(
            "ix_financial_statements_company_stmt_year_period",
            "financial_statements",
            ["company_id", "statement_type", "fiscal_year", "period_type"],
            unique=False,
        )
    if "ix_financial_statements_company_period_end" not in fs_indexes:
        op.create_index(
            "ix_financial_statements_company_period_end",
            "financial_statements",
            ["company_id", "statement_type", "period_type", "period_end_date"],
            unique=False,
        )
    if "ix_prices_company_ts" not in pd_indexes:
        op.create_index("ix_prices_company_ts", "prices_daily", ["company_id", "ts"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    fs_indexes = {idx["name"] for idx in inspector.get_indexes("financial_statements")}
    pd_indexes = {idx["name"] for idx in inspector.get_indexes("prices_daily")}

    if "ix_prices_company_ts" in pd_indexes:
        op.drop_index("ix_prices_company_ts", table_name="prices_daily")
    if "ix_financial_statements_company_period_end" in fs_indexes:
        op.drop_index("ix_financial_statements_company_period_end", table_name="financial_statements")
    if "ix_financial_statements_company_stmt_year_period" in fs_indexes:
        op.drop_index("ix_financial_statements_company_stmt_year_period", table_name="financial_statements")
