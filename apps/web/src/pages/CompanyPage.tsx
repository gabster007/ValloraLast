import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  downloadFinancialsExcel,
  getBetaMetrics,
  getCompany,
  getCompanyOverview,
  getDividendAnalysis,
  getFinancialHealth,
  getFinancialMatrix,
  getFinancials,
  getFinancialYears,
  getFutureGrowth,
  getIndicators,
  getManagement,
  getOwnership,
  getSectorAnalysis,
  getTradingComps,
  getValuationSummary,
  listCompanies
} from '../api/client';
import PriceChart from '../components/PriceChart';
import SectorAnalysisVisuals from '../components/SectorAnalysisVisuals';
import StatementTable from '../components/StatementTable';
import TradingViewWidget from '../components/TradingViewWidget';

type StatementType = 'BPA' | 'BPP' | 'DRE' | 'DFC' | 'DVA';
type PeriodType = 'annual' | 'quarterly';
type BetaPeriod = '1y' | '3y' | '5y' | '10y';
type SectionKey = 'overview' | 'valuation' | 'future' | 'past' | 'health' | 'dividend' | 'management' | 'ownership';

const DEFAULT_LINE_BY_STATEMENT: Record<StatementType, string> = {
  DRE: '311',
  BPA: '101',
  BPP: '203',
  DFC: '60502',
  DVA: '701'
};

const sectionItems: Array<{ key: SectionKey; label: string }> = [
  { key: 'overview', label: 'Company Overview' },
  { key: 'valuation', label: '1 Valuation' },
  { key: 'future', label: '2 Future Growth' },
  { key: 'past', label: '3 Past Performance' },
  { key: 'health', label: '4 Financial Health' },
  { key: 'dividend', label: '5 Dividend' },
  { key: 'management', label: '6 Management' },
  { key: 'ownership', label: '7 Ownership' }
];

const DEFAULT_QUERY_OPTIONS = {
  retry: 0,
  staleTime: 60_000,
  refetchOnWindowFocus: false,
} as const;

function normalizeCode(code: string): string {
  return (code || '').replace(/\D/g, '');
}

function formatBillions(value?: number | null): string {
  if (value == null) return 'N/A';
  if (Math.abs(value) >= 1_000_000_000) return `R$ ${(value / 1_000_000_000).toFixed(2)}b`;
  if (Math.abs(value) >= 1_000_000) return `R$ ${(value / 1_000_000).toFixed(2)}m`;
  return `R$ ${value.toFixed(2)}`;
}

function normalizeYearInput(value: number): number {
  if (Number.isNaN(value)) return 2010;
  if (value >= 0 && value < 100) return 2000 + value;
  return value;
}

function formatMetricValue(value: number | null | undefined, unit: 'percent' | 'ratio' | 'currency'): string {
  if (value == null) return 'N/A';
  if (unit === 'percent') return `${Number(value).toFixed(2)}%`;
  if (unit === 'currency') return `R$ ${Number(value).toFixed(2)}`;
  return Number(value).toFixed(2);
}

function grahamFromEpsAndBook(eps: number | null | undefined, bookValuePerShare: number | null | undefined): number | null {
  if (eps == null || bookValuePerShare == null || eps <= 0 || bookValuePerShare <= 0) return null;
  return Math.sqrt(22.5 * eps * bookValuePerShare);
}

function ddmFromDividend(dividendPerShare: number | null | undefined, requiredReturn = 0.11, growth = 0.04): number | null {
  if (dividendPerShare == null || dividendPerShare <= 0) return null;
  if (requiredReturn <= growth) return null;
  return (dividendPerShare * (1 + growth)) / (requiredReturn - growth);
}

function upsideDownsidePercent(target: number | null | undefined, current: number | null | undefined): number | null {
  if (target == null || current == null || current <= 0) return null;
  return ((target / current) - 1.0) * 100.0;
}

function upsideClass(value: number | null | undefined): string {
  if (value == null) return 'text-muted';
  return value >= 0 ? 'text-emerald-400' : 'text-rose-400';
}

