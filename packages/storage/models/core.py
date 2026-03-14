import uuid
from datetime import datetime

from sqlalchemy import Date, DateTime, Enum, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from packages.domain.enums import StatementType, ValuationModel
from packages.storage.db import Base


class User(Base):
    __tablename__ = 'users'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    external_auth_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(String(32), default='user')
    status: Mapped[str] = mapped_column(String(32), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class Wallet(Base):
    __tablename__ = 'wallets'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id'))
    name: Mapped[str] = mapped_column(String(255))
    base_currency: Mapped[str] = mapped_column(String(8), default='BRL')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    positions = relationship('PortfolioPosition', back_populates='wallet', cascade='all, delete-orphan')


class PortfolioPosition(Base):
    __tablename__ = 'portfolio_positions'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    wallet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('wallets.id'), index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    quantity: Mapped[float] = mapped_column(Float)
    avg_cost: Mapped[float] = mapped_column(Float)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    wallet = relationship('Wallet', back_populates='positions')


class Company(Base):
    __tablename__ = 'companies'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    market: Mapped[str] = mapped_column(String(32), index=True)
    symbol_root: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    cvm_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    legal_name: Mapped[str] = mapped_column(String(255), index=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict)


class IngestionSnapshot(Base):
    __tablename__ = 'ingestion_snapshots'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(32), index=True)
    dataset: Mapped[str] = mapped_column(String(64), index=True)
    as_of_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    checksum: Mapped[str] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(String(32), default='pending')
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict)


class FinancialStatement(Base):
    __tablename__ = 'financial_statements'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    statement_type: Mapped[StatementType] = mapped_column(Enum(StatementType, name='statement_type'))
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    period_type: Mapped[str] = mapped_column(String(32), default='annual')
    period_end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    fiscal_period: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    line_code: Mapped[str] = mapped_column(String(64))
    line_name: Mapped[str] = mapped_column(Text)
    value: Mapped[float] = mapped_column(Numeric(22, 4))
    currency: Mapped[str] = mapped_column(String(8), default='BRL')
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class PriceDaily(Base):
    __tablename__ = 'prices_daily'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class Valuation(Base):
    __tablename__ = 'valuations'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    model_type: Mapped[ValuationModel] = mapped_column(Enum(ValuationModel, name='valuation_model'))
    valuation_model_version: Mapped[str] = mapped_column(String(32), default='v1')
    assumptions_hash: Mapped[str] = mapped_column(String(128), index=True)
    assumptions_json: Mapped[dict] = mapped_column(JSONB)
    output_json: Mapped[dict] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class AnalysisResult(Base):
    __tablename__ = 'analysis_results'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    analysis_type: Mapped[str] = mapped_column(String(64), index=True)
    subject_type: Mapped[str] = mapped_column(String(64), index=True)
    subject_id: Mapped[str] = mapped_column(String(128), index=True)
    payload_json: Mapped[dict] = mapped_column(JSONB)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FreCapitalSocial(Base):
    __tablename__ = 'fre_capital_social'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    data_referencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    tipo_capital: Mapped[str | None] = mapped_column(String(64), nullable=True)
    valor_capital: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    quantidade_acoes_ordinarias: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    quantidade_acoes_preferenciais: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    quantidade_total_acoes: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class FrePosicaoAcionaria(Base):
    __tablename__ = 'fre_posicao_acionaria'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    data_referencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    acionista: Mapped[str | None] = mapped_column(Text, nullable=True)
    cpf_cnpj_acionista: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    quantidade_total_acoes_circulacao: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    percentual_total_acoes_circulacao: Mapped[float | None] = mapped_column(Numeric(22, 8), nullable=True)
    acionista_controlador: Mapped[str | None] = mapped_column(String(8), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class FreDistribuicaoCapital(Base):
    __tablename__ = 'fre_distribuicao_capital'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    data_referencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    quantidade_acionistas_pf: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantidade_acionistas_pj: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantidade_acionistas_institucionais: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantidade_total_acoes_circulacao: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    percentual_total_acoes_circulacao: Mapped[float | None] = mapped_column(Numeric(22, 8), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class FreOutroValorMobiliario(Base):
    __tablename__ = 'fre_outro_valor_mobiliario'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    data_referencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    valor_mobiliario: Mapped[str | None] = mapped_column(String(128), nullable=True)
    identificacao_valor_mobiliario: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_emissao: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_vencimento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quantidade: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    valor: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    saldo_devedor: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


class FreParticipacaoSociedade(Base):
    __tablename__ = 'fre_participacao_sociedade'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('companies.id'), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    data_referencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    razao_social: Mapped[str | None] = mapped_column(Text, nullable=True)
    sociedade_cnpj: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    tipo_sociedade: Mapped[str | None] = mapped_column(String(64), nullable=True)
    participacao_emissor: Mapped[float | None] = mapped_column(Numeric(22, 8), nullable=True)
    valor_mercado: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    valor_contabil: Mapped[float | None] = mapped_column(Numeric(22, 4), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('ingestion_snapshots.id'), nullable=True
    )


Index('ix_financial_company_year_type', FinancialStatement.company_id, FinancialStatement.fiscal_year, FinancialStatement.statement_type)
Index('ix_prices_company_ts', PriceDaily.company_id, PriceDaily.ts)
Index('ix_valuations_unique', Valuation.tenant_id, Valuation.company_id, Valuation.assumptions_hash)
Index('ix_fre_capital_social_company_year', FreCapitalSocial.company_id, FreCapitalSocial.fiscal_year)
Index('ix_fre_posicao_acionaria_company_year', FrePosicaoAcionaria.company_id, FrePosicaoAcionaria.fiscal_year)
Index('ix_fre_distribuicao_capital_company_year', FreDistribuicaoCapital.company_id, FreDistribuicaoCapital.fiscal_year)
Index('ix_fre_outro_valor_mobiliario_company_year', FreOutroValorMobiliario.company_id, FreOutroValorMobiliario.fiscal_year)
Index('ix_fre_participacao_sociedade_company_year', FreParticipacaoSociedade.company_id, FreParticipacaoSociedade.fiscal_year)
