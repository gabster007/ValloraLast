"""Initial schema for Vallora v1"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('external_auth_id', sa.String(length=128), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=32), nullable=False, server_default='user'),
        sa.Column('status', sa.String(length=32), nullable=False, server_default='active'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_users_tenant_id', 'users', ['tenant_id'])
    op.create_index('ix_users_external_auth_id', 'users', ['external_auth_id'], unique=True)

    op.create_table(
        'companies',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('market', sa.String(length=32), nullable=False),
        sa.Column('symbol_root', sa.String(length=32), nullable=False),
        sa.Column('cvm_code', sa.String(length=32), nullable=True),
        sa.Column('legal_name', sa.String(length=255), nullable=False),
        sa.Column('sector', sa.String(length=128), nullable=True),
        sa.Column('industry', sa.String(length=128), nullable=True),
        sa.Column('metadata_json', postgresql.JSONB, nullable=False),
    )
    op.create_index('ix_companies_symbol_root', 'companies', ['symbol_root'], unique=True)

    op.create_table(
        'wallets',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('owner_user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('base_currency', sa.String(length=8), nullable=False, server_default='BRL'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_wallets_tenant_id', 'wallets', ['tenant_id'])

    op.create_table(
        'portfolio_positions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('wallet_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('wallets.id'), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('avg_cost', sa.Float(), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        'ingestion_snapshots',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('dataset', sa.String(length=64), nullable=False),
        sa.Column('as_of_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('checksum', sa.String(length=128), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('row_count', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata_json', postgresql.JSONB, nullable=False),
    )

    statement_enum = postgresql.ENUM('BPA', 'BPP', 'DRE', 'DFC', name='statement_type', create_type=False)
    statement_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        'financial_statements',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('statement_type', statement_enum, nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('period_type', sa.String(length=32), nullable=False),
        sa.Column('line_code', sa.String(length=64), nullable=False),
        sa.Column('line_name', sa.Text(), nullable=False),
        sa.Column('value', sa.Numeric(22, 4), nullable=False),
        sa.Column('currency', sa.String(length=8), nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )

    op.create_table(
        'prices_daily',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('ts', sa.DateTime(timezone=True), nullable=False),
        sa.Column('open', sa.Float(), nullable=False),
        sa.Column('high', sa.Float(), nullable=False),
        sa.Column('low', sa.Float(), nullable=False),
        sa.Column('close', sa.Float(), nullable=False),
        sa.Column('volume', sa.Float(), nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )

    valuation_model_enum = postgresql.ENUM('dcf_fcff', 'dcf_fcfe', name='valuation_model', create_type=False)
    valuation_model_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        'valuations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('model_type', valuation_model_enum, nullable=False),
        sa.Column('valuation_model_version', sa.String(length=32), nullable=False),
        sa.Column('assumptions_hash', sa.String(length=128), nullable=False),
        sa.Column('assumptions_json', postgresql.JSONB, nullable=False),
        sa.Column('output_json', postgresql.JSONB, nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        'analysis_results',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('analysis_type', sa.String(length=64), nullable=False),
        sa.Column('subject_type', sa.String(length=64), nullable=False),
        sa.Column('subject_id', sa.String(length=128), nullable=False),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('computed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc
                WHERE proname = 'create_hypertable'
            ) THEN
                PERFORM create_hypertable('prices_daily', 'ts', if_not_exists => TRUE);
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table('analysis_results')
    op.drop_table('valuations')
    op.drop_table('prices_daily')
    op.drop_table('financial_statements')
    op.drop_table('ingestion_snapshots')
    op.drop_table('portfolio_positions')
    op.drop_table('wallets')
    op.drop_table('companies')
    op.drop_table('users')

    sa.Enum(name='valuation_model').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='statement_type').drop(op.get_bind(), checkfirst=True)
