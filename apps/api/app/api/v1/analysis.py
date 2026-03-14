import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import desc, select
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
import numpy as np

from apps.api.app.api.v1.schemas import (
    CursorPage,
    IndicatorsResponse,
    PeerComparisonRow,
    ScreenerRow,
    TradingCompRow,
    ValuationSummaryResponse,
)
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from apps.api.app.services.research_service import compute_company_valuation_summary
from packages.analytics.ratios import current_ratio, debt_to_equity, ebit_margin, roe
from packages.auth.jwt import AuthContext
from packages.domain.enums import StatementType
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import (
    Company,
    FreCapitalSocial,
    FreDistribuicaoCapital,
    FreOutroValorMobiliario,
    FreParticipacaoSociedade,
    FrePosicaoAcionaria,
    PriceDaily,
)
from packages.storage.repositories.companies import CompanyRepository

router = APIRouter(prefix='/analysis', tags=['analysis'])


def _code_norm(value: str) -> str:
    return ''.join(ch for ch in str(value) if ch.isdigit())


def _lookup(lines, code: str) -> float:
    target = _code_norm(code)
    for line in lines:
        line_code = str(line.line_code)
        if line_code == code or _code_norm(line_code) == target:
            return float(line.value)
    return 0.0


def _line_value(lines: list, codes: tuple[str, ...]) -> float | None:
    parsed: list[tuple[str, str, float]] = []
    for line in lines:
        try:
            value = float(line.value)
        except Exception:
            continue
        line_code = str(line.line_code)
        parsed.append((line_code, _code_norm(line_code), value))

    for code in codes:
        key = str(code)
        key_norm = _code_norm(key)
        matches = [value for line_code, norm, value in parsed if line_code == key or norm == key_norm]
        if not matches:
            continue
        # DFC in some sources arrives over-scaled by 1e9. Normalize on read.
        if key_norm.startswith('6'):
            matches = [v / 1_000_000_000.0 if abs(v) >= 1_000_000_000_000.0 else v for v in matches]
        non_zero = [v for v in matches if abs(v) > 0]
        if non_zero:
            return max(non_zero, key=abs)
        return matches[0]
    return None


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def _pct(value: float | None) -> float | None:
    if value is None:
        return None
    return value * 100.0


def _normalize_reported_eps(value: float | None) -> float | None:
    if value is None:
        return None
    v = float(value)
    # Some CVM ingestions come over-scaled (e.g. 8.54 -> 85400000000).
    while abs(v) > 20:
        v /= 10.0
    return v


