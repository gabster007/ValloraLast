import axios from 'axios';
import { clearBackendToken, getBackendToken } from '../lib/auth';

export const api = axios.create({
  baseURL: '/api/v1'
});

api.interceptors.request.use(async (config) => {
  const token = await getBackendToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error?.response?.status;
    const original = error?.config || {};
    if (status === 401 && !original._retry) {
      original._retry = true;
      clearBackendToken();
      const token = await getBackendToken();
      if (token) {
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${token}`;
        return api.request(original);
      }
    }
    return Promise.reject(error);
  }
);

export async function getCompany(symbol: string) {
  const { data } = await api.get(`/company/${symbol}`);
  return data;
}

export async function getAuthMe() {
  const { data } = await api.get('/auth/me');
  return data as { user_id: string; tenant_id: string; roles: string[]; email: string | null };
}

export async function getCompanyOverview(symbol: string) {
  const { data } = await api.get(`/company/${symbol}/overview`);
  return data as Record<string, unknown>;
}

export async function listCompanies(cursor?: string, limit = 100, q?: string, sector?: string, market?: string) {
  const { data } = await api.get('/company', { params: { cursor, limit, q, sector, market } });
  return data as { items: Array<Record<string, unknown>>; next_cursor: string | null };
}

export async function getFinancials(symbol: string, statementType: string, year: number, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/financials/${symbol}/${statementType}/${year}`, { params: { period_type: periodType } });
  return data;
}

export async function getFinancialYears(symbol: string, periodType?: 'annual' | 'quarterly') {
  const { data } = await api.get(`/financials/${symbol}/years`, { params: { period_type: periodType } });
  return data as Record<string, number[]>;
}

export async function getFinancialMatrix(
  symbol: string,
  statementType: string,
  startYear: number,
  endYear: number,
  periodType: 'annual' | 'quarterly' = 'annual',
) {
  const { data } = await api.get(`/financials/${symbol}/matrix/${statementType}`, {
    params: { start_year: startYear, end_year: endYear, period_type: periodType }
  });
  return data as {
    symbol: string;
    statement_type: string;
    years: string[];
    rows: Array<{ line_code: string; line_name: string; values_by_year: Record<string, number> }>;
  };
}

export async function downloadFinancialsExcel(
  symbol: string,
  params: { start_year: number; end_year: number; period_type?: 'annual' | 'quarterly'; statements: string; include_analysis?: boolean }
) {
  const response = await api.get(`/financials/${symbol}/export.xlsx`, {
    params,
    responseType: 'blob'
  });
  return response.data as Blob;
}

export async function getValuationSummary(symbol: string, year: number, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/valuation/${year}`, { params: { period_type: periodType } });
  return data;
}

export async function getFutureGrowth(symbol: string, year: number, lookbackYears = 8) {
  const { data } = await api.get(`/analysis/${symbol}/future-growth/${year}`, { params: { lookback_years: lookbackYears } });
  return data as Record<string, unknown>;
}

export async function getFinancialHealth(symbol: string, year: number, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/financial-health/${year}`, { params: { period_type: periodType } });
  return data as Record<string, unknown>;
}

export async function getDividendAnalysis(symbol: string, year: number, lookbackYears = 10, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/dividend/${year}`, { params: { lookback_years: lookbackYears, period_type: periodType } });
  return data as Record<string, unknown>;
}

export async function getManagement(symbol: string) {
  const { data } = await api.get(`/analysis/${symbol}/management`);
  return data as Record<string, unknown>;
}

export async function getOwnership(symbol: string) {
  const { data } = await api.get(`/analysis/${symbol}/ownership`);
  return data as Record<string, unknown>;
}

export async function getIndicators(symbol: string, year: number, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/indicators/${year}`, { params: { period_type: periodType } });
  return data as {
    symbol: string;
    fiscal_year: number;
    profitability: Record<string, number | null>;
    growth: Record<string, number | null>;
    leverage: Record<string, number | null>;
    valuation: Record<string, number | null>;
  };
}