export default function CompanyPage() {
  const navigate = useNavigate();
  const { symbol } = useParams();
  const ticker = (symbol || 'PETR4').toUpperCase();

  const [statementType, setStatementType] = useState<StatementType>('DRE');
  const [periodType, setPeriodType] = useState<PeriodType>('annual');
  const [selectedYear, setSelectedYear] = useState<number>(2024);
  const [startYear, setStartYear] = useState(2015);
  const [selectedLineCode, setSelectedLineCode] = useState<string>(DEFAULT_LINE_BY_STATEMENT.DRE);
  const [activeSection, setActiveSection] = useState<SectionKey>('overview');
  const [betaPeriod, setBetaPeriod] = useState<BetaPeriod>('5y');
  const [companySearch, setCompanySearch] = useState('');

  const [exportStartYear, setExportStartYear] = useState(2015);
  const [exportEndYear, setExportEndYear] = useState(2024);
  const [exportStatements, setExportStatements] = useState<Record<StatementType, boolean>>({ DRE: true, BPA: true, BPP: true, DFC: true, DVA: true });
  const [exportIncludeAnalysis, setExportIncludeAnalysis] = useState(true);

  const companyQuery = useQuery({ queryKey: ['company', ticker], queryFn: () => getCompany(ticker), ...DEFAULT_QUERY_OPTIONS });
  const overviewQuery = useQuery({ queryKey: ['company-overview', ticker], queryFn: () => getCompanyOverview(ticker), ...DEFAULT_QUERY_OPTIONS });
  const valuationQuery = useQuery({ queryKey: ['valuation-summary', ticker, selectedYear, periodType], queryFn: () => getValuationSummary(ticker, selectedYear, periodType), ...DEFAULT_QUERY_OPTIONS });

  const companySearchQuery = useQuery({
    queryKey: ['company-search', companySearch],
    queryFn: () => listCompanies(undefined, 15, companySearch || undefined),
    retry: 0,
    staleTime: 15_000,
    refetchOnWindowFocus: false,
    enabled: companySearch.trim().length >= 2,
  });

  const yearsQuery = useQuery({ queryKey: ['financial-years', ticker, periodType], queryFn: () => getFinancialYears(ticker, periodType), ...DEFAULT_QUERY_OPTIONS });
  const availableYears = useMemo(() => {
    const byStatement = yearsQuery.data?.[statementType] || [];
    if (byStatement.length) return byStatement;
    const all = Object.values(yearsQuery.data || {}).flat().map((y) => Number(y)).filter((y) => Number.isFinite(y));
    const uniqSorted = Array.from(new Set(all)).sort((a, b) => b - a);
    return uniqSorted.length ? uniqSorted : [selectedYear];
  }, [yearsQuery.data, selectedYear, statementType]);
  const effectiveYear = availableYears.includes(selectedYear) ? selectedYear : availableYears[0];

  const statementsQuery = useQuery({
    queryKey: ['financials', ticker, statementType, effectiveYear, periodType],
    queryFn: () => getFinancials(ticker, statementType, effectiveYear, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'past'
  });

  const matrixQuery = useQuery({
    queryKey: ['financial-matrix', ticker, statementType, startYear, effectiveYear, periodType],
    queryFn: () => getFinancialMatrix(ticker, statementType, startYear, effectiveYear, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'past'
  });

  const tradingCompsQuery = useQuery({
    queryKey: ['trading-comps', ticker, effectiveYear, periodType],
    queryFn: () => getTradingComps(ticker, effectiveYear, 8, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'valuation'
  });
  const sectorAnalysisQuery = useQuery({
    queryKey: ['sector-analysis', ticker, effectiveYear, periodType],
    queryFn: () => getSectorAnalysis(ticker, effectiveYear, 12, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'valuation'
  });
  const betaQuery = useQuery({
    queryKey: ['beta-metrics', ticker, betaPeriod],
    queryFn: () => getBetaMetrics(ticker, betaPeriod),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'valuation'
  });

  const futureGrowthQuery = useQuery({
    queryKey: ['future-growth', ticker, effectiveYear],
    queryFn: () => getFutureGrowth(ticker, effectiveYear, 8),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'future'
  });

  const healthQuery = useQuery({
    queryKey: ['health', ticker, effectiveYear, periodType],
    queryFn: () => getFinancialHealth(ticker, effectiveYear, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'health'
  });

  const dividendQuery = useQuery({
    queryKey: ['dividend', ticker, effectiveYear, periodType],
    queryFn: () => getDividendAnalysis(ticker, effectiveYear, 10, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'dividend' || activeSection === 'valuation'
  });

  const managementQuery = useQuery({
    queryKey: ['management', ticker],
    queryFn: () => getManagement(ticker),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'management'
  });

  const ownershipQuery = useQuery({
    queryKey: ['ownership', ticker],
    queryFn: () => getOwnership(ticker),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: activeSection === 'ownership' || activeSection === 'overview'
  });

  const indicatorsQuery = useQuery({
    queryKey: ['indicators', ticker, effectiveYear, periodType],
    queryFn: () => getIndicators(ticker, effectiveYear, periodType),
    ...DEFAULT_QUERY_OPTIONS,
    enabled: true
  });

  const rows = statementsQuery.data || [];
  const valuation = valuationQuery.data as Record<string, unknown> | undefined;
  const matrixRows = useMemo(() => matrixQuery.data?.rows || [], [matrixQuery.data]);
  const matrixYears = useMemo(() => matrixQuery.data?.years || [], [matrixQuery.data]);

  useEffect(() => {
    setSelectedLineCode(DEFAULT_LINE_BY_STATEMENT[statementType]);
  }, [statementType]);

  useEffect(() => {
    if (!availableYears.includes(selectedYear)) {
      setSelectedYear(availableYears[0]);
    }
  }, [availableYears, selectedYear]);

  const lineOptions = useMemo(() => matrixRows.map((r: { line_code: string; line_name: string }) => ({ code: r.line_code, name: r.line_name })), [matrixRows]);

  const mainSeries = useMemo(() => {
    const target = normalizeCode(selectedLineCode);
    const row = matrixRows.find((r: { line_code: string }) => normalizeCode(r.line_code) === target) || matrixRows[0];
    if (!row) return [];
    return matrixYears.map((y: string) => ({ date: String(y), value: Number(row.values_by_year[String(y)] ?? 0) }));
  }, [matrixRows, matrixYears, selectedLineCode]);

  const futureProjectionSeries = useMemo(() => {
    const projection = (futureGrowthQuery.data?.revenue_projection_hybrid || null) as Record<string, number> | null;
    if (!projection) return [];
    return [
      { date: `${effectiveYear + 1}`, value: Number(projection.next_1y || 0) },
      { date: `${effectiveYear + 3}`, value: Number(projection.next_3y || 0) }
    ];
  }, [futureGrowthQuery.data, effectiveYear]);

  const dividendAnnualSeries = useMemo(() => {
    const annual = (dividendQuery.data?.annual_dividends || []) as Array<{ year: number; dividend_per_share: number }>;
    return annual.map((x) => ({ date: String(x.year), value: Number(x.dividend_per_share || 0) }));
  }, [dividendQuery.data]);
  const dividendAnnualCvmSeries = useMemo(() => {
    const annual = (dividendQuery.data?.annual_dividends_cvm || []) as Array<{ year: number; dividends_paid_cvm: number | null }>;
    return annual
      .filter((x) => x.dividends_paid_cvm != null)
      .map((x) => ({ date: String(x.year), value: Number(x.dividends_paid_cvm || 0) }));
  }, [dividendQuery.data]);

  const healthTrendSeries = useMemo(() => {
    const trend = (healthQuery.data?.trend || []) as Array<{ year: number; roe_percent: number | null }>;
    return trend.map((p) => ({ date: String(p.year), value: Number(p.roe_percent || 0) }));
  }, [healthQuery.data]);

  async function onDownloadExcel() {
    const selected = (Object.entries(exportStatements) as Array<[StatementType, boolean]>).filter(([, enabled]) => enabled).map(([k]) => k);
    if (!selected.length) return;
    const normalizedStart = normalizeYearInput(exportStartYear);
    const normalizedEnd = normalizeYearInput(exportEndYear);
    const blob = await downloadFinancialsExcel(ticker, {
      start_year: normalizedStart,
      end_year: normalizedEnd,
      period_type: periodType,
      statements: selected.join(','),
      include_analysis: exportIncludeAnalysis,
    });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${ticker}_financials_${normalizedStart}_${normalizedEnd}.xlsx`;
    a.click();
    window.URL.revokeObjectURL(url);
  }

  const yahoo = (overviewQuery.data?.yahoo || {}) as Record<string, unknown>;
  const futureData = (futureGrowthQuery.data || {}) as Record<string, unknown>;
  const healthData = (healthQuery.data || {}) as Record<string, unknown>;
  const dividendData = (dividendQuery.data || {}) as Record<string, unknown>;
  const managementData = (managementQuery.data || {}) as Record<string, unknown>;
  const ownershipData = (ownershipQuery.data || {}) as Record<string, unknown>;
  const indicatorsData = (indicatorsQuery.data || {}) as Record<string, unknown>;
  const valuationMetrics = (indicatorsData.valuation || {}) as Record<string, number | null>;
  const indicatorsBasis = (indicatorsData.valuation_basis as string | undefined) || periodType;
  const indicatorsSourcePeriodEnd = indicatorsData.valuation_source_period_end as string | undefined;
  const grahamCard = grahamFromEpsAndBook(
    valuationMetrics.eps ?? (valuation?.eps as number | null | undefined) ?? null,
    valuationMetrics.book_value_per_share ?? null
  );
  const ddmCard = ddmFromDividend(
    (dividendData.trailing_annual_dividend_rate as number | null | undefined) ?? null,
    0.11,
    0.04
  );
  const sharesOutstanding = Number(ownershipData.shares_outstanding || 0);
  const currentPrice =
    (overviewQuery.data?.today_price as number | null | undefined)
    ?? (overviewQuery.data?.quote_price as number | null | undefined)
    ?? (yahoo.last_price != null ? Number(yahoo.last_price) : null);
  const computedMarketCap = currentPrice != null && sharesOutstanding > 0 ? currentPrice * sharesOutstanding : null;
  const currentPe = yahoo.trailing_pe != null
    ? Number(yahoo.trailing_pe)
    : (currentPrice != null && valuationMetrics.eps != null && Number(valuationMetrics.eps) !== 0 ? currentPrice / Number(valuationMetrics.eps) : null);
  const currentPb = yahoo.price_to_book != null
    ? Number(yahoo.price_to_book)
    : (currentPrice != null && valuationMetrics.book_value_per_share != null && Number(valuationMetrics.book_value_per_share) !== 0
      ? currentPrice / Number(valuationMetrics.book_value_per_share)
      : null);
  const dcfUpside = upsideDownsidePercent(valuation?.dcf_value_per_share as number | null | undefined, currentPrice);
  const grahamUpside = upsideDownsidePercent(grahamCard, currentPrice);
  const ddmUpside = upsideDownsidePercent(ddmCard, currentPrice);

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-slate-800 bg-panel p-5">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.5fr_1fr]">
          <div>
            <h2 className="text-2xl font-semibold">{String(companyQuery.data?.legal_name || yahoo.long_name || ticker)}</h2>
            <p className="text-sm text-muted">{ticker} | {companyQuery.data?.market || 'B3'} | Sector: {String(companyQuery.data?.sector || 'N/A')} | Industry: {String(companyQuery.data?.industry || 'N/A')}</p>
            <p className="mt-2 max-w-5xl text-xs text-muted">{String(yahoo.long_business_summary || '').slice(0, 260)}</p>
          </div>
          <div className="grid grid-cols-3 gap-3 rounded-xl border border-slate-800 bg-slate-950/40 p-3 text-sm">
            <div>
              <p className="text-xs text-muted">Current Price (Today)</p>
              <p className="text-lg font-semibold">{currentPrice != null ? `R$ ${currentPrice.toFixed(2)}` : 'N/A'}</p>
            </div>
            <div>
              <p className="text-xs text-muted">Market Cap</p>
              <p className="text-lg font-semibold">{formatBillions(((yahoo.market_cap as number | undefined) || null) ?? computedMarketCap)}</p>
            </div>
            <div>
              <p className="text-xs text-muted">P/E</p>
              <p className="text-lg font-semibold">{currentPe != null ? currentPe.toFixed(2) : 'N/A'}</p>
            </div>
            <div>
              <p className="text-xs text-muted">P/B</p>
              <p className="text-lg font-semibold">{currentPb != null ? currentPb.toFixed(2) : 'N/A'}</p>
            </div>
            <div>
              <p className="text-xs text-muted">Enterprise Value</p>
              <p className="text-lg font-semibold">{formatBillions((yahoo.enterprise_value as number | undefined) || null)}</p>
            </div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-2 md:grid-cols-5">
          <input value={companySearch} onChange={(e) => setCompanySearch(e.target.value)} placeholder="Search company or ticker..." className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" onChange={(e) => e.target.value && navigate(`/company/${e.target.value}`)} value="">
            <option value="">Go to company...</option>
            {((companySearchQuery.data?.items || []) as Array<Record<string, unknown>>).map((c) => (
              <option key={String(c.symbol_root)} value={String(c.symbol_root)}>{String(c.symbol_root)} - {String(c.legal_name)}</option>
            ))}
          </select>
          <select value={periodType} onChange={(e) => setPeriodType(e.target.value as PeriodType)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
            <option value="annual">Anual</option>
            <option value="quarterly">Trimestral</option>
          </select>
          <select value={selectedYear} onChange={(e) => setSelectedYear(Number(e.target.value))} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
            {availableYears.map((y: number) => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[250px_1fr]">
        <aside className="h-fit rounded-xl border border-slate-800 bg-panel p-3">
          {sectionItems.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setActiveSection(item.key)}
              className={`mb-1 block w-full rounded px-3 py-2 text-left text-sm ${activeSection === item.key ? 'bg-slate-800 text-white' : 'text-muted hover:bg-slate-900'}`}
            >
              {item.label}
            </button>
          ))}
        </aside>

        <section className="space-y-4">
          {activeSection === 'overview' ? (
            <div className="rounded-xl border border-slate-800 bg-panel p-3">
              <TradingViewWidget symbol={ticker} />
            </div>
          ) : null}

          {activeSection === 'valuation' ? (
            <>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-panel p-4">
                  <div className="text-sm text-muted">DCF/Share</div>
                  <div className="text-2xl font-semibold">{valuation?.dcf_value_per_share != null ? Number(valuation.dcf_value_per_share).toFixed(2) : 'N/A'}</div>
                  <div className={`mt-1 text-sm ${upsideClass(dcfUpside)}`}>
                    {dcfUpside != null ? `${dcfUpside >= 0 ? 'Upside' : 'Downside'} ${dcfUpside >= 0 ? '+' : ''}${dcfUpside.toFixed(2)}%` : 'N/A'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">
                  <div className="text-sm text-muted">Graham</div>
                  <div className="text-2xl font-semibold">{grahamCard != null ? grahamCard.toFixed(2) : 'N/A'}</div>
                  <div className={`mt-1 text-sm ${upsideClass(grahamUpside)}`}>
                    {grahamUpside != null ? `${grahamUpside >= 0 ? 'Upside' : 'Downside'} ${grahamUpside >= 0 ? '+' : ''}${grahamUpside.toFixed(2)}%` : 'N/A'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">
                  <div className="text-sm text-muted">DDM</div>
                  <div className="text-2xl font-semibold">{ddmCard != null ? ddmCard.toFixed(2) : 'N/A'}</div>
                  <div className={`mt-1 text-sm ${upsideClass(ddmUpside)}`}>
                    {ddmUpside != null ? `${ddmUpside >= 0 ? 'Upside' : 'Downside'} ${ddmUpside >= 0 ? '+' : ''}${ddmUpside.toFixed(2)}%` : 'N/A'}
                  </div>
                </div>
              </div>
              <p className="text-xs text-muted">
                Basis: {String((valuation as Record<string, unknown> | undefined)?.valuation_basis || 'annual')}
                {(valuation as Record<string, unknown> | undefined)?.valuation_source_period_end ? ` | Source period end: ${String((valuation as Record<string, unknown>).valuation_source_period_end)}` : ''}
              </p>
              <p className="text-xs text-muted">
                Indicadores base: {indicatorsBasis}
                {indicatorsSourcePeriodEnd ? ` | TTM até ${indicatorsSourcePeriodEnd.slice(0, 10)}` : ''}
              </p>
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-panel p-4">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <span>Beta ({betaPeriod.toUpperCase()})</span>
                    <select value={betaPeriod} onChange={(e) => setBetaPeriod(e.target.value as BetaPeriod)} className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs">
                      <option value="1y">1Y</option>
                      <option value="3y">3Y</option>
                      <option value="5y">5Y</option>
                      <option value="10y">10Y</option>
                    </select>
                  </div>
                  {betaQuery.data?.beta != null ? Number(betaQuery.data.beta).toFixed(2) : 'N/A'}
                </div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Vol Diária: {betaQuery.data?.vol_daily_percent != null ? `${Number(betaQuery.data.vol_daily_percent).toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Vol Anual: {betaQuery.data?.vol_annual_percent != null ? `${Number(betaQuery.data.vol_annual_percent).toFixed(2)}%` : 'N/A'}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Trading Comps</h3>
                <table className="min-w-full text-sm">
                  <thead className="text-left text-muted"><tr><th className="py-1">Symbol</th><th className="py-1">P/E</th><th className="py-1">P/B</th><th className="py-1">ROE</th><th className="py-1">EBIT Margin</th></tr></thead>
                  <tbody>
                    {((tradingCompsQuery.data || []) as Array<Record<string, unknown>>).map((r) => (
                      <tr key={String(r.symbol)} className="border-t border-slate-800">
                        <td className="py-1">{String(r.symbol)}</td>
                        <td className="py-1">{r.pe != null ? Number(r.pe).toFixed(2) : 'N/A'}</td>
                        <td className="py-1">{r.pb != null ? Number(r.pb).toFixed(2) : 'N/A'}</td>
                        <td className="py-1">{r.roe != null ? `${Number(r.roe).toFixed(2)}%` : 'N/A'}</td>
                        <td className="py-1">{r.ebit_margin != null ? `${Number(r.ebit_margin).toFixed(2)}%` : 'N/A'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Análise Setorial: Múltiplos e Médias Setoriais</h3>
                <p className="mb-4 text-xs text-muted">
                  Setor: {String((sectorAnalysisQuery.data?.sector as string | null) || companyQuery.data?.sector || 'N/A')} | Peers: {Number(sectorAnalysisQuery.data?.peer_count || 0)}
                </p>
                <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
                  {((sectorAnalysisQuery.data?.categories || []) as Array<{ name: string; metrics: Array<{ key: string; label: string; unit: 'percent' | 'ratio' | 'currency'; company_value: number | null; sector_median: number | null }> }>).map((cat) => {
                    const withZ = cat.metrics.filter((m) => (m as { z_score?: number | null }).z_score != null);
                    const avgGap = withZ.length
                      ? withZ.reduce((acc, m) => acc + Number((m as { z_score?: number | null }).z_score || 0), 0) / withZ.length
                      : 0;
                    return (
                      <div key={cat.name} className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
                        <p className="text-xs text-muted">{cat.name}</p>
                        <p className={`mt-1 text-xl font-semibold ${avgGap >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {avgGap >= 0 ? '+' : ''}{avgGap.toFixed(2)}σ
                        </p>
                        <p className="text-[11px] text-muted">Z-score médio vs setor</p>
                      </div>
                    );
                  })}
                </div>

                <SectorAnalysisVisuals categories={((sectorAnalysisQuery.data?.categories || []) as Array<{ name: string; metrics: Array<{ key: string; label: string; unit: 'percent' | 'ratio' | 'currency'; company_value: number | null; sector_median: number | null; z_score?: number | null }> }>)} />

                <div className="mt-4 grid grid-cols-1 gap-4">
                  {((sectorAnalysisQuery.data?.categories || []) as Array<{ name: string; metrics: Array<{ key: string; label: string; unit: 'percent' | 'ratio' | 'currency'; company_value: number | null; sector_median: number | null }> }>).map((cat) => (
                    <details key={cat.name} className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/30" open>
                      <summary className="cursor-pointer border-b border-slate-800 px-3 py-2 text-sm font-medium">{cat.name}</summary>
                      <table className="min-w-full text-sm">
                        <thead className="text-left text-muted">
                          <tr>
                            <th className="px-3 py-2">Indicador</th>
                            <th className="px-3 py-2">Empresa</th>
                            <th className="px-3 py-2">Mediana Setor</th>
                            <th className="px-3 py-2">Z-score</th>
                          </tr>
                        </thead>
                        <tbody>
                          {cat.metrics.map((m) => {
                            const gap = (m as { z_score?: number | null }).z_score ?? null;
                            return (
                              <tr key={m.key} className="border-t border-slate-800">
                                <td className="px-3 py-2">{m.label}</td>
                                <td className="px-3 py-2">{formatMetricValue(m.company_value, m.unit)}</td>
                                <td className="px-3 py-2">{formatMetricValue(m.sector_median, m.unit)}</td>
                                <td className={`px-3 py-2 ${gap == null ? 'text-muted' : gap >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                                  {gap == null ? 'N/A' : `${gap >= 0 ? '+' : ''}${gap.toFixed(2)}σ`}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </details>
                  ))}
                </div>
              </div>
            </>
          ) : null}

          {activeSection === 'future' ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">
                <h3 className="mb-3 font-medium">Hybrid Growth Model</h3>
                  <div className="grid grid-cols-2 gap-2">
                  <div className="rounded border border-slate-800 p-2">Revenue CAGR: {futureData.revenue_cagr_percent != null ? `${Number(futureData.revenue_cagr_percent).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Constrained CAGR: {futureData.revenue_cagr_constrained_percent != null ? `${Number(futureData.revenue_cagr_constrained_percent).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Sector Median CAGR: {futureData.sector_median_revenue_cagr_percent != null ? `${Number(futureData.sector_median_revenue_cagr_percent).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Model: {String(futureData.model || 'N/A')}</div>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-3">
                {futureProjectionSeries.length ? <PriceChart title="Revenue Projection (Hybrid)" points={futureProjectionSeries} /> : <div className="p-4 text-sm text-muted">Insufficient history for projection.</div>}
              </div>
            </div>
          ) : null}

          {activeSection === 'past' ? (
            <>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Export Financials to Excel</h3>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                  <input type="number" value={exportStartYear} min={2010} max={exportEndYear} onChange={(e) => setExportStartYear(normalizeYearInput(Number(e.target.value)))} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
                  <input type="number" value={exportEndYear} min={exportStartYear} max={effectiveYear} onChange={(e) => setExportEndYear(normalizeYearInput(Number(e.target.value)))} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
                  <div className="md:col-span-2 flex flex-wrap gap-3 text-xs">
                    {(['DRE', 'BPA', 'BPP', 'DFC', 'DVA'] as StatementType[]).map((st) => (
                      <label key={st} className="inline-flex items-center gap-2">
                        <input type="checkbox" checked={exportStatements[st]} onChange={(e) => setExportStatements((prev) => ({ ...prev, [st]: e.target.checked }))} />
                        {st}
                      </label>
                    ))}
                    <label className="inline-flex items-center gap-2">
                      <input type="checkbox" checked={exportIncludeAnalysis} onChange={(e) => setExportIncludeAnalysis(e.target.checked)} />
                      Include Metrics + Valuation
                    </label>
                  </div>
                </div>
                <button type="button" onClick={onDownloadExcel} className="mt-3 rounded-lg border border-slate-700 px-3 py-2 text-sm">Download XLSX</button>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                <label className="text-sm">Statement Type
                  <select value={statementType} onChange={(e) => setStatementType(e.target.value as StatementType)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"><option value="DRE">DRE</option><option value="BPA">BPA</option><option value="BPP">BPP</option><option value="DFC">DFC</option><option value="DVA">DVA</option></select>
                </label>
                <label className="text-sm">Fiscal Year
                  <select value={effectiveYear} onChange={(e) => setSelectedYear(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">{availableYears.map((year) => (<option key={year} value={year}>{year}</option>))}</select>
                </label>
                <label className="text-sm">Matrix Start Year
                  <input type="number" value={startYear} min={2010} max={effectiveYear} onChange={(e) => setStartYear(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2" />
                </label>
                <label className="text-sm">Matrix Line
                  <select value={selectedLineCode} onChange={(e) => setSelectedLineCode(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">{lineOptions.map((line) => (<option key={line.code} value={line.code}>{line.code} - {line.name}</option>))}</select>
                </label>
              </div>

              <div className="rounded-xl border border-slate-800 bg-panel p-3">
                {mainSeries.length ? <PriceChart title={`${statementType} Historical Matrix (${startYear}-${effectiveYear})`} points={mainSeries} /> : <div className="p-4 text-sm text-muted">No matrix data in selected range.</div>}
              </div>

              {rows.length ? <StatementTable rows={rows} /> : <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm text-muted">No {statementType} rows for {effectiveYear}.</div>}
            </>
          ) : null}

          {activeSection === 'health' ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">
                <h3 className="mb-3 font-medium">Financial Health</h3>
                <div className="grid grid-cols-1 gap-2">
                  <div className="rounded border border-slate-800 p-2">Current Ratio: {healthData.liquidity ? Number((healthData.liquidity as Record<string, number>).current_ratio || 0).toFixed(2) : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Debt/Equity: {healthData.solvency ? Number((healthData.solvency as Record<string, number>).debt_to_equity || 0).toFixed(2) : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">ROE: {healthData.profitability ? `${Number((healthData.profitability as Record<string, number>).roe_percent || 0).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Saldo Devedor (FRE): {(healthData.fre_health as Record<string, unknown> | undefined)?.total_saldo_devedor != null ? formatBillions(Number((healthData.fre_health as Record<string, unknown>).total_saldo_devedor)) : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Participações Societárias (FRE): {(healthData.fre_health as Record<string, unknown> | undefined)?.participacoes_count != null ? String((healthData.fre_health as Record<string, unknown>).participacoes_count) : 'N/A'}</div>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-3">
                {healthTrendSeries.length ? <PriceChart title="ROE Trend (5Y)" points={healthTrendSeries} /> : <div className="p-4 text-sm text-muted">No trend data available.</div>}
              </div>
            </div>
          ) : null}

          {activeSection === 'dividend' ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">
                <h3 className="mb-3 font-medium">Dividend Metrics</h3>
                <div className="grid grid-cols-1 gap-2">
                  <div className="rounded border border-slate-800 p-2">Dividend Yield: {dividendData.dividend_yield_percent != null ? `${Number(dividendData.dividend_yield_percent).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Payout Ratio: {dividendData.payout_ratio != null ? `${(Number(dividendData.payout_ratio) * 100).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Payout Ratio (CVM DFC/DRE): {dividendData.payout_ratio_cvm_percent != null ? `${Number(dividendData.payout_ratio_cvm_percent).toFixed(2)}%` : 'N/A'}</div>
                  <div className="rounded border border-slate-800 p-2">Trailing Dividend/Share: {dividendData.trailing_annual_dividend_rate != null ? Number(dividendData.trailing_annual_dividend_rate).toFixed(2) : 'N/A'}</div>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-3">
                {dividendAnnualSeries.length ? <PriceChart title="Annual Dividend per Share (Yahoo)" points={dividendAnnualSeries} /> : <div className="p-4 text-sm text-muted">No Yahoo dividend history available.</div>}
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-3 lg:col-span-2">
                {dividendAnnualCvmSeries.length ? <PriceChart title="Dividendos/JCP Pagos (CVM DFC 60304)" points={dividendAnnualCvmSeries} /> : <div className="p-4 text-sm text-muted">No CVM dividend flow history available.</div>}
              </div>
            </div>
          ) : null}

          {activeSection === 'management' ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">Employees: {managementData.employees != null ? String(managementData.employees) : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">Categoria CVM: {String(((managementData.governance as Record<string, unknown> | undefined)?.categoria_registro_cvm) || 'N/A')}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">Controle Acionário: {String(((managementData.governance as Record<string, unknown> | undefined)?.especie_controle_acionario) || 'N/A')}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Management (Yahoo)</h3>
                <table className="min-w-full text-sm">
                  <thead className="text-left text-muted"><tr><th className="py-1">Name</th><th className="py-1">Title</th><th className="py-1">Age</th><th className="py-1">Total Pay</th></tr></thead>
                  <tbody>
                    {((managementData.officers || []) as Array<Record<string, unknown>>).map((o, idx) => (
                      <tr key={`${String(o.name)}-${idx}`} className="border-t border-slate-800">
                        <td className="py-1">{String(o.name || '-')}</td>
                        <td className="py-1">{String(o.title || '-')}</td>
                        <td className="py-1">{o.age != null ? String(o.age) : '-'}</td>
                        <td className="py-1">{o.total_pay != null ? String(o.total_pay) : '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Controllers (FRE)</h3>
                <table className="min-w-full text-sm">
                  <thead className="text-left text-muted"><tr><th className="py-1">Holder</th><th className="py-1">Percent</th><th className="py-1">Year</th></tr></thead>
                  <tbody>
                    {((managementData.controllers || []) as Array<Record<string, unknown>>).slice(0, 12).map((c, idx) => (
                      <tr key={`${String(c.holder)}-${idx}`} className="border-t border-slate-800">
                        <td className="py-1">{String(c.holder || '-')}</td>
                        <td className="py-1">{c.percent != null ? `${Number(c.percent).toFixed(2)}%` : '-'}</td>
                        <td className="py-1">{c.fiscal_year != null ? String(c.fiscal_year) : '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          {activeSection === 'ownership' ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-5">
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Free Float: {ownershipData.free_float_percent != null ? `${Number(ownershipData.free_float_percent).toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Controlling Block: {ownershipData.controlling_block_percent != null ? `${Number(ownershipData.controlling_block_percent).toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Insider Holding: {ownershipData.insider_holding_percent != null ? `${Number(ownershipData.insider_holding_percent).toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Institutional Holding: {ownershipData.institutional_holding_percent != null ? `${Number(ownershipData.institutional_holding_percent).toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded-xl border border-slate-800 bg-panel p-4">Shares Outstanding: {ownershipData.shares_outstanding != null ? String(ownershipData.shares_outstanding) : 'N/A'}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-panel p-4">
                <h3 className="mb-3 text-sm font-medium">Top Holders (FRE)</h3>
                <table className="min-w-full text-sm">
                  <thead className="text-left text-muted">
                    <tr>
                      <th className="py-1">Holder</th>
                      <th className="py-1">CPF/CNPJ</th>
                      <th className="py-1">Percent</th>
                      <th className="py-1">Controller</th>
                      <th className="py-1">Year</th>
                    </tr>
                  </thead>
                  <tbody>
                    {((ownershipData.top_holders || []) as Array<Record<string, unknown>>).slice(0, 12).map((h, idx) => (
                      <tr key={`${String(h.holder)}-${idx}`} className="border-t border-slate-800">
                        <td className="py-1">{String(h.holder || '-')}</td>
                        <td className="py-1">{String(h.cpf_cnpj || '-')}</td>
                        <td className="py-1">{h.percent != null ? `${Number(h.percent).toFixed(2)}%` : '-'}</td>
                        <td className="py-1">{h.is_controller ? 'Yes' : 'No'}</td>
                        <td className="py-1">{h.fiscal_year != null ? String(h.fiscal_year) : '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}