def _median(values: list[float | None]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return float(np.median(np.array(clean, dtype=float)))


_SECTOR_BOUNDS: dict[str, tuple[float, float]] = {
    'net_debt_to_equity': (-5.0, 10.0),
    'net_debt_to_ebit': (-30.0, 30.0),
    'equity_to_assets': (0.0, 1.2),
    'liabilities_to_assets': (0.0, 1.5),
    'current_ratio': (0.0, 20.0),
    'gross_margin_percent': (-100.0, 100.0),
    'ebit_margin_percent': (-100.0, 100.0),
    'net_margin_percent': (-100.0, 100.0),
    'roe_percent': (-200.0, 200.0),
    'roa_percent': (-100.0, 100.0),
    'roic_percent': (-100.0, 100.0),
    'asset_turnover': (0.0, 10.0),
    'revenue_cagr_5y_percent': (-100.0, 300.0),
    'earnings_cagr_5y_percent': (-100.0, 300.0),
    'dividend_yield_percent': (0.0, 50.0),
    'pe': (0.0, 120.0),
    'peg': (0.0, 30.0),
    'book_value_per_share': (0.0, 1000.0),
    'pb': (0.0, 20.0),
    'ev_ebit': (0.0, 120.0),
    'ev_ebitda': (0.0, 120.0),
    'price_ebit': (0.0, 120.0),
    'price_ebitda': (0.0, 120.0),
    'price_to_assets': (0.0, 30.0),
    'eps': (-200.0, 200.0),
    'psr': (0.0, 30.0),
}


def _sector_median_metric(metric_key: str, values: list[float | None], min_samples: int = 3) -> float | None:
    bounds = _SECTOR_BOUNDS.get(metric_key)
    clean: list[float] = []
    for value in values:
        if value is None:
            continue
        v = float(value)
        if not np.isfinite(v):
            continue
        if bounds:
            lo, hi = bounds
            if v < lo or v > hi:
                continue
        clean.append(v)
    if len(clean) < min_samples:
        return None
    return float(np.median(np.array(clean, dtype=float)))


def _sector_stats_metric(
    metric_key: str,
    values: list[float | None],
    company_value: float | None,
    min_samples: int = 3,
) -> dict[str, float | None]:
    bounds = _SECTOR_BOUNDS.get(metric_key)
    clean: list[float] = []
    for value in values:
        if value is None:
            continue
        v = float(value)
        if not np.isfinite(v):
            continue
        if bounds:
            lo, hi = bounds
            if v < lo or v > hi:
                continue
        clean.append(v)
    if len(clean) < min_samples:
        return {'median': None, 'mean': None, 'stddev': None, 'z_score': None}
    arr = np.array(clean, dtype=float)
    median = float(np.median(arr))
    mean = float(np.mean(arr))
    stddev = float(np.std(arr, ddof=0))
    if company_value is None or stddev <= 1e-12 or not np.isfinite(stddev):
        z_score = None
    else:
        z_score = float((float(company_value) - mean) / stddev)
    return {'median': median, 'mean': mean, 'stddev': stddev, 'z_score': z_score}


def _market_mean_metric(metric_key: str, values: list[float | None], min_samples: int = 3) -> float | None:
    bounds = _SECTOR_BOUNDS.get(metric_key)
    clean: list[float] = []
    for value in values:
        if value is None:
            continue
        v = float(value)
        if not np.isfinite(v):
            continue
        if bounds:
            lo, hi = bounds
            if v < lo or v > hi:
                continue
        clean.append(v)
    if len(clean) < min_samples:
        return None
    return float(np.mean(np.array(clean, dtype=float)))


def _sanitize_comp_metrics(
    pe: float | None,
    pb: float | None,
    roe_value: float | None,
    ebit_margin_value: float | None,
) -> tuple[float | None, float | None, float | None, float | None]:
    if pe is not None and (pe < 0 or pe > 120):
        pe = None
    if pb is not None and (pb <= 0 or pb > 20):
        pb = None
    if roe_value is not None and (roe_value < -200 or roe_value > 200):
        roe_value = None
    if ebit_margin_value is not None and (ebit_margin_value < -200 or ebit_margin_value > 200):
        ebit_margin_value = None
    return pe, pb, roe_value, ebit_margin_value


def _growth(current: float | None, prev: float | None) -> float | None:
    if current is None or prev is None or prev == 0:
        return None
    return ((current / prev) - 1.0) * 100.0


def _linear_projection(points: list[tuple[int, float]], horizon_years: int = 3) -> dict[str, float] | None:
    if len(points) < 3:
        return None
    points = sorted(points, key=lambda x: x[0])
    ys_raw = np.array([p[1] for p in points], dtype=float)
    q_low, q_high = np.quantile(ys_raw, [0.05, 0.95])
    filtered = [(y, p) for y, p in zip(ys_raw, points, strict=False) if q_low <= y <= q_high]
    if len(filtered) >= 3:
        ys = np.array([f[0] for f in filtered], dtype=float)
        xs = np.array([f[1][0] for f in filtered], dtype=float)
    else:
        xs = np.array([p[0] for p in points], dtype=float)
        ys = ys_raw
    if np.allclose(ys, ys[0]):
        return {'next_1y': float(ys[-1]), 'next_3y': float(ys[-1])}
    slope, intercept = np.polyfit(xs, ys, 1)
    last_year = int(xs[-1])
    return {
        'next_1y': float(slope * (last_year + 1) + intercept),
        'next_3y': float(slope * (last_year + horizon_years) + intercept),
    }


def _cagr(points: list[tuple[int, float]]) -> float | None:
    if len(points) < 2:
        return None
    ordered = sorted(points, key=lambda x: x[0])
    y0, v0 = ordered[0]
    y1, v1 = ordered[-1]
    if v0 <= 0 or y1 <= y0:
        return None
    years = max(y1 - y0, 1)
    return ((v1 / v0) ** (1 / years) - 1.0) * 100.0


async def _latest_price(db: AsyncSession, company_id) -> float | None:
    q = select(PriceDaily.close).where(PriceDaily.company_id == company_id).order_by(PriceDaily.ts.desc()).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


async def _price_for_fiscal_year(db: AsyncSession, company_id, fiscal_year: int) -> float | None:
    year_end = datetime(fiscal_year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    q = (
        select(PriceDaily.close)
        .where(PriceDaily.company_id == company_id, PriceDaily.ts <= year_end)
        .order_by(PriceDaily.ts.desc())
        .limit(1)
    )
    return (await db.execute(q)).scalar_one_or_none()


def _aggregate_statement_rows(rowsets: list[list]) -> list:
    by_code: dict[str, dict[str, float | str]] = {}
    for rows in rowsets:
        for row in rows:
            code = str(row.line_code or '')
            key = _code_norm(code) or code
            if key not in by_code:
                by_code[key] = {'line_code': code, 'line_name': str(row.line_name or ''), 'value': 0.0}
            by_code[key]['value'] = float(by_code[key]['value']) + float(row.value)
    return [
        SimpleNamespace(line_code=v['line_code'], line_name=v['line_name'], value=v['value'])
        for v in by_code.values()
    ]


async def _quarterly_ttm_snapshot(repo: CompanyRepository, company_id, fiscal_year: int) -> dict | None:
    periods = await repo.list_period_ends(
        company_id=company_id,
        statement_type=StatementType.DRE,
        period_type='quarterly',
        up_to_year=fiscal_year,
        limit=4,
    )
    if len(periods) < 4:
        return None
    latest_period = periods[0]
    dre_sets = [await repo.get_financials_for_period_end(company_id, StatementType.DRE, p, period_type='quarterly') for p in periods]
    dfc_sets = [await repo.get_financials_for_period_end(company_id, StatementType.DFC, p, period_type='quarterly') for p in periods]
    bpa = await repo.get_financials_for_period_end(company_id, StatementType.BPA, latest_period, period_type='quarterly')
    bpp = await repo.get_financials_for_period_end(company_id, StatementType.BPP, latest_period, period_type='quarterly')
    if not any(dre_sets):
        return None
    return {
        'dre': _aggregate_statement_rows(dre_sets),
        'dfc': _aggregate_statement_rows(dfc_sets),
        'bpa': bpa,
        'bpp': bpp,
        'latest_period_end': latest_period,
        'ttm_window_quarters': len(periods),
    }


async def _shares_outstanding_from_fre(
    db: AsyncSession,
    company_id,
    fiscal_year: int | None = None,
) -> float | None:
    q = select(FreCapitalSocial).where(FreCapitalSocial.company_id == company_id)
    if fiscal_year is not None:
        q = q.where(FreCapitalSocial.fiscal_year <= fiscal_year)
    rows = (
        await db.execute(
            q.order_by(desc(FreCapitalSocial.fiscal_year), desc(FreCapitalSocial.data_referencia)).limit(50)
        )
    ).scalars().all()
    for row in rows:
        if row.quantidade_total_acoes is not None:
            value = float(row.quantidade_total_acoes)
            if value > 0:
                return value
        on = float(row.quantidade_acoes_ordinarias) if row.quantidade_acoes_ordinarias is not None else 0.0
        pn = float(row.quantidade_acoes_preferenciais) if row.quantidade_acoes_preferenciais is not None else 0.0
        total = on + pn
        if total > 0:
            return total
    return None


def _normalize_percent(value: float | None) -> float | None:
    if value is None:
        return None
    v = float(value)
    if abs(v) > 1000:
        v = v / 1_000_000.0
    elif abs(v) > 100:
        v = v / 100.0
    return v


def _holder_key(holder: object, cpf_cnpj: object) -> tuple[str, str]:
    h = ' '.join(str(holder or '').upper().split())
    c = ''.join(ch for ch in str(cpf_cnpj or '') if ch.isdigit())
    return (h, c)


def _holder_name(holder: object) -> str:
    return ' '.join(str(holder or '').upper().split())


def _choose_holder_percent(existing: float | None, candidate: float | None) -> float | None:
    """Prefer the smaller positive percentage when duplicated rows include synthetic 100% aggregates."""
    if candidate is None:
        return existing
    if existing is None:
        return candidate
    if candidate > 0 and existing > 0:
        return min(existing, candidate)
    return max(existing, candidate)


def _detect_monetary_scale(net_income: float | None, shares_outstanding: float | None, eps_reported: float | None) -> float:
    if net_income in (None, 0) or shares_outstanding in (None, 0) or eps_reported in (None, 0):
        return 1.0
    implied_eps = abs(float(net_income) / float(shares_outstanding))
    if implied_eps == 0:
        return 1.0
    ratio = abs(float(eps_reported)) / implied_eps
    for candidate in (1_000_000.0, 1_000.0):
        if 0.5 * candidate <= ratio <= 1.5 * candidate:
            return candidate
    return 1.0


async def _year_end_price_from_yahoo(symbol_root: str, fiscal_year: int) -> float | None:
    candidates = _yahoo_candidates(symbol_root)
    if not candidates:
        return None
    provider = YahooProvider(timeout=20.0)
    try:
        start = date(fiscal_year, 12, 1)
        end = date(fiscal_year + 1, 1, 15)
        for c in candidates:
            rows = await provider.fetch_prices(c, start=start, end=end)
            if rows:
                return float(rows[-1]['close'])
    finally:
        await provider.close()
    return None


def _yahoo_candidates(symbol: str) -> list[str]:
    s = symbol.upper().replace('.SA', '')
    if not s or s.startswith('CVM'):
        return []
    if s and s[-1].isdigit():
        root = s.rstrip('0123456789')
        return list(dict.fromkeys([f'{s}.SA', f'{root}3.SA', f'{root}4.SA', f'{root}11.SA']))
    return list(dict.fromkeys([f'{s}3.SA', f'{s}4.SA', f'{s}11.SA']))


async def _latest_price_with_fallback(db: AsyncSession, company_id, symbol: str) -> float | None:
    price = await _latest_price(db, company_id)
    if price is not None:
        return float(price)
    candidates = _yahoo_candidates(symbol)
    if not candidates:
        return None
    provider = YahooProvider(timeout=15.0)
    try:
        for c in candidates:
            payload = await provider.fetch_company_overview(c)
            if payload.get('last_price') is not None:
                return float(payload.get('last_price'))
    finally:
        await provider.close()
    return None


async def _indicators_for_company(
    repo: CompanyRepository,
    db: AsyncSession,
    company_id,
    fiscal_year: int,
    symbol_root: str | None = None,
    allow_yahoo_fallback: bool = False,
    period_type: str = 'annual',
) -> dict[str, dict[str, float | None]]:
    valuation_basis = 'annual'
    valuation_source_period_end: datetime | None = None
    ttm_window_quarters: int | None = None
    if period_type == 'quarterly':
        current = await _quarterly_ttm_snapshot(repo, company_id, fiscal_year)
        prev = await _quarterly_ttm_snapshot(repo, company_id, fiscal_year - 1)
        if current:
            bpa = current['bpa']
            bpp = current['bpp']
            dre = current['dre']
            valuation_basis = 'ttm'
            valuation_source_period_end = current.get('latest_period_end')
            ttm_window_quarters = current.get('ttm_window_quarters')
        else:
            bpa = await repo.get_financials(company_id, StatementType.BPA, fiscal_year, period_type='quarterly')
            bpp = await repo.get_financials(company_id, StatementType.BPP, fiscal_year, period_type='quarterly')
            dre = await repo.get_financials(company_id, StatementType.DRE, fiscal_year, period_type='quarterly')
            valuation_basis = 'quarterly'
            latest_period = await repo.get_latest_period_end(company_id, StatementType.DRE, fiscal_year, period_type='quarterly')
            valuation_source_period_end = latest_period
            ttm_window_quarters = None
        if prev:
            bpa_prev = prev['bpa']
            bpp_prev = prev['bpp']
            dre_prev = prev['dre']
        else:
            bpa_prev = await repo.get_financials(company_id, StatementType.BPA, fiscal_year - 1, period_type='quarterly')
            bpp_prev = await repo.get_financials(company_id, StatementType.BPP, fiscal_year - 1, period_type='quarterly')
            dre_prev = await repo.get_financials(company_id, StatementType.DRE, fiscal_year - 1, period_type='quarterly')
    else:
        bpa = await repo.get_financials(company_id, StatementType.BPA, fiscal_year, period_type='annual')
        bpa_prev = await repo.get_financials(company_id, StatementType.BPA, fiscal_year - 1, period_type='annual')
        bpp = await repo.get_financials(company_id, StatementType.BPP, fiscal_year, period_type='annual')
        bpp_prev = await repo.get_financials(company_id, StatementType.BPP, fiscal_year - 1, period_type='annual')
        dre = await repo.get_financials(company_id, StatementType.DRE, fiscal_year, period_type='annual')
        dre_prev = await repo.get_financials(company_id, StatementType.DRE, fiscal_year - 1, period_type='annual')

    revenue = _line_value(dre, ('301', '3.01')) or 0.0
    revenue_prev = _line_value(dre_prev, ('301', '3.01')) or 0.0
    ebit = _line_value(dre, ('305', '3.05')) or 0.0
    ebit_prev = _line_value(dre_prev, ('305', '3.05')) or 0.0
    # Prefer controlling income (3.11.01). Fallback only if consolidated total (3.11) exists.
    net_income = _line_value(dre, ('31101', '3.11.01'))
    if net_income is None:
        ni_total = _line_value(dre, ('311', '3.11'))
        if ni_total is not None:
            ni_nci = _line_value(dre, ('31102', '3.11.02')) or 0.0
            net_income = ni_total - ni_nci
    net_income_prev = _line_value(dre_prev, ('31101', '3.11.01'))
    if net_income_prev is None:
        ni_total_prev = _line_value(dre_prev, ('311', '3.11'))
        if ni_total_prev is not None:
            ni_nci_prev = _line_value(dre_prev, ('31102', '3.11.02')) or 0.0
            net_income_prev = ni_total_prev - ni_nci_prev
    equity_total = _line_value(bpp, ('203', '2.03')) or 0.0
    non_controlling = _line_value(bpp, ('20309', '2.03.09')) or 0.0
    equity = equity_total - non_controlling if equity_total else 0.0
    equity_prev_total = _line_value(bpp_prev, ('203', '2.03')) or 0.0
    non_controlling_prev = _line_value(bpp_prev, ('20309', '2.03.09')) or 0.0
    equity_prev = equity_prev_total - non_controlling_prev if equity_prev_total else 0.0
    debt_gross = (_line_value(bpp, ('20104', '2.01.04')) or 0.0) + (_line_value(bpp, ('20201', '2.02.01')) or 0.0)
    debt_gross_prev = (_line_value(bpp_prev, ('20104', '2.01.04')) or 0.0) + (_line_value(bpp_prev, ('20201', '2.02.01')) or 0.0)
    current_assets = _line_value(bpa, ('101', '1.01')) or 0.0
    current_liabilities = _line_value(bpp, ('201', '2.01')) or 0.0
    total_assets = _line_value(bpa, ('1', '1.00')) or 0.0
    cash = _line_value(bpa, ('10101', '1.01.01')) or 0.0
    cash_prev = _line_value(bpa_prev, ('10101', '1.01.01')) or 0.0
    eps_reported = _normalize_reported_eps(_line_value(dre, ('3990102', '3990202', '3990101', '3990201', '3.99.01.02', '3.99.02.02')))

    shares_outstanding = await _shares_outstanding_from_fre(db, company_id)
    yahoo_payload: dict[str, object] = {}
    if shares_outstanding is None and eps_reported and net_income and eps_reported != 0:
        shares_outstanding = abs(net_income / eps_reported)
    if allow_yahoo_fallback and symbol_root:
        provider = YahooProvider(timeout=4.0)
        try:
            for c in _yahoo_candidates(symbol_root)[:2]:
                payload = await provider.fetch_company_overview(c)
                if payload.get('last_price') is not None or payload.get('shares_outstanding') is not None:
                    yahoo_payload = payload
                    if payload.get('last_price') is not None:
                        market_price = float(payload.get('last_price'))
                    break
        finally:
            await provider.close()
    if shares_outstanding is None and yahoo_payload.get('shares_outstanding') is not None:
        try:
            yahoo_shares = float(yahoo_payload.get('shares_outstanding'))
            if yahoo_shares > 0:
                shares_outstanding = yahoo_shares
        except Exception:
            pass
    if net_income is None and eps_reported is not None and shares_outstanding and shares_outstanding > 0:
        net_income = eps_reported * shares_outstanding

    money_scale = _detect_monetary_scale(net_income, shares_outstanding, eps_reported)
    if money_scale != 1.0:
        revenue *= money_scale
        revenue_prev *= money_scale
        ebit *= money_scale
        ebit_prev *= money_scale
        net_income *= money_scale
        net_income_prev *= money_scale
        equity *= money_scale
        equity_prev *= money_scale
        debt_gross *= money_scale
        debt_gross_prev *= money_scale
        current_assets *= money_scale
        current_liabilities *= money_scale
        total_assets *= money_scale
        cash *= money_scale
        cash_prev *= money_scale

    eps = _safe_div(net_income, shares_outstanding)
    book_value_per_share = _safe_div(equity, shares_outstanding)
    market_price = float(yahoo_payload.get('last_price')) if allow_yahoo_fallback and yahoo_payload.get('last_price') is not None else None
    if market_price is None:
        market_price = await _price_for_fiscal_year(db, company_id, fiscal_year)
    if market_price is None:
        market_price = await _latest_price(db, company_id)
    if market_price is None and allow_yahoo_fallback:
        market_price = await _year_end_price_from_yahoo(symbol_root or '', fiscal_year)
        if market_price is None:
            market_price = await _latest_price_with_fallback(db, company_id, symbol_root or '')
    pe = _safe_div(market_price, eps)
    pb = _safe_div(market_price, book_value_per_share)

    tax_pre = _line_value(dre, ('307', '3.07')) or 0.0
    tax_expense = _line_value(dre, ('308', '3.08')) or 0.0
    # Effective tax rate T = -tax_expense / pre-tax-profit when tax_expense is negative.
    tax_rate = None
    if tax_pre != 0:
        tax_rate = min(max((-tax_expense) / tax_pre, 0.0), 1.0)
    nopat = ebit * (1.0 - tax_rate) if tax_rate is not None else None

    net_debt = debt_gross - cash
    net_debt_prev = debt_gross_prev - cash_prev
    market_cap = (market_price * shares_outstanding) if market_price is not None and shares_outstanding is not None else None
    if equity and market_cap and equity > 0 and (market_cap / equity) > 100:
        # Balance sheet likely reported in thousands; normalize to BRL units.
        equity *= 1000.0
        equity_prev *= 1000.0
        total_assets *= 1000.0
        current_assets *= 1000.0
        current_liabilities *= 1000.0
        debt_gross *= 1000.0
        debt_gross_prev *= 1000.0
        cash *= 1000.0
        cash_prev *= 1000.0
        net_debt = debt_gross - cash
        net_debt_prev = debt_gross_prev - cash_prev
        market_cap = (market_price * shares_outstanding) if market_price is not None and shares_outstanding is not None else None
        book_value_per_share = _safe_div(equity, shares_outstanding)
        pb = _safe_div(market_price, book_value_per_share)
    enterprise_value = (market_cap + net_debt) if market_cap is not None else None
    invested_capital_initial = (equity_prev if equity_prev else 0.0) + net_debt_prev
    invested_capital_final = (equity if equity else 0.0) + net_debt
    invested_capital_avg = None
    if invested_capital_initial and invested_capital_final:
        invested_capital_avg = (invested_capital_initial + invested_capital_final) / 2.0
    roic_percent = _safe_div(nopat, invested_capital_initial) * 100.0 if nopat is not None and invested_capital_initial != 0 else None
    roic_avg_percent = _safe_div(nopat, invested_capital_avg) * 100.0 if nopat is not None and invested_capital_avg else None

    equity_initial = equity_prev if equity_prev else None
    equity_avg = ((equity + equity_prev) / 2.0) if equity and equity_prev else None
    roe_initial_percent = _pct(roe(net_income, equity_initial or 0.0)) if (equity_initial and net_income is not None) else None
    roe_avg_percent = _pct(roe(net_income, equity_avg or 0.0)) if (equity_avg and net_income is not None) else None

    dep_amort = _line_value(dre, ('70401', '7.04.01'))
    if dep_amort is not None and money_scale != 1.0:
        dep_amort *= money_scale
    ebitda = None
    if dep_amort is not None:
        ebitda = ebit + abs(dep_amort)
    ebitda_margin_percent = _safe_div(ebitda, revenue) * 100.0 if ebitda is not None and revenue else None
    financial_leverage = _safe_div(total_assets, equity)

    return {
        'meta': {
            'period_type': period_type,
            'valuation_basis': valuation_basis,
            'valuation_source_period_end': valuation_source_period_end.isoformat() if valuation_source_period_end else None,
            'ttm_window_quarters': ttm_window_quarters,
        },
        'profitability': {
            'roe_percent': roe_initial_percent,
            'roe_avg_percent': roe_avg_percent,
            'roic_percent': roic_percent,
            'roic_avg_percent': roic_avg_percent,
            'ebit_margin_percent': _pct(ebit_margin(ebit, revenue)),
            'ebitda_margin_percent': ebitda_margin_percent,
            'net_margin_percent': _safe_div(net_income, revenue) * 100.0 if revenue else None,
        },
        'growth': {
            'revenue_yoy_percent': _growth(revenue, revenue_prev),
            'ebit_yoy_percent': _growth(ebit, ebit_prev),
            'net_income_yoy_percent': _growth(net_income, net_income_prev),
        },
        'leverage': {
            'current_ratio': current_ratio(current_assets, current_liabilities),
            'debt_to_equity': debt_to_equity(debt_gross, equity),
            'financial_leverage': financial_leverage,
        },
        'valuation': {
            'market_price': market_price,
            'shares_outstanding': shares_outstanding,
            'market_cap': market_cap,
            'enterprise_value': enterprise_value,
            'eps': eps,
            'book_value_per_share': book_value_per_share,
            'pe': pe,
            'pb': pb,
        },
    }


@router.get('/{symbol}/ratios/{fiscal_year}')
async def get_ratios(
    symbol: str,
    fiscal_year: int,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    bpa = await repo.get_financials(company.id, StatementType.BPA, fiscal_year)
    bpp = await repo.get_financials(company.id, StatementType.BPP, fiscal_year)
    bpp_prev = await repo.get_financials(company.id, StatementType.BPP, fiscal_year - 1)
    dre = await repo.get_financials(company.id, StatementType.DRE, fiscal_year)

    ni_total = _line_value(dre, ('311', '3.11')) or 0.0
    ni_nci = _line_value(dre, ('31102', '3.11.02')) or 0.0
    net_income_controlling = ni_total - ni_nci
    eq_prev_total = _line_value(bpp_prev, ('203', '2.03')) or 0.0
    eq_prev_nci = _line_value(bpp_prev, ('20309', '2.03.09')) or 0.0
    equity_initial = eq_prev_total - eq_prev_nci
    eq_end_total = _line_value(bpp, ('203', '2.03')) or 0.0
    eq_end_nci = _line_value(bpp, ('20309', '2.03.09')) or 0.0
    equity_end = eq_end_total - eq_end_nci

    result = {
        'current_ratio': current_ratio(_lookup(bpa, '1.01'), _lookup(bpp, '2.01')),
        'debt_to_equity': debt_to_equity(_lookup(bpp, '2.01.04') + _lookup(bpp, '2.02.01'), equity_end),
        'roe': _pct(roe(net_income_controlling, equity_initial)),
        'ebit_margin': _pct(ebit_margin(_lookup(dre, '3.05'), _lookup(dre, '3.01'))),
    }
    return result


async def _ratios_for_company(repo: CompanyRepository, company_id, fiscal_year: int) -> dict[str, float | None]:
    bpa = await repo.get_financials(company_id, StatementType.BPA, fiscal_year)
    bpp = await repo.get_financials(company_id, StatementType.BPP, fiscal_year)
    bpp_prev = await repo.get_financials(company_id, StatementType.BPP, fiscal_year - 1)
    dre = await repo.get_financials(company_id, StatementType.DRE, fiscal_year)
    if not bpp and not dre and not bpa:
        return {'roe': None, 'debt_to_equity': None, 'ebit_margin': None}

    ni_total = _line_value(dre, ('311', '3.11')) or 0.0
    ni_nci = _line_value(dre, ('31102', '3.11.02')) or 0.0
    net_income_controlling = ni_total - ni_nci
    eq_prev_total = _line_value(bpp_prev, ('203', '2.03')) or 0.0
    eq_prev_nci = _line_value(bpp_prev, ('20309', '2.03.09')) or 0.0
    equity_initial = eq_prev_total - eq_prev_nci
    eq_end_total = _line_value(bpp, ('203', '2.03')) or 0.0
    eq_end_nci = _line_value(bpp, ('20309', '2.03.09')) or 0.0
    equity_end = eq_end_total - eq_end_nci

    return {
        'roe': _pct(roe(net_income_controlling, equity_initial)),
        'debt_to_equity': debt_to_equity(_lookup(bpp, '2.01.04') + _lookup(bpp, '2.02.01'), equity_end),
        'ebit_margin': _pct(ebit_margin(_lookup(dre, '3.05'), _lookup(dre, '3.01'))),
    }


async def _beta_for_symbol(symbol: str, period: str, provider: YahooProvider) -> dict | None:
    days_map = {'1y': 365, '3y': 3 * 365, '5y': 5 * 365, '10y': 10 * 365}
    days = days_map.get(period, 365)
    end_date = datetime.now(timezone.utc).date() + timedelta(days=1)
    start_date = end_date - timedelta(days=days)

    asset = await provider.fetch_prices(symbol, start=start_date, end=end_date)
    bench = await provider.fetch_prices('^BVSP', start=start_date, end=end_date)
    if not asset or not bench:
        # Last fallback for beta only (keeps other endpoints fast).
        try:
            import contextlib
            import io
            import yfinance as yf

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                adf = yf.download(symbol, start=start_date.isoformat(), end=end_date.isoformat(), interval='1d', progress=False, auto_adjust=False)
                bdf = yf.download('^BVSP', start=start_date.isoformat(), end=end_date.isoformat(), interval='1d', progress=False, auto_adjust=False)
            if adf is None or adf.empty or bdf is None or bdf.empty:
                return None
            asset = [{'ts': idx.to_pydatetime().replace(tzinfo=timezone.utc), 'close': float(row['Close'])} for idx, row in adf.iterrows() if row.get('Close') is not None]
            bench = [{'ts': idx.to_pydatetime().replace(tzinfo=timezone.utc), 'close': float(row['Close'])} for idx, row in bdf.iterrows() if row.get('Close') is not None]
        except Exception:
            return None
    if not asset or not bench:
        return None

    asset_map = {p['ts'].date().isoformat(): float(p['close']) for p in asset if p.get('close') is not None}
    bench_map = {p['ts'].date().isoformat(): float(p['close']) for p in bench if p.get('close') is not None}
    dates = sorted(set(asset_map.keys()) & set(bench_map.keys()))
    if len(dates) < 30:
        return None

    asset_prices = np.array([asset_map[d] for d in dates], dtype=float)
    bench_prices = np.array([bench_map[d] for d in dates], dtype=float)
    asset_ret = np.diff(asset_prices) / asset_prices[:-1]
    bench_ret = np.diff(bench_prices) / bench_prices[:-1]
    if len(asset_ret) < 30:
        return None

    cov = np.cov(asset_ret, bench_ret)
    beta = float(cov[0, 1] / cov[1, 1]) if cov[1, 1] != 0 else None
    corr = float(np.corrcoef(asset_ret, bench_ret)[0, 1]) if len(asset_ret) > 1 else None
    vol_daily = float(np.std(asset_ret, ddof=1) * 100.0) if len(asset_ret) > 1 else None
    vol_annual = float(vol_daily * np.sqrt(252.0)) if vol_daily is not None else None
    if beta is None:
        return None
    return {
        'beta': round(beta, 4),
        'correlation': round(corr, 4) if corr is not None else None,
        'vol_daily_percent': round(vol_daily, 4) if vol_daily is not None else None,
        'vol_annual_percent': round(vol_annual, 4) if vol_annual is not None else None,
        'days': len(asset_ret),
    }


async def _beta_from_local_proxy_benchmark(db: AsyncSession, company_id, period: str) -> dict | None:
    days_map = {'1y': 365, '3y': 3 * 365, '5y': 5 * 365, '10y': 10 * 365}
    days = days_map.get(period, 365)
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=days)

    asset_rows = (
        await db.execute(
            select(PriceDaily.ts, PriceDaily.close)
            .where(PriceDaily.company_id == company_id, PriceDaily.ts >= start_date, PriceDaily.ts <= end_date)
            .order_by(PriceDaily.ts.asc())
        )
    ).all()
    if len(asset_rows) < 40:
        return None

    proxy_roots = ['VALE', 'ITUB', 'BBDC', 'ABEV', 'WEGE', 'BBAS']
    proxy_ids = (
        await db.execute(select(Company.id).where(Company.symbol_root.in_(proxy_roots)))
    ).scalars().all()
    if not proxy_ids:
        return None

    proxy_rows = (
        await db.execute(
            select(PriceDaily.company_id, PriceDaily.ts, PriceDaily.close)
            .where(PriceDaily.company_id.in_(proxy_ids), PriceDaily.ts >= start_date, PriceDaily.ts <= end_date)
            .order_by(PriceDaily.company_id.asc(), PriceDaily.ts.asc())
        )
    ).all()
    if not proxy_rows:
        return None

    asset_map = {ts.date().isoformat(): float(close) for ts, close in asset_rows if close is not None}
    if len(asset_map) < 40:
        return None

    by_proxy: dict[str, dict[str, float]] = {}
    for pid, ts, close in proxy_rows:
        if close is None:
            continue
        key = str(pid)
        by_proxy.setdefault(key, {})
        by_proxy[key][ts.date().isoformat()] = float(close)

    bench_ret_by_day: dict[str, list[float]] = {}
    for _pid, series in by_proxy.items():
        dates = sorted(series.keys())
        for i in range(1, len(dates)):
            d0, d1 = dates[i - 1], dates[i]
            p0, p1 = series[d0], series[d1]
            if p0 > 0:
                bench_ret_by_day.setdefault(d1, []).append((p1 / p0) - 1.0)
    bench_map = {d: float(np.mean(v)) for d, v in bench_ret_by_day.items() if len(v) >= 2}
    if len(bench_map) < 40:
        return None

    dates = sorted(set(asset_map.keys()) & set(bench_map.keys()))
    if len(dates) < 40:
        return None

    asset_ret: list[float] = []
    bench_ret: list[float] = []
    for i in range(1, len(dates)):
        d0, d1 = dates[i - 1], dates[i]
        p0, p1 = asset_map[d0], asset_map[d1]
        if p0 <= 0:
            continue
        asset_ret.append((p1 / p0) - 1.0)
        bench_ret.append(bench_map[d1])
    if len(asset_ret) < 30:
        return None

    asset_arr = np.array(asset_ret, dtype=float)
    bench_arr = np.array(bench_ret, dtype=float)
    cov = np.cov(asset_arr, bench_arr)
    if cov[1, 1] == 0:
        return None
    beta = float(cov[0, 1] / cov[1, 1])
    corr = float(np.corrcoef(asset_arr, bench_arr)[0, 1]) if len(asset_arr) > 1 else None
    vol_daily = float(np.std(asset_arr, ddof=1) * 100.0) if len(asset_arr) > 1 else None
    vol_annual = float(vol_daily * np.sqrt(252.0)) if vol_daily is not None else None
    return {
        'beta': round(beta, 4),
        'correlation': round(corr, 4) if corr is not None else None,
        'vol_daily_percent': round(vol_daily, 4) if vol_daily is not None else None,
        'vol_annual_percent': round(vol_annual, 4) if vol_annual is not None else None,
        'days': len(asset_arr),
        'benchmark': 'LOCAL_B3_PROXY',
    }


async def _sector_metric_set(
    repo: CompanyRepository,
    db: AsyncSession,
    company_id,
    fiscal_year: int,
    symbol_root: str,
    lookback_years: int = 5,
    allow_yahoo_fallback: bool = False,
    period_type: str = 'annual',
) -> dict[str, float | None]:
    if period_type == 'quarterly':
        current = await _quarterly_ttm_snapshot(repo, company_id, fiscal_year)
        if current:
            bpa = current['bpa']
            bpp = current['bpp']
            dre = current['dre']
        else:
            bpa = await repo.get_financials(company_id, StatementType.BPA, fiscal_year, period_type='quarterly')
            bpp = await repo.get_financials(company_id, StatementType.BPP, fiscal_year, period_type='quarterly')
            dre = await repo.get_financials(company_id, StatementType.DRE, fiscal_year, period_type='quarterly')
    else:
        bpa = await repo.get_financials(company_id, StatementType.BPA, fiscal_year, period_type='annual')
        bpp = await repo.get_financials(company_id, StatementType.BPP, fiscal_year, period_type='annual')
        dre = await repo.get_financials(company_id, StatementType.DRE, fiscal_year, period_type='annual')
    if not bpa and not bpp and not dre:
        return {}

    revenue = _line_value(dre, ('301', '3.01')) or 0.0
    gross_profit = _line_value(dre, ('303', '3.03')) or 0.0
    ebit = _line_value(dre, ('305', '3.05')) or 0.0
    financial_debt_result = _line_value(dre, ('30602', '3.06.02'))
    net_income_total = _line_value(dre, ('311', '3.11')) or 0.0
    minority_interest = _line_value(dre, ('31102', '3.11.02')) or 0.0
    adjusted_net_income = None
    if _line_value(dre, ('31101', '3.11.01')) is not None:
        adjusted_net_income = _line_value(dre, ('31101', '3.11.01'))
    else:
        net_income_total = _line_value(dre, ('311', '3.11'))
        if net_income_total is not None:
            adjusted_net_income = net_income_total - minority_interest

    total_assets = _line_value(bpa, ('1', '1.00')) or 0.0
    current_assets = _line_value(bpa, ('101', '1.01')) or 0.0
    cash = _line_value(bpa, ('10101', '1.01.01')) or 0.0

    # Codes aligned to your legacy formulas, with fallbacks for current canonical mapping.
    st_loans = _line_value(bpp, ('2010401', '2.01.04.01')) or 0.0
    st_deb = _line_value(bpp, ('2010402', '2.01.04.02')) or 0.0
    st_lease = _line_value(bpp, ('2010403', '2.01.04.03')) or 0.0
    lt_loans = _line_value(bpp, ('2020101', '2020401', '2.02.04.01', '2.02.01.01')) or 0.0
    lt_deb = _line_value(bpp, ('2020102', '2020402', '2.02.04.02', '2.02.01.02')) or 0.0
    lt_lease = _line_value(bpp, ('2020103', '2020403', '2.02.04.03', '2.02.01.03')) or 0.0

    short_term_debt = st_loans + st_deb + st_lease
    long_term_debt = lt_loans + lt_deb + lt_lease
    total_debt = short_term_debt + long_term_debt
    net_debt = total_debt - cash

    total_liabilities_reported = _line_value(bpp, ('2', '2.00')) or 0.0
    current_liabilities = _line_value(bpp, ('201', '2.01')) or 0.0
    equity_raw = _line_value(bpp, ('203', '2.03')) or 0.0
    equity_nci = _line_value(bpp, ('20309', '2.03.09')) or 0.0
    equity = equity_raw - equity_nci

    dep_amort = _line_value(dre, ('70401', '7.04.01'))
    ebitda = ebit - dep_amort if dep_amort is not None else None

    groups = await _indicators_for_company(
        repo,
        db,
        company_id,
        fiscal_year,
        symbol_root,
        allow_yahoo_fallback=allow_yahoo_fallback,
        period_type=period_type,
    )
    valuation = groups.get('valuation', {})
    market_price = valuation.get('market_price')

    eps_reported = _normalize_reported_eps(_line_value(dre, ('3990102', '3990202', '3990101', '3990201', '3.99.01.02', '3.99.02.02')))
    shares_outstanding = await _shares_outstanding_from_fre(db, company_id)
    dividend_yield = None
    if shares_outstanding is None and eps_reported is not None and eps_reported != 0 and adjusted_net_income:
        shares_outstanding = abs(adjusted_net_income / eps_reported)
    if shares_outstanding is None and valuation.get('eps') not in (None, 0):
        shares_outstanding = _safe_div(adjusted_net_income, valuation.get('eps'))
    if shares_outstanding is None and allow_yahoo_fallback:
        # Last fallback only for base company to avoid rate-limit on peer scans.
        provider = YahooProvider(timeout=10.0)
        try:
            for c in _yahoo_candidates(symbol_root):
                info = await provider.fetch_company_overview(c)
                if info.get('shares_outstanding'):
                    shares_outstanding = float(info.get('shares_outstanding'))
                    if market_price is None and info.get('last_price') is not None:
                        market_price = float(info.get('last_price'))
                    trailing_rate = info.get('trailing_annual_dividend_rate')
                    if trailing_rate is not None and market_price not in (None, 0):
                        dividend_yield = (float(trailing_rate) / float(market_price)) * 100.0
                    else:
                        dy = info.get('dividend_yield')
                        dividend_yield = (float(dy) * 100.0) if dy is not None else None
                    break
        finally:
            await provider.close()
    if adjusted_net_income is None and eps_reported is not None and shares_outstanding and shares_outstanding > 0:
        adjusted_net_income = eps_reported * shares_outstanding
    if adjusted_net_income is None:
        adjusted_net_income = 0.0

    money_scale = _detect_monetary_scale(adjusted_net_income, shares_outstanding, eps_reported)
    if money_scale != 1.0:
        revenue *= money_scale
        gross_profit *= money_scale
        ebit *= money_scale
        adjusted_net_income *= money_scale
        total_assets *= money_scale
        current_assets *= money_scale
        cash *= money_scale
        short_term_debt *= money_scale
        long_term_debt *= money_scale
        total_debt *= money_scale
        net_debt *= money_scale
        total_liabilities_reported *= money_scale
        current_liabilities *= money_scale
        equity_raw *= money_scale
        equity_nci *= money_scale
        equity *= money_scale
        if dep_amort is not None:
            dep_amort *= money_scale
    vpa = _safe_div(equity, shares_outstanding)
    lpa = _safe_div(adjusted_net_income, shares_outstanding)
    pe = _safe_div(market_price, lpa)
    pb = _safe_div(market_price, vpa)
    market_cap = (market_price * shares_outstanding) if market_price is not None and shares_outstanding is not None else None
    if equity and market_cap and equity > 0 and (market_cap / equity) > 100:
        equity *= 1000.0
        total_assets *= 1000.0
        current_assets *= 1000.0
        current_liabilities *= 1000.0
        short_term_debt *= 1000.0
        long_term_debt *= 1000.0
        total_debt *= 1000.0
        net_debt *= 1000.0
        vpa = _safe_div(equity, shares_outstanding)
        pb = _safe_div(market_price, vpa)
        market_cap = (market_price * shares_outstanding) if market_price is not None and shares_outstanding is not None else None
    enterprise_value = market_cap + net_debt if market_cap is not None else None

    rev_points: list[tuple[int, float]] = []
    ni_points: list[tuple[int, float]] = []
    for year in range(max(2010, fiscal_year - lookback_years + 1), fiscal_year + 1):
        if period_type == 'quarterly':
            y_snapshot = await _quarterly_ttm_snapshot(repo, company_id, year)
            y_dre = y_snapshot['dre'] if y_snapshot else []
        else:
            y_dre = await repo.get_financials(company_id, StatementType.DRE, year, period_type='annual')
        if not y_dre:
            continue
        y_rev = _line_value(y_dre, ('301', '3.01'))
        y_ni = (_line_value(y_dre, ('311', '3.11')) or 0.0) - (_line_value(y_dre, ('31102', '3.11.02')) or 0.0)
        if y_rev and y_rev > 0:
            rev_points.append((year, y_rev))
        if y_ni and y_ni > 0:
            ni_points.append((year, y_ni))

    revenue_cagr_5y = _cagr(rev_points)
    earnings_cagr_5y = _cagr(ni_points)
    peg = _safe_div(pe, earnings_cagr_5y) if pe is not None and earnings_cagr_5y is not None and earnings_cagr_5y > 0 else None
    liabilities_ex_equity = (total_liabilities_reported - equity) if total_liabilities_reported else None

    return {
        # Endividamento
        'net_debt_to_equity': _safe_div(net_debt, equity),
        'net_debt_to_ebit': _safe_div(net_debt, ebit),
        'equity_to_assets': _safe_div(equity, total_assets),
        'liabilities_to_assets': _safe_div(liabilities_ex_equity, total_assets),
        'current_ratio': current_ratio(current_assets, current_liabilities),
        # Eficiência
        'gross_margin_percent': _pct(_safe_div(gross_profit, revenue)),
        'ebit_margin_percent': _pct(_safe_div(ebit, revenue)),
        'net_margin_percent': _pct(_safe_div(adjusted_net_income, revenue)),
        # Rentabilidade
        'roe_percent': _pct(_safe_div(adjusted_net_income, equity)),
        'roa_percent': _pct(_safe_div(adjusted_net_income, total_assets)),
        'roic_percent': _pct(_safe_div(ebit, total_liabilities_reported)),
        'asset_turnover': _safe_div(revenue, total_assets),
        # Crescimento
        'revenue_cagr_5y_percent': revenue_cagr_5y,
        'earnings_cagr_5y_percent': earnings_cagr_5y,
        # Valuation
        'dividend_yield_percent': dividend_yield,
        'market_price': market_price,
        'shares_outstanding': shares_outstanding,
        'market_cap': market_cap,
        'enterprise_value': enterprise_value,
        'pe': pe,
        'peg': peg,
        'book_value_per_share': vpa,
        'pb': pb,
        'ev_ebit': _safe_div(enterprise_value, ebit),
        'ev_ebitda': _safe_div(enterprise_value, ebitda) if ebitda is not None else None,
        'price_ebit': _safe_div(market_cap, ebit),
        'price_ebitda': _safe_div(market_cap, ebitda) if ebitda is not None else None,
        'price_to_assets': _safe_div(market_cap, total_assets),
        'eps': lpa,
        'psr': _safe_div(market_cap, revenue),
        'financial_debt_result': financial_debt_result,
    }


@router.get('/{symbol}/valuation/{fiscal_year}', response_model=ValuationSummaryResponse)
async def get_company_valuation(
    symbol: str,
    fiscal_year: int,
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    summary = await compute_company_valuation_summary(db, symbol, fiscal_year, period_type=period_type)
    if not summary:
        raise ProblemException(404, 'Not Found', f'Valuation inputs unavailable for {symbol} in {fiscal_year}')
    return ValuationSummaryResponse(**summary.__dict__)


@router.get('/{symbol}/indicators/{fiscal_year}', response_model=IndicatorsResponse)
async def get_company_indicators(
    symbol: str,
    fiscal_year: int,
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    groups = await _indicators_for_company(
        repo,
        db,
        company.id,
        fiscal_year,
        company.symbol_root,
        allow_yahoo_fallback=True,
        period_type=period_type,
    )
    return IndicatorsResponse(
        symbol=company.symbol_root,
        fiscal_year=fiscal_year,
        period_type=period_type,
        valuation_basis=(groups.get('meta') or {}).get('valuation_basis'),  # type: ignore[arg-type]
        valuation_source_period_end=(groups.get('meta') or {}).get('valuation_source_period_end'),  # type: ignore[arg-type]
        ttm_window_quarters=(groups.get('meta') or {}).get('ttm_window_quarters'),  # type: ignore[arg-type]
        profitability=groups['profitability'],
        growth=groups['growth'],
        leverage=groups['leverage'],
        valuation=groups['valuation'],
    )


@router.get('/{symbol}/beta')
async def get_company_beta(
    symbol: str,
    period: str = Query(default='1y'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    provider = YahooProvider(timeout=20.0)
    try:
        candidates = _yahoo_candidates(company.symbol_root)
        if not candidates:
            raise ProblemException(404, 'Not Found', 'No valid ticker candidates for beta calculation')
        selected_ticker = None
        metrics = None
        for ticker in candidates:
            metrics = await _beta_for_symbol(ticker, period, provider)
            if metrics:
                selected_ticker = ticker
                break
    finally:
        await provider.close()

    if not metrics:
        metrics = await _beta_from_local_proxy_benchmark(db, company.id, period)
        if not metrics:
            raise ProblemException(404, 'Not Found', f'Unable to compute beta for {symbol} in period {period}')

    return {
        'symbol': company.symbol_root,
        'ticker': selected_ticker,
        'period': period,
        'beta': metrics['beta'],
        'correlation': metrics['correlation'],
        'vol_daily_percent': metrics['vol_daily_percent'],
        'vol_annual_percent': metrics['vol_annual_percent'],
        'sample_days': metrics['days'],
        'last_update': datetime.now(timezone.utc).isoformat(),
    }


@router.get('/universe/valuations/{fiscal_year}', response_model=CursorPage)
async def get_universe_valuations(
    fiscal_year: int,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    items = []
    fetch_cursor = cursor
    next_cursor = None
    attempts = 0

    while len(items) < limit and attempts < 10:
        companies, fetch_next_cursor = await repo.list_companies(cursor=fetch_cursor, limit=limit)
        if not companies:
            next_cursor = None
            break

        for company in companies:
            summary = await compute_company_valuation_summary(db, company.symbol_root, fiscal_year)
            if not summary:
                continue
            items.append(ValuationSummaryResponse(**summary.__dict__).model_dump())
            if len(items) >= limit:
                break

        next_cursor = fetch_next_cursor
        if not fetch_next_cursor:
            break
        fetch_cursor = fetch_next_cursor
        attempts += 1

    return CursorPage(items=items, next_cursor=next_cursor)


@router.get('/{symbol}/peers/{fiscal_year}', response_model=list[PeerComparisonRow])
async def get_peer_comparison(
    symbol: str,
    fiscal_year: int,
    limit: int = Query(default=10, ge=1, le=50),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    base_company = await repo.get_by_symbol(symbol)
    if not base_company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    companies, _ = await repo.list_companies(cursor=None, limit=500)
    peers = [c for c in companies if c.id != base_company.id and (c.sector == base_company.sector or c.industry == base_company.industry)]
    peers = peers[:limit]

    rows = []
    for company in peers:
        ratios = await _ratios_for_company(repo, company.id, fiscal_year)
        valuation = await compute_company_valuation_summary(db, company.symbol_root, fiscal_year)
        rows.append(
            PeerComparisonRow(
                symbol=company.symbol_root,
                company_name=company.legal_name,
                sector=company.sector,
                roe=ratios['roe'],
                debt_to_equity=ratios['debt_to_equity'],
                ebit_margin=ratios['ebit_margin'],
                dcf_upside_percent=valuation.dcf_upside_percent if valuation else None,
            )
        )
    return rows


@router.get('/screener/{fiscal_year}', response_model=CursorPage)
async def run_screener(
    fiscal_year: int,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    min_roe: float | None = Query(default=None),
    max_roe: float | None = Query(default=None),
    max_debt_to_equity: float | None = Query(default=None),
    min_debt_to_equity: float | None = Query(default=None),
    min_ebit_margin: float | None = Query(default=None),
    max_ebit_margin: float | None = Query(default=None),
    sector: str | None = Query(default=None),
    min_pe: float | None = Query(default=None),
    max_pe: float | None = Query(default=None),
    min_pb: float | None = Query(default=None),
    max_pb: float | None = Query(default=None),
    min_dividend_yield: float | None = Query(default=None),
    max_dividend_yield: float | None = Query(default=None),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    companies, next_cursor = await repo.list_companies(cursor=cursor, limit=limit * 5)
    items = []
    for company in companies:
        if sector and str(company.sector or '').strip().upper() != sector.strip().upper():
            continue
        ratios = await _ratios_for_company(repo, company.id, fiscal_year)
        if min_roe is not None and (ratios['roe'] is None or ratios['roe'] < min_roe):
            continue
        if max_roe is not None and (ratios['roe'] is None or ratios['roe'] > max_roe):
            continue
        if min_debt_to_equity is not None and (ratios['debt_to_equity'] is None or ratios['debt_to_equity'] < min_debt_to_equity):
            continue
        if max_debt_to_equity is not None and (ratios['debt_to_equity'] is None or ratios['debt_to_equity'] > max_debt_to_equity):
            continue
        if min_ebit_margin is not None and (ratios['ebit_margin'] is None or ratios['ebit_margin'] < min_ebit_margin):
            continue
        if max_ebit_margin is not None and (ratios['ebit_margin'] is None or ratios['ebit_margin'] > max_ebit_margin):
            continue
        metric_set = await _sector_metric_set(
            repo=repo,
            db=db,
            company_id=company.id,
            fiscal_year=fiscal_year,
            symbol_root=company.symbol_root,
            lookback_years=5,
            allow_yahoo_fallback=False,
        )
        pe = metric_set.get('pe')
        pb = metric_set.get('pb')
        dy = metric_set.get('dividend_yield_percent')
        if min_pe is not None and (pe is None or pe < min_pe):
            continue
        if max_pe is not None and (pe is None or pe > max_pe):
            continue
        if min_pb is not None and (pb is None or pb < min_pb):
            continue
        if max_pb is not None and (pb is None or pb > max_pb):
            continue
        if min_dividend_yield is not None and (dy is None or dy < min_dividend_yield):
            continue
        if max_dividend_yield is not None and (dy is None or dy > max_dividend_yield):
            continue
        valuation = await compute_company_valuation_summary(db, company.symbol_root, fiscal_year)
        items.append(
            ScreenerRow(
                symbol=company.symbol_root,
                company_name=company.legal_name,
                sector=company.sector,
                roe=ratios['roe'],
                debt_to_equity=ratios['debt_to_equity'],
                ebit_margin=ratios['ebit_margin'],
                dcf_upside_percent=valuation.dcf_upside_percent if valuation else None,
            ).model_dump()
        )
        if len(items) >= limit:
            break

    return CursorPage(items=items, next_cursor=next_cursor)


@router.get('/{symbol}/trading-comps/{fiscal_year}', response_model=list[TradingCompRow])
async def get_trading_comps(
    symbol: str,
    fiscal_year: int,
    limit: int = Query(default=8, ge=1, le=30),
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    base_company = await repo.get_by_symbol(symbol)
    if not base_company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    peer_slots = max(limit - 3, 0)
    peers = list(await repo.list_peers(base_company.id, base_company.sector, base_company.industry, limit=peer_slots))
    selected = [base_company] + peers

    group_sets = await asyncio.gather(
        *[
            _indicators_for_company(
                repo,
                db,
                company.id,
                fiscal_year,
                company.symbol_root,
                allow_yahoo_fallback=(company.id == base_company.id),
                period_type=period_type,
            )
            for company in selected
        ]
    )

    rows: list[TradingCompRow] = []
    for company, groups in zip(selected, group_sets, strict=False):
        profit = groups['profitability']
        val = groups['valuation']
        pe, pb, roe_val, ebit_margin_val = _sanitize_comp_metrics(
            val.get('pe'),
            val.get('pb'),
            profit.get('roe_percent'),
            profit.get('ebit_margin_percent'),
        )
        rows.append(
            TradingCompRow(
                symbol=company.symbol_root,
                company_name=company.legal_name,
                market_price=val.get('market_price'),
                eps=val.get('eps'),
                pe=pe,
                book_value_per_share=val.get('book_value_per_share'),
                pb=pb,
                roe=roe_val,
                ebit_margin=ebit_margin_val,
            )
        )

    if len(rows) > 1:
        industry_rows = rows[1:]
        rows.insert(
            1,
            TradingCompRow(
                symbol='IND AVG',
                company_name='Industry Average',
                market_price=None,
                eps=None,
                pe=_market_mean_metric('pe', [row.pe for row in industry_rows]),
                book_value_per_share=None,
                pb=_market_mean_metric('pb', [row.pb for row in industry_rows]),
                roe=_market_mean_metric('roe_percent', [row.roe for row in industry_rows]),
                ebit_margin=_market_mean_metric('ebit_margin_percent', [row.ebit_margin for row in industry_rows]),
            ),
        )

    market_sample, _ = await repo.list_companies(cursor=None, limit=30)
    market_selected = [company for company in market_sample if company.id not in {item.id for item in selected}][:12]
    if market_selected:
        market_groups = await asyncio.gather(
            *[
                _indicators_for_company(
                    repo,
                    db,
                    company.id,
                    fiscal_year,
                    company.symbol_root,
                    allow_yahoo_fallback=False,
                    period_type=period_type,
                )
                for company in market_selected
            ]
        )
        market_pes: list[float | None] = []
        market_pbs: list[float | None] = []
        market_roes: list[float | None] = []
        market_ebits: list[float | None] = []
        for groups in market_groups:
            pe, pb, roe_val, ebit_margin_val = _sanitize_comp_metrics(
                groups['valuation'].get('pe'),
                groups['valuation'].get('pb'),
                groups['profitability'].get('roe_percent'),
                groups['profitability'].get('ebit_margin_percent'),
            )
            market_pes.append(pe)
            market_pbs.append(pb)
            market_roes.append(roe_val)
            market_ebits.append(ebit_margin_val)
        rows.insert(
            2 if len(rows) > 1 and rows[1].symbol == 'IND AVG' else 1,
            TradingCompRow(
                symbol='MKT AVG',
                company_name='Market Average',
                market_price=None,
                eps=None,
                pe=_market_mean_metric('pe', market_pes),
                book_value_per_share=None,
                pb=_market_mean_metric('pb', market_pbs),
                roe=_market_mean_metric('roe_percent', market_roes),
                ebit_margin=_market_mean_metric('ebit_margin_percent', market_ebits),
            ),
        )

    return rows[:limit]


@router.get('/{symbol}/sector-analysis/{fiscal_year}')
async def get_sector_analysis(
    symbol: str,
    fiscal_year: int,
    limit: int = Query(default=12, ge=4, le=40),
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    base_company = await repo.get_by_symbol(symbol)
    if not base_company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    peers = list(await repo.list_peers(base_company.id, base_company.sector, base_company.industry, limit=max(limit - 1, 0)))
    selected = [base_company] + peers[: max(limit - 1, 0)]

    by_symbol: dict[str, dict[str, float | None]] = {}
    comps_rows: list[dict[str, object]] = []
    metric_sets = await asyncio.gather(
        *[
            _sector_metric_set(
                repo=repo,
                db=db,
                company_id=c.id,
                fiscal_year=fiscal_year,
                symbol_root=c.symbol_root,
                lookback_years=5,
                allow_yahoo_fallback=(c.id == base_company.id),
                period_type=period_type,
            )
            for c in selected
        ]
    )
    for c, metric_set in zip(selected, metric_sets, strict=False):
        by_symbol[c.symbol_root] = metric_set
        comps_rows.append(
            {
                'symbol': c.symbol_root,
                'company_name': c.legal_name,
                'sector': c.sector,
                'industry': c.industry,
                'metrics': metric_set,
            }
        )

    peer_symbols = [c.symbol_root for c in peers[: max(limit - 1, 0)]]

    metric_groups: list[tuple[str, list[tuple[str, str, str]]]] = [
        (
            'Indicadores de Endividamento',
            [
                ('net_debt_to_equity', 'Dívida Líquida / Patrimônio', 'ratio'),
                ('net_debt_to_ebit', 'Dívida Líquida / EBIT', 'ratio'),
                ('equity_to_assets', 'Patrimônio / Ativos', 'ratio'),
                ('liabilities_to_assets', 'Passivos / Ativos', 'ratio'),
                ('current_ratio', 'Liquidez Corrente', 'ratio'),
            ],
        ),
        (
            'Indicadores de Eficiência',
            [
                ('gross_margin_percent', 'Margem Bruta', 'percent'),
                ('ebit_margin_percent', 'Margem EBIT', 'percent'),
                ('net_margin_percent', 'Margem Líquida', 'percent'),
            ],
        ),
        (
            'Indicadores de Rentabilidade',
            [
                ('roe_percent', 'ROE', 'percent'),
                ('roa_percent', 'ROA', 'percent'),
                ('roic_percent', 'ROIC', 'percent'),
                ('asset_turnover', 'Giro do Ativo', 'ratio'),
            ],
        ),
        (
            'Indicadores de Crescimento',
            [
                ('revenue_cagr_5y_percent', 'CAGR Receitas 5 Anos', 'percent'),
                ('earnings_cagr_5y_percent', 'CAGR Lucros 5 Anos', 'percent'),
            ],
        ),
        (
            'Indicadores de Valuation',
            [
                ('dividend_yield_percent', 'Dividend Yield (DY)', 'percent'),
                ('pe', 'Preço/Lucro (P/L)', 'ratio'),
                ('peg', 'PEG Ratio', 'ratio'),
                ('book_value_per_share', 'Valor Patrimonial por Ação (VPA)', 'currency'),
                ('pb', 'Preço/Valor Patrimonial (P/VP)', 'ratio'),
                ('ev_ebit', 'EV/EBIT', 'ratio'),
                ('ev_ebitda', 'EV/EBITDA', 'ratio'),
                ('price_ebit', 'Preço/EBIT', 'ratio'),
                ('price_ebitda', 'Preço/EBITDA', 'ratio'),
                ('price_to_assets', 'Preço/Ativos (P/Ativos)', 'ratio'),
                ('eps', 'Lucro por Ação (LPA)', 'currency'),
                ('psr', 'Preço/Receita (PSR)', 'ratio'),
            ],
        ),
    ]

    categories: list[dict[str, object]] = []
    for category_name, metric_defs in metric_groups:
        rows: list[dict[str, object]] = []
        for key, label, unit in metric_defs:
            company_value = by_symbol.get(base_company.symbol_root, {}).get(key)
            sector_values = [by_symbol.get(s, {}).get(key) for s in peer_symbols]
            stats = _sector_stats_metric(key, sector_values, company_value)
            rows.append(
                {
                    'key': key,
                    'label': label,
                    'unit': unit,
                    'company_value': company_value,
                    'sector_median': stats['median'],
                    'sector_mean': stats['mean'],
                    'sector_stddev': stats['stddev'],
                    'z_score': stats['z_score'],
                }
            )
        categories.append({'name': category_name, 'metrics': rows})

    return {
        'symbol': base_company.symbol_root,
        'company_name': base_company.legal_name,
        'sector': base_company.sector,
        'industry': base_company.industry,
        'fiscal_year': fiscal_year,
        'peer_count': len(peer_symbols),
        'categories': categories,
        'comps': comps_rows,
    }


@router.get('/{symbol}/future-growth/{fiscal_year}')
async def get_future_growth(
    symbol: str,
    fiscal_year: int,
    lookback_years: int = Query(default=8, ge=3, le=15),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    start = fiscal_year - lookback_years + 1
    revenue_points: list[tuple[int, float]] = []
    ebit_points: list[tuple[int, float]] = []
    income_points: list[tuple[int, float]] = []
    for year in range(start, fiscal_year + 1):
        dre = await repo.get_financials(company.id, StatementType.DRE, year)
        if not dre:
            continue
        rev = _lookup(dre, '301')
        ebit = _lookup(dre, '305')
        ni = _lookup(dre, '31101') or _lookup(dre, '311')
        if rev and abs(rev) <= 1e10:
            revenue_points.append((year, rev))
        if ebit and abs(ebit) <= 1e10 and (not rev or abs(ebit) <= abs(rev) * 2.0):
            ebit_points.append((year, ebit))
        if ni and abs(ni) <= 1e10 and (not rev or abs(ni) <= abs(rev) * 2.0):
            income_points.append((year, ni))

    revenue_proj = _linear_projection(revenue_points)
    ebit_proj = _linear_projection(ebit_points)
    income_proj = _linear_projection(income_points)

    revenue_cagr = _cagr(revenue_points)
    ebit_cagr = _cagr(ebit_points)
    net_income_cagr = _cagr(income_points)

    # Sector constraints: bound projections around sector median CAGR to avoid unrealistic values.
    sector_cagrs: list[float] = []
    companies, _ = await repo.list_companies(cursor=None, limit=1200)
    for peer in companies:
        if peer.id == company.id:
            continue
        if company.sector and peer.sector != company.sector:
            continue
        peer_points: list[tuple[int, float]] = []
        for year in range(start, fiscal_year + 1):
            dre = await repo.get_financials(peer.id, StatementType.DRE, year)
            if not dre:
                continue
            rev = _lookup(dre, '301')
            if rev and rev > 0 and abs(rev) <= 1e10:
                peer_points.append((year, rev))
        peer_cagr = _cagr(peer_points)
        if peer_cagr is not None and -80.0 <= peer_cagr <= 200.0:
            sector_cagrs.append(peer_cagr)
        if len(sector_cagrs) >= 120:
            break

    sector_median_cagr = float(np.median(sector_cagrs)) if sector_cagrs else None
    sector_anchor = None
    if sector_median_cagr is not None:
        sector_anchor = float(np.clip(sector_median_cagr, -5.0, 20.0))
        low_cap = max(-20.0, sector_anchor - 8.0)
        high_cap = min(25.0, sector_anchor + 8.0)
    else:
        low_cap = -15.0
        high_cap = 25.0
    constrained_revenue_cagr = None
    if revenue_cagr is not None:
        constrained_revenue_cagr = float(np.clip(revenue_cagr, low_cap, high_cap))

    hybrid_revenue_projection = None
    if revenue_points:
        last_revenue = float(sorted(revenue_points, key=lambda x: x[0])[-1][1])
        growth = constrained_revenue_cagr if constrained_revenue_cagr is not None else (revenue_cagr or 0.0)
        g = growth / 100.0
        hybrid_revenue_projection = {
            'next_1y': last_revenue * (1.0 + g),
            'next_3y': last_revenue * ((1.0 + g) ** 3),
        }

    return {
        'symbol': company.symbol_root,
        'fiscal_year': fiscal_year,
        'model': 'hybrid_regression_sector_constraints_v1',
        'lookback_years': lookback_years,
        'revenue_cagr_percent': revenue_cagr,
        'revenue_cagr_constrained_percent': constrained_revenue_cagr,
        'ebit_cagr_percent': ebit_cagr,
        'net_income_cagr_percent': net_income_cagr,
        'sector_median_revenue_cagr_percent': sector_anchor,
        'sector_median_revenue_cagr_raw_percent': sector_median_cagr,
        'constraints': {'min_growth_percent': low_cap, 'max_growth_percent': high_cap},
        'revenue_projection': revenue_proj,
        'revenue_projection_hybrid': hybrid_revenue_projection,
        'ebit_projection': ebit_proj,
        'net_income_projection': income_proj,
    }


@router.get('/{symbol}/financial-health/{fiscal_year}')
async def get_financial_health(
    symbol: str,
    fiscal_year: int,
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    groups = await _indicators_for_company(
        repo,
        db,
        company.id,
        fiscal_year,
        company.symbol_root,
        allow_yahoo_fallback=True,
        period_type=period_type,
    )
    trend: list[dict[str, float | int | None]] = []
    for year in range(max(2010, fiscal_year - 5), fiscal_year + 1):
        g = await _indicators_for_company(
            repo,
            db,
            company.id,
            year,
            company.symbol_root,
            allow_yahoo_fallback=False,
            period_type=period_type,
        )
        trend.append(
            {
                'year': year,
                'current_ratio': g['leverage'].get('current_ratio'),
                'debt_to_equity': g['leverage'].get('debt_to_equity'),
                'roe_percent': g['profitability'].get('roe_percent'),
            }
        )
    fre_debt_rows = (
        await db.execute(
            select(FreOutroValorMobiliario)
            .where(FreOutroValorMobiliario.company_id == company.id, FreOutroValorMobiliario.fiscal_year == fiscal_year)
            .order_by(desc(FreOutroValorMobiliario.saldo_devedor))
            .limit(200)
        )
    ).scalars().all()
    fre_participacoes = (
        await db.execute(
            select(FreParticipacaoSociedade)
            .where(FreParticipacaoSociedade.company_id == company.id, FreParticipacaoSociedade.fiscal_year == fiscal_year)
            .order_by(desc(FreParticipacaoSociedade.participacao_emissor))
            .limit(200)
        )
    ).scalars().all()
    debt_by_maturity: dict[str, float] = {}
    total_saldo_devedor = 0.0
    for row in fre_debt_rows:
        if row.saldo_devedor is None:
            continue
        saldo = float(row.saldo_devedor)
        total_saldo_devedor += saldo
        key = row.data_vencimento.strftime('%Y') if row.data_vencimento else 'sem_vencimento'
        debt_by_maturity[key] = debt_by_maturity.get(key, 0.0) + saldo

    return {
        'symbol': company.symbol_root,
        'fiscal_year': fiscal_year,
        'liquidity': {
            'current_ratio': groups['leverage'].get('current_ratio'),
        },
        'solvency': {
            'debt_to_equity': groups['leverage'].get('debt_to_equity'),
        },
        'profitability': groups['profitability'],
        'valuation': groups['valuation'],
        'fre_health': {
            'total_saldo_devedor': total_saldo_devedor if total_saldo_devedor else None,
            'debt_by_maturity_year': debt_by_maturity,
            'participacoes_count': len(fre_participacoes),
            'avg_participacao_percent': (
                float(np.mean([float(p.participacao_emissor) for p in fre_participacoes if p.participacao_emissor is not None]))
                if any(p.participacao_emissor is not None for p in fre_participacoes)
                else None
            ),
        },
        'trend': trend,
    }


@router.get('/{symbol}/dividend/{fiscal_year}')
async def get_dividend_analysis(
    symbol: str,
    fiscal_year: int,
    lookback_years: int = Query(default=10, ge=3, le=20),
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    info = {}
    dividends = {}
    provider = YahooProvider(timeout=20.0)
    try:
        candidates = [f'{symbol.upper().replace(".SA", "")}.SA', f'{company.symbol_root.upper().replace(".SA", "")}.SA']
        for c in list(dict.fromkeys(candidates)):
            info = await provider.fetch_company_overview(c)
            dividends = await provider.fetch_dividends(c, lookback_years=lookback_years)
            if (dividends.get('events') or info.get('dividend_yield') or info.get('trailing_annual_dividend_rate')):
                break
    finally:
        await provider.close()

    annual = dividends.get('annual_totals') or {}
    annual_rows = [{'year': int(k), 'dividend_per_share': float(v)} for k, v in annual.items()]
    annual_rows.sort(key=lambda x: x['year'])

    # CVM-based dividend flow proxy using DFC line 60304 (Dividendos/JCP pagos a acionistas).
    cvm_annual: list[dict[str, float | int | None]] = []
    for year in range(max(2010, fiscal_year - lookback_years + 1), fiscal_year + 1):
        if period_type == 'quarterly':
            snapshot = await _quarterly_ttm_snapshot(repo, company.id, year)
            dfc = snapshot['dfc'] if snapshot else []
            dre = snapshot['dre'] if snapshot else []
        else:
            dfc = await repo.get_financials(company.id, StatementType.DFC, year, period_type='annual')
            dre = await repo.get_financials(company.id, StatementType.DRE, year, period_type='annual')
        dividends_paid = _line_value(dfc, ('60304', '6.03.04'))
        net_income = _line_value(dre, ('31101', '3.11.01'))
        if net_income is None:
            ni_total = _line_value(dre, ('311', '3.11')) or 0.0
            ni_nci = _line_value(dre, ('31102', '3.11.02')) or 0.0
            net_income = ni_total - ni_nci
        payout = None
        if dividends_paid is not None and net_income not in (None, 0):
            payout = abs(float(dividends_paid)) / abs(float(net_income)) * 100.0
        cvm_annual.append(
            {
                'year': year,
                'dividends_paid_cvm': abs(float(dividends_paid)) if dividends_paid is not None else None,
                'net_income': float(net_income) if net_income is not None else None,
                'payout_ratio_cvm_percent': payout,
            }
        )
    latest_cvm = next((r for r in reversed(cvm_annual) if r.get('payout_ratio_cvm_percent') is not None), None)

    return {
        'symbol': company.symbol_root,
        'fiscal_year': fiscal_year,
        'dividend_yield_percent': (float(info.get('dividend_yield')) * 100.0) if info.get('dividend_yield') is not None else None,
        'trailing_annual_dividend_rate': info.get('trailing_annual_dividend_rate'),
        'five_year_avg_dividend_yield_percent': info.get('five_year_avg_dividend_yield'),
        'payout_ratio': info.get('payout_ratio'),
        'payout_ratio_cvm_percent': latest_cvm.get('payout_ratio_cvm_percent') if latest_cvm else None,
        'annual_dividends': annual_rows,
        'annual_dividends_cvm': cvm_annual,
        'events': dividends.get('events') or [],
    }


@router.get('/{symbol}/management')
async def get_management(
    symbol: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    provider = YahooProvider(timeout=20.0)
    data = {}
    try:
        for candidate in [f'{symbol.upper().replace(".SA", "")}.SA', f'{company.symbol_root.upper().replace(".SA", "")}.SA']:
            data = await provider.fetch_company_overview(candidate)
            if data.get('company_officers'):
                break
    finally:
        await provider.close()

    company_row = (
        await db.execute(select(Company).where(Company.id == company.id).limit(1))
    ).scalar_one_or_none()
    fca_geral = ((company_row.metadata_json or {}).get('fca_geral') or {}) if company_row else {}
    top_control_holders = (
        await db.execute(
            select(FrePosicaoAcionaria)
            .where(FrePosicaoAcionaria.company_id == company.id)
            .order_by(desc(FrePosicaoAcionaria.fiscal_year), desc(FrePosicaoAcionaria.percentual_total_acoes_circulacao))
            .limit(30)
        )
    ).scalars().all()
    controllers_raw = [
        {
            'holder': h.acionista,
            'percent': _normalize_percent(float(h.percentual_total_acoes_circulacao)) if h.percentual_total_acoes_circulacao is not None else None,
            'fiscal_year': h.fiscal_year,
            'is_controller': str(h.acionista_controlador or '').strip().upper() in {'S', 'SIM', 'Y', 'YES', 'TRUE', '1'},
            'cpf_cnpj': h.cpf_cnpj_acionista,
        }
        for h in top_control_holders
    ]
    dedup: dict[tuple[str, str], dict] = {}
    for c in controllers_raw:
        holder_name = str(c.get('holder') or '').strip()
        if holder_name.casefold() in {'outros', 'outro', 'others'}:
            continue
        key = _holder_key(c.get('holder'), c.get('cpf_cnpj'))
        old = dedup.get(key)
        if old is None:
            dedup[key] = c
            continue
        old['percent'] = _choose_holder_percent(old.get('percent'), c.get('percent'))
        old['is_controller'] = bool(old.get('is_controller') or c.get('is_controller'))
        old['fiscal_year'] = max(int(old.get('fiscal_year') or 0), int(c.get('fiscal_year') or 0))
    controllers = list(dedup.values())
    by_name: dict[str, dict] = {}
    for c in controllers:
        name = _holder_name(c.get('holder'))
        old = by_name.get(name)
        if old is None:
            by_name[name] = c
            continue
        old['percent'] = _choose_holder_percent(old.get('percent'), c.get('percent'))
        old['is_controller'] = bool(old.get('is_controller') or c.get('is_controller'))
        old['fiscal_year'] = max(int(old.get('fiscal_year') or 0), int(c.get('fiscal_year') or 0))
    controllers = list(by_name.values())
    controllers = [c for c in controllers if c['is_controller']] or controllers[:10]
    controllers = sorted(controllers, key=lambda x: float(x.get('percent') or 0), reverse=True)[:10]

    return {
        'symbol': company.symbol_root,
        'legal_name': company.legal_name,
        'employees': data.get('employees'),
        'officers': data.get('company_officers') or [],
        'governance': {
            'categoria_registro_cvm': fca_geral.get('Categoria_Registro_CVM'),
            'especie_controle_acionario': fca_geral.get('Especie_Controle_Acionario'),
            'setor_atividade': fca_geral.get('Setor_Atividade'),
            'pagina_web': fca_geral.get('Pagina_Web'),
        },
        'controllers': controllers[:10],
    }


@router.get('/{symbol}/ownership')
async def get_ownership(
    symbol: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    latest_dist = (
        await db.execute(
            select(FreDistribuicaoCapital)
            .where(FreDistribuicaoCapital.company_id == company.id)
            .order_by(desc(FreDistribuicaoCapital.fiscal_year), desc(FreDistribuicaoCapital.data_referencia))
            .limit(1)
        )
    ).scalar_one_or_none()
    top_holders = (
        await db.execute(
            select(FrePosicaoAcionaria)
            .where(FrePosicaoAcionaria.company_id == company.id)
            .order_by(desc(FrePosicaoAcionaria.fiscal_year), desc(FrePosicaoAcionaria.percentual_total_acoes_circulacao))
            .limit(20)
        )
    ).scalars().all()

    free_float_raw = float(latest_dist.percentual_total_acoes_circulacao) if latest_dist and latest_dist.percentual_total_acoes_circulacao is not None else None
    free_float = _normalize_percent(free_float_raw)
    controlling_sum = 0.0
    controlling_count = 0
    dedup_holders: dict[tuple[str, str], dict] = {}
    for holder in top_holders:
        holder_name = str(holder.acionista or '').strip()
        if holder_name.casefold() in {'outros', 'outro', 'others'}:
            continue
        percent_norm = _normalize_percent(float(holder.percentual_total_acoes_circulacao)) if holder.percentual_total_acoes_circulacao is not None else None
        key = _holder_key(holder.acionista, holder.cpf_cnpj_acionista)
        item = {
            'holder': holder.acionista,
            'cpf_cnpj': holder.cpf_cnpj_acionista,
            'percent': percent_norm,
            'is_controller': str(holder.acionista_controlador or '').strip().upper() in {'S', 'SIM', 'Y', 'YES', 'TRUE', '1'},
            'fiscal_year': holder.fiscal_year,
        }
        old = dedup_holders.get(key)
        if old is None:
            dedup_holders[key] = item
            continue
        old['percent'] = _choose_holder_percent(old.get('percent'), item.get('percent'))
        old['is_controller'] = bool(old.get('is_controller') or item.get('is_controller'))
        old['fiscal_year'] = max(int(old.get('fiscal_year') or 0), int(item.get('fiscal_year') or 0))

    by_name_holders: dict[str, dict] = {}
    for h in dedup_holders.values():
        name = _holder_name(h.get('holder'))
        old = by_name_holders.get(name)
        if old is None:
            by_name_holders[name] = h
            continue
        old['percent'] = _choose_holder_percent(old.get('percent'), h.get('percent'))
        old['is_controller'] = bool(old.get('is_controller') or h.get('is_controller'))
        old['fiscal_year'] = max(int(old.get('fiscal_year') or 0), int(h.get('fiscal_year') or 0))

    holder_items = sorted(by_name_holders.values(), key=lambda h: float(h.get('percent') or 0), reverse=True)
    for holder in holder_items:
        if bool(holder.get('is_controller')):
            if holder.get('percent') is not None:
                controlling_sum += float(holder.get('percent'))
                controlling_count += 1
    if free_float is not None:
        controlling_sum = max(0.0, min(100.0, 100.0 - free_float))
    elif controlling_sum > 100:
        controlling_sum = 100.0

    provider = YahooProvider(timeout=20.0)
    data = {}
    try:
        for candidate in [f'{symbol.upper().replace(".SA", "")}.SA', f'{company.symbol_root.upper().replace(".SA", "")}.SA']:
            data = await provider.fetch_company_overview(candidate)
            if data.get('shares_outstanding') is not None or data.get('float_shares') is not None:
                break
    finally:
        await provider.close()

    institutional = data.get('held_percent_institutions')
    insiders = data.get('held_percent_insiders')
    fre_year_candidates = [
        int(top_holders[0].fiscal_year) if top_holders else None,
        int(latest_dist.fiscal_year) if latest_dist and latest_dist.fiscal_year is not None else None,
    ]
    shares_from_fre = None
    used_fre_year = None
    for y in fre_year_candidates:
        if y is None:
            continue
        shares_from_fre = await _shares_outstanding_from_fre(db, company.id, y)
        if shares_from_fre is not None:
            used_fre_year = y
            break
    shares_outstanding = data.get('shares_outstanding')
    if shares_outstanding is None and shares_from_fre is not None:
        shares_outstanding = shares_from_fre

    return {
        'symbol': company.symbol_root,
        'fre_year': used_fre_year,
        'shares_outstanding': shares_outstanding,
        'float_shares': data.get('float_shares'),
        'free_float_percent': free_float,
        'controlling_block_percent': controlling_sum if controlling_count > 0 else None,
        'insider_holding_percent': (float(insiders) * 100.0) if insiders is not None else None,
        'institutional_holding_percent': (float(institutional) * 100.0) if institutional is not None else None,
        'top_holders': holder_items[:20],
    }
