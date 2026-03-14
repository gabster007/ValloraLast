"""add FRE normalized tables

Revision ID: 0003_add_fre_tables
Revises: 0002_add_dva_statement_type
Create Date: 2026-03-13
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0003_add_fre_tables'
down_revision = '0002_add_dva_statement_type'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'fre_capital_social',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('data_referencia', sa.DateTime(timezone=True), nullable=True),
        sa.Column('document_id', sa.String(length=64), nullable=True),
        sa.Column('tipo_capital', sa.String(length=64), nullable=True),
        sa.Column('valor_capital', sa.Numeric(22, 4), nullable=True),
        sa.Column('quantidade_acoes_ordinarias', sa.Numeric(22, 4), nullable=True),
        sa.Column('quantidade_acoes_preferenciais', sa.Numeric(22, 4), nullable=True),
        sa.Column('quantidade_total_acoes', sa.Numeric(22, 4), nullable=True),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )
    op.create_index('ix_fre_capital_social_company_year', 'fre_capital_social', ['company_id', 'fiscal_year'])
    op.create_index('ix_fre_capital_social_document_id', 'fre_capital_social', ['document_id'])

    op.create_table(
        'fre_posicao_acionaria',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('data_referencia', sa.DateTime(timezone=True), nullable=True),
        sa.Column('document_id', sa.String(length=64), nullable=True),
        sa.Column('acionista', sa.Text(), nullable=True),
        sa.Column('cpf_cnpj_acionista', sa.String(length=32), nullable=True),
        sa.Column('quantidade_total_acoes_circulacao', sa.Numeric(22, 4), nullable=True),
        sa.Column('percentual_total_acoes_circulacao', sa.Numeric(22, 8), nullable=True),
        sa.Column('acionista_controlador', sa.String(length=8), nullable=True),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )
    op.create_index('ix_fre_posicao_acionaria_company_year', 'fre_posicao_acionaria', ['company_id', 'fiscal_year'])
    op.create_index('ix_fre_posicao_acionaria_document_id', 'fre_posicao_acionaria', ['document_id'])
    op.create_index('ix_fre_posicao_acionaria_cpf_cnpj', 'fre_posicao_acionaria', ['cpf_cnpj_acionista'])

    op.create_table(
        'fre_distribuicao_capital',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('data_referencia', sa.DateTime(timezone=True), nullable=True),
        sa.Column('document_id', sa.String(length=64), nullable=True),
        sa.Column('quantidade_acionistas_pf', sa.Integer(), nullable=True),
        sa.Column('quantidade_acionistas_pj', sa.Integer(), nullable=True),
        sa.Column('quantidade_acionistas_institucionais', sa.Integer(), nullable=True),
        sa.Column('quantidade_total_acoes_circulacao', sa.Numeric(22, 4), nullable=True),
        sa.Column('percentual_total_acoes_circulacao', sa.Numeric(22, 8), nullable=True),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )
    op.create_index('ix_fre_distribuicao_capital_company_year', 'fre_distribuicao_capital', ['company_id', 'fiscal_year'])
    op.create_index('ix_fre_distribuicao_capital_document_id', 'fre_distribuicao_capital', ['document_id'])

    op.create_table(
        'fre_outro_valor_mobiliario',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('data_referencia', sa.DateTime(timezone=True), nullable=True),
        sa.Column('document_id', sa.String(length=64), nullable=True),
        sa.Column('valor_mobiliario', sa.String(length=128), nullable=True),
        sa.Column('identificacao_valor_mobiliario', sa.Text(), nullable=True),
        sa.Column('data_emissao', sa.DateTime(timezone=True), nullable=True),
        sa.Column('data_vencimento', sa.DateTime(timezone=True), nullable=True),
        sa.Column('quantidade', sa.Numeric(22, 4), nullable=True),
        sa.Column('valor', sa.Numeric(22, 4), nullable=True),
        sa.Column('saldo_devedor', sa.Numeric(22, 4), nullable=True),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )
    op.create_index('ix_fre_outro_valor_mobiliario_company_year', 'fre_outro_valor_mobiliario', ['company_id', 'fiscal_year'])
    op.create_index('ix_fre_outro_valor_mobiliario_document_id', 'fre_outro_valor_mobiliario', ['document_id'])

    op.create_table(
        'fre_participacao_sociedade',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('data_referencia', sa.DateTime(timezone=True), nullable=True),
        sa.Column('document_id', sa.String(length=64), nullable=True),
        sa.Column('razao_social', sa.Text(), nullable=True),
        sa.Column('sociedade_cnpj', sa.String(length=32), nullable=True),
        sa.Column('tipo_sociedade', sa.String(length=64), nullable=True),
        sa.Column('participacao_emissor', sa.Numeric(22, 8), nullable=True),
        sa.Column('valor_mercado', sa.Numeric(22, 4), nullable=True),
        sa.Column('valor_contabil', sa.Numeric(22, 4), nullable=True),
        sa.Column('payload_json', postgresql.JSONB, nullable=False),
        sa.Column('source_snapshot_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion_snapshots.id'), nullable=True),
    )
    op.create_index('ix_fre_participacao_sociedade_company_year', 'fre_participacao_sociedade', ['company_id', 'fiscal_year'])
    op.create_index('ix_fre_participacao_sociedade_document_id', 'fre_participacao_sociedade', ['document_id'])
    op.create_index('ix_fre_participacao_sociedade_cnpj', 'fre_participacao_sociedade', ['sociedade_cnpj'])


def downgrade() -> None:
    op.drop_table('fre_participacao_sociedade')
    op.drop_table('fre_outro_valor_mobiliario')
    op.drop_table('fre_distribuicao_capital')
    op.drop_table('fre_posicao_acionaria')
    op.drop_table('fre_capital_social')
