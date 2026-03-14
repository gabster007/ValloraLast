from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CursorPage(BaseModel):
    items: list[Any]
    next_cursor: str | None = None


class UserMeResponse(BaseModel):
    user_id: str
    tenant_id: str
    roles: list[str]
    email: str | None = None


class WalletCreateRequest(BaseModel):
    name: str
    base_currency: str = 'BRL'


class PositionCreateRequest(BaseModel):
    symbol: str
    quantity: float
    avg_cost: float
    bought_at: datetime | None = None


class PositionResponse(BaseModel):
    id: UUID
    symbol: str
    quantity: float
    avg_cost: float
    opened_at: datetime


class WalletResponse(BaseModel):
    id: UUID
    tenant_id: str
    owner_user_id: UUID
    name: str
    base_currency: str
    created_at: datetime
    positions: list[PositionResponse] = Field(default_factory=list)


class CompanyResponse(BaseModel):
    id: UUID
    market: str
    symbol_root: str
    cvm_code: str | None
    legal_name: str
    sector: str | None
    industry: str | None


class FinancialLineResponse(BaseModel):
    line_code: str
    line_name: str
    value: float
    currency: str


class DCFRequest(BaseModel):
    model_type: str
    current_cash_flow: float
    growth_rate: float
    terminal_growth: float
    discount_rate: float
    forecast_years: int
    net_debt: float = 0.0
    shares_outstanding: float = 1.0


class DCFResponse(BaseModel):
    valuation_model_version: str
    assumptions_hash: str
    calculated_at: str
    base: dict
    scenarios: dict
    sensitivity: list[dict]


class EnqueueResponse(BaseModel):
    job_id: str


class PricePoint(BaseModel):
    ts: datetime
    close: float


class PriceSeriesResponse(BaseModel):
    symbol: str
    period: str
    points: list[PricePoint]


class ValuationSummaryResponse(BaseModel):
    symbol: str
    company_name: str
    fiscal_year: int
    market_price: float | None
    dcf_value_per_share: float | None
    dcf_upside_percent: float | None
    graham_intrinsic_value: float | None
    graham_upside_percent: float | None
    ddm_intrinsic_value: float | None
    ddm_upside_percent: float | None
    eps: float | None
    net_income: float | None
    assumptions: dict[str, Any]
    valuation_basis: str = 'annual'
    valuation_source_period_end: str | None = None
    ttm_window_quarters: int | None = None


class PositionPerformanceResponse(BaseModel):
    symbol: str
    quantity: float
    avg_cost: float
    current_price: float | None
    invested_value: float
    market_value: float | None
    pnl_value: float | None
    pnl_percent: float | None


class WalletPerformanceResponse(BaseModel):
    wallet_id: UUID
    invested_total: float
    market_value_total: float
    pnl_total: float
    pnl_percent: float
    benchmark_symbol: str
    benchmark_return_percent: float | None
    portfolio_series: list[dict[str, float | str]]
    benchmark_series: list[dict[str, float | str]]
    cdi_series: list[dict[str, float | str]]
    asset_series: dict[str, list[dict[str, float | str]]]
    sector_series: dict[str, list[dict[str, float | str]]]
    correlation_matrix: dict[str, dict[str, float]]
    sector_correlation_matrix: dict[str, dict[str, float]]
    rebalance_suggestions: list[dict[str, float | str]]
    ticker_allocation: list[dict[str, float | str]]
    sector_allocation: list[dict[str, float | str]]
    max_drawdown_percent: float | None
    annualized_return_percent: float | None
    annualized_volatility_percent: float | None
    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    efficient_frontier: list[dict[str, float]]
    efficient_frontier_line: list[dict[str, float]] = Field(default_factory=list)
    optimal_portfolio: dict[str, float] | None = None
    positions: list[PositionPerformanceResponse]


class FinancialMatrixRowResponse(BaseModel):
    line_code: str
    line_name: str
    values_by_year: dict[str, float]


class FinancialMatrixResponse(BaseModel):
    symbol: str
    statement_type: str
    start_year: int
    end_year: int
    years: list[str]
    rows: list[FinancialMatrixRowResponse]


class WatchlistCreateRequest(BaseModel):
    name: str


class WatchlistSymbolRequest(BaseModel):
    symbol: str


class WatchlistResponse(BaseModel):
    id: str
    name: str
    symbols: list[str]
    created_at: str


class PeerComparisonRow(BaseModel):
    symbol: str
    company_name: str
    sector: str | None
    roe: float | None
    debt_to_equity: float | None
    ebit_margin: float | None
    dcf_upside_percent: float | None


class ScreenerRow(BaseModel):
    symbol: str
    company_name: str
    sector: str | None
    roe: float | None
    debt_to_equity: float | None
    ebit_margin: float | None
    dcf_upside_percent: float | None


class IndicatorsResponse(BaseModel):
    symbol: str
    fiscal_year: int
    period_type: str = 'annual'
    valuation_basis: str | None = None
    valuation_source_period_end: str | None = None
    ttm_window_quarters: int | None = None
    profitability: dict[str, float | None]
    growth: dict[str, float | None]
    leverage: dict[str, float | None]
    valuation: dict[str, float | None]


class TradingCompRow(BaseModel):
    symbol: str
    company_name: str
    market_price: float | None
    eps: float | None
    pe: float | None
    book_value_per_share: float | None
    pb: float | None
    roe: float | None
    ebit_margin: float | None


class CompetitionCreateRequest(BaseModel):
    name: str
    wallet_id: UUID


class CompetitionJoinRequest(BaseModel):
    code: str
    wallet_id: UUID


class CompetitionResponse(BaseModel):
    id: str
    name: str
    code: str
    owner_user_id: str
    participants: list[dict[str, str]]
    join_url: str
    qr_code_url: str
    created_at: str


class CompetitionPerformanceResponse(BaseModel):
    id: str
    name: str
    period: str
    series: list[dict[str, object]]
    leaderboard: list[dict[str, object]]