export async function getTradingComps(symbol: string, year: number, limit = 8, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/trading-comps/${year}`, { params: { limit, period_type: periodType } });
  return data as Array<Record<string, number | string | null>>;
}

export async function getSectorAnalysis(symbol: string, year: number, limit = 12, periodType: 'annual' | 'quarterly' = 'annual') {
  const { data } = await api.get(`/analysis/${symbol}/sector-analysis/${year}`, { params: { limit, period_type: periodType } });
  return data as {
    symbol: string;
    company_name: string;
    sector: string | null;
    industry: string | null;
    fiscal_year: number;
    peer_count: number;
    categories: Array<{
      name: string;
      metrics: Array<{
        key: string;
        label: string;
        unit: 'percent' | 'ratio' | 'currency';
        company_value: number | null;
        sector_median: number | null;
        sector_mean?: number | null;
        sector_stddev?: number | null;
        z_score?: number | null;
      }>;
    }>;
    comps: Array<{
      symbol: string;
      company_name: string;
      sector: string | null;
      industry: string | null;
      metrics: Record<string, number | null>;
    }>;
  };
}

export async function getBetaMetrics(symbol: string, period: '1y' | '3y' | '5y' | '10y' = '1y') {
  const { data } = await api.get(`/analysis/${symbol}/beta`, { params: { period } });
  return data as {
    symbol: string;
    ticker: string;
    period: string;
    beta: number;
    correlation: number | null;
    vol_daily_percent: number | null;
    vol_annual_percent: number | null;
    sample_days: number;
    last_update: string;
  };
}

export async function getUniverseValuations(year: number, cursor?: string, limit = 30) {
  const { data } = await api.get(`/analysis/universe/valuations/${year}`, { params: { cursor, limit } });
  return data as { items: Array<Record<string, unknown>>; next_cursor: string | null };
}

export async function getPeers(symbol: string, year: number, limit = 10) {
  const { data } = await api.get(`/analysis/${symbol}/peers/${year}`, { params: { limit } });
  return data as Array<Record<string, unknown>>;
}

export async function runScreener(year: number, params: Record<string, number | string | undefined>) {
  const { data } = await api.get(`/analysis/screener/${year}`, { params });
  return data as { items: Array<Record<string, unknown>>; next_cursor: string | null };
}

export async function listWallets() {
  const { data } = await api.get('/portfolio/wallets');
  return data as { items: Array<Record<string, unknown>>; next_cursor: string | null };
}

export async function createWallet(payload: { name: string; base_currency: string }) {
  const { data } = await api.post('/portfolio/wallets', payload);
  return data;
}

export async function deleteWallet(walletId: string) {
  const { data } = await api.delete(`/portfolio/wallets/${walletId}`);
  return data;
}

export async function addPosition(walletId: string, payload: { symbol: string; quantity: number; avg_cost: number; bought_at?: string }) {
  const { data } = await api.post(`/portfolio/wallets/${walletId}/positions`, payload);
  return data;
}

export async function deletePosition(walletId: string, positionId: string) {
  const { data } = await api.delete(`/portfolio/wallets/${walletId}/positions/${positionId}`);
  return data;
}

export async function getWalletPerformance(walletId: string, period = '1y', benchmark = '^BVSP') {
  const { data } = await api.get(`/portfolio/wallets/${walletId}/performance`, { params: { period, benchmark } });
  return data as {
    wallet_id: string;
    invested_total: number;
    market_value_total: number;
    pnl_total: number;
    pnl_percent: number;
    benchmark_symbol: string;
    benchmark_return_percent: number | null;
    portfolio_series: Array<{ date: string; value: number; return_percent: number }>;
    benchmark_series: Array<{ date: string; value: number; return_percent: number }>;
    cdi_series: Array<{ date: string; value: number; return_percent: number }>;
    asset_series: Record<string, Array<{ date: string; value: number; return_percent: number }>>;
    sector_series: Record<string, Array<{ date: string; value: number; return_percent: number }>>;
    correlation_matrix: Record<string, Record<string, number>>;
    sector_correlation_matrix: Record<string, Record<string, number>>;
    rebalance_suggestions: Array<{
      symbol: string;
      current_weight_percent: number;
      target_weight_percent: number;
      delta_value: number;
      action: string;
    }>;
    ticker_allocation: Array<{ symbol: string; sector?: string; value: number; weight_percent: number }>;
    sector_allocation: Array<{ sector: string; value: number; weight_percent: number }>;
    max_drawdown_percent: number | null;
    annualized_return_percent: number | null;
    annualized_volatility_percent: number | null;
    sharpe_ratio: number | null;
    sortino_ratio: number | null;
    efficient_frontier: Array<{ risk: number; return: number; sharpe: number }>;
    efficient_frontier_line: Array<{ risk: number; return: number; sharpe?: number }>;
    optimal_portfolio: { risk: number; return: number; sharpe: number } | null;
    positions: Array<{
      symbol: string;
      quantity: number;
      avg_cost: number;
      opened_at: string;
      current_price: number | null;
      invested_value: number;
      market_value: number | null;
      pnl_value: number | null;
      pnl_percent: number | null;
    }>;
  };
}

export async function createCompetition(payload: { name: string; wallet_id: string }) {
  const { data } = await api.post('/portfolio/competitions', payload);
  return data as {
    id: string;
    name: string;
    code: string;
    owner_user_id: string;
    participants: Array<{ user_id: string; wallet_id: string }>;
    join_url: string;
    qr_code_url: string;
    created_at: string;
  };
}

export async function listCompetitions() {
  const { data } = await api.get('/portfolio/competitions');
  return data as Array<{
    id: string;
    name: string;
    code: string;
    owner_user_id: string;
    participants: Array<{ user_id: string; wallet_id: string }>;
    join_url: string;
    qr_code_url: string;
    created_at: string;
  }>;
}

export async function deleteCompetition(competitionId: string) {
  const { data } = await api.delete(`/portfolio/competitions/${competitionId}`);
  return data as { status: string };
}

export async function joinCompetition(payload: { code: string; wallet_id: string }) {
  const { data } = await api.post('/portfolio/competitions/join', payload);
  return data as {
    id: string;
    name: string;
    code: string;
    owner_user_id: string;
    participants: Array<{ user_id: string; wallet_id: string }>;
    join_url: string;
    qr_code_url: string;
    created_at: string;
  };
}

export async function getCompetitionPerformance(competitionId: string, period = '1y') {
  const { data } = await api.get(`/portfolio/competitions/${competitionId}/performance`, { params: { period } });
  return data as {
    id: string;
    name: string;
    period: string;
    series: Array<{ user_id: string; user_label?: string; wallet_id: string; points: Array<{ date: string; value: number; return_percent: number }> }>;
    leaderboard: Array<{ user_id: string; user_label?: string; wallet_id: string; return_percent: number }>;
  };
}

export async function listWatchlists() {
  const { data } = await api.get('/watchlist');
  return data as Array<{ id: string; name: string; symbols: string[]; created_at: string }>;
}

export async function createWatchlist(name: string) {
  const { data } = await api.post('/watchlist', { name });
  return data as { id: string; name: string; symbols: string[]; created_at: string };
}

export async function addWatchlistSymbol(watchlistId: string, symbol: string) {
  const { data } = await api.post(`/watchlist/${watchlistId}/symbols`, { symbol });
  return data as { id: string; name: string; symbols: string[]; created_at: string };
}

export async function removeWatchlistSymbol(watchlistId: string, symbol: string) {
  const { data } = await api.delete(`/watchlist/${watchlistId}/symbols/${symbol}`);
  return data as { id: string; name: string; symbols: string[]; created_at: string };
}

export async function runDCF(symbol: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/valuation/${symbol}/dcf`, payload);
  return data;
}

export async function getPrices(symbol: string, period = '1y') {
  const { data } = await api.get(`/prices/${symbol}/${period}`);
  return data as { symbol: string; period: string; points: Array<{ ts: string; close: number }> };
}

export async function runAiAnalyst(payload: {
  symbol: string;
  fiscal_year: number;
  question: string;
  local_only?: boolean;
  language?: string;
}) {
  const { data } = await api.post('/ai/analyst', payload);
  return data as {
    symbol: string;
    fiscal_year: number;
    report_html: string;
    report_markdown: string;
    source_policy: {
      local_only_enforced: boolean;
      used_local_data: boolean;
      used_external_data: boolean;
      external_sources: string[];
      note: string;
    };
    fair_values: {
      dcf: number | null;
      graham: number | null;
      ddm: number | null;
      market_price: number | null;
    };
    chart: {
      price_points: Array<{ date: string; price: number }>;
      fair_value_lines: {
        dcf: number | null;
        graham: number | null;
        ddm: number | null;
        market_price: number | null;
      };
    };
  };
}
