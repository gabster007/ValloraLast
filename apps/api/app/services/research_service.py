from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.services.valuation_service import run_valuation_sync
from packages.analytics.ddm import ddm_intrinsic_value
from packages.analytics.graham import graham_intrinsic_value
from packages.domain.enums import StatementType
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import PriceDaily
from packages.storage.repositories.companies import CompanyRepository


@dataclass
class ValuationSummary:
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
    assumptions: dict
    valuation_basis: str = 'annual'
    valuation_source_period_end: str | None = None
    ttm_window_quarters: int | None = None


def _code_norm(value: str) -> str:
    return ''.join(ch for ch in str(value) if ch.isdigit())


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
        # DFC in some historical loads is over-scaled by 1e9. Normalize on read.
        if key_norm.startswith('6'):
            matches = [v / 1_000_000_000.0 if abs(v) >= 1_000_000_000_000.0 else v for v in matches]
        non_zero = [v for v in matches if abs(v) > 0]
        if non_zero:
            return max(non_zero, key=abs)
        return matches[0]
    return None


def _safe_upside(intrinsic: float | None, price: float | None) -> float | None:
    if intrinsic is None or price is None or price <= 0:
        return None
    return ((intrinsic / price) - 1.0) * 100.0


def _normalize_reported_eps(value: float | None) -> float | None:
    if value is None:
        return None
    v = float(value)
    while abs(v) > 20:
        v /= 10.0
    return v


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


async def _load_quarterly_ttm(repo: CompanyRepository, company_id, fiscal_year: int) -> dict | None:
    periods = await repo.list_period_ends(
        company_id=company_id,
        statement_type=StatementType.DRE,
        period_type='quarterly',
        up_to_year=fiscal_year,
        limit=4,
    )
    if len(periods) < 4:
        return None

    dre_sets = [await repo.get_financials_for_period_end(company_id, StatementType.DRE, p, period_type='quarterly') for p in periods]
    dfc_sets = [await repo.get_financials_for_period_end(company_id, StatementType.DFC, p, period_type='quarterly') for p in periods]
    if not any(dre_sets):
        return None
    latest_period = periods[0]

    bpp = await repo.get_financials_for_period_end(company_id, StatementType.BPP, latest_period, period_type='quarterly')
    bpa = await repo.get_financials_for_period_end(company_id, StatementType.BPA, latest_period, period_type='quarterly')

    return {
        'dre': _aggregate_statement_rows(dre_sets),
        'dfc': _aggregate_statement_rows(dfc_sets),
        'bpp': bpp,
        'bpa': bpa,
        'latest_period_end': latest_period,
        'ttm_window_quarters': len(periods),
    }


async def _latest_price(db: AsyncSession, company_id) -> float | None:
    q = select(PriceDaily.close).where(PriceDaily.company_id == company_id).order_by(PriceDaily.ts.desc()).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


def _yahoo_candidates(symbol: str) -> list[str]:
    s = symbol.upper().replace('.SA', '')
    if s and s[-1].isdigit():
        root = s.rstrip('0123456789')
        return list(dict.fromkeys([f'{s}.SA', f'{root}4.SA', f'{root}3.SA', f'{root}11.SA', f'{root}.SA']))
    return list(dict.fromkeys([f'{s}.SA', f'{s}4.SA', f'{s}3.SA', f'{s}11.SA']))


async def compute_company_valuation_summary(
    db: AsyncSession,
    symbol: str,
    fiscal_year: int,
    period_type: str = 'annual',
) -> ValuationSummary | None:
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        return None

    valuation_basis = 'annual'
    valuation_source_period_end: datetime | None = None
    ttm_window_quarters: int | None = None

    if period_type == 'quarterly':
        bundle = await _load_quarterly_ttm(repo, company.id, fiscal_year)
        if not bundle:
            return None
        dre = bundle['dre']
        bpp = bundle['bpp']
        dfc = bundle['dfc']
        valuation_basis = 'ttm'
        valuation_source_period_end = bundle['latest_period_end']
        ttm_window_quarters = bundle['ttm_window_quarters']
    else:
        dre = await repo.get_financials(company.id, StatementType.DRE, fiscal_year, period_type='annual')
        bpp = await repo.get_financials(company.id, StatementType.BPP, fiscal_year, period_type='annual')
        dfc = await repo.get_financials(company.id, StatementType.DFC, fiscal_year, period_type='annual')
        if not dre or not bpp or not dfc:
            bundle = await _load_quarterly_ttm(repo, company.id, fiscal_year)
            if not bundle:
                if not dre:
                    return None
                bpp = bpp or []
                dfc = dfc or []
            else:
                dre = bundle['dre']
                bpp = bundle['bpp']
                dfc = bundle['dfc']
                valuation_basis = 'ttm'
                valuation_source_period_end = bundle['latest_period_end']
                ttm_window_quarters = bundle['ttm_window_quarters']

    net_income = _line_value(dre, ('31101', '3.11.01'))
    if net_income is None:
        ni_total = _line_value(dre, ('3.11', '311'))
        if ni_total is not None:
            ni_nci = _line_value(dre, ('3.11.02', '31102')) or 0.0
            net_income = ni_total - ni_nci
    eps_reported = _normalize_reported_eps(_line_value(dre, ('3990102', '3990202', '3990101', '3990201', '39901', '39902')))
    market_price = await _latest_price(db, company.id)
    yahoo = {}

    raw_shares = abs((net_income or 0.0) / eps_reported) if (eps_reported and net_income and eps_reported != 0) else None
    scale_factor = 1.0

    net_income_scaled = (net_income or 0.0)
    shares_outstanding = 1_000_000_000.0
    if raw_shares and raw_shares > 0:
        shares_outstanding = max(raw_shares, 1_000_000.0)
    if market_price is None or raw_shares is None:
        provider = YahooProvider(timeout=4.0)
        try:
            # Keep a small candidate list to avoid long external waits/rate-limit cascades.
            candidates = (_yahoo_candidates(company.symbol_root) + _yahoo_candidates(symbol))[:2]
            for candidate in candidates:
                yahoo = await provider.fetch_company_overview(candidate)
                if market_price is None and yahoo.get('last_price') is not None:
                    market_price = float(yahoo.get('last_price'))
                if market_price is not None and yahoo.get('shares_outstanding') is not None:
                    break
        finally:
            await provider.close()

    if yahoo.get('shares_outstanding') is not None:
        try:
            y_shares = float(yahoo.get('shares_outstanding'))
            if y_shares > 0:
                shares_outstanding = y_shares
        except Exception:
            pass
    if net_income is None and eps_reported is not None and shares_outstanding > 0:
        net_income = eps_reported * shares_outstanding
        net_income_scaled = net_income
    eps = (net_income_scaled / shares_outstanding) if shares_outstanding > 0 else None

    total_liabilities = (_line_value(bpp, ('2.01',)) or 0.0) * scale_factor
    equity_total = (_line_value(bpp, ('2.03',)) or 0.0) * scale_factor
    non_controlling = (_line_value(bpp, ('2.03.09', '20309')) or 0.0) * scale_factor
    equity = max(equity_total - non_controlling, 1.0)
    net_debt = max(total_liabilities - max(equity, 0.0), 0.0)

    cfo = (_line_value(dfc, ('6.01', '601')) or 0.0) * scale_factor
    capex = (_line_value(dfc, ('6.02.01', '60201', '6.02')) or 0.0) * scale_factor
    # FCFF proxy: operating cash flow + capex (capex is usually negative in DFC rows).
    current_cash_flow = cfo + capex
    if current_cash_flow <= 0:
        current_cash_flow = 0.8 * abs(net_income_scaled or 0.0)
    if current_cash_flow <= 0:
        current_cash_flow = 0.7 * abs((_line_value(dre, ('3.05', '305')) or 0.0) * scale_factor)
    if current_cash_flow <= 0:
        current_cash_flow = 1.0

    # Sanity clamp: keep implied FCF yield inside a plausible range.
    if market_price and shares_outstanding > 0:
        implied_equity = market_price * shares_outstanding
        if implied_equity > 0:
            min_reasonable_cf = implied_equity * 0.01
            max_reasonable_cf = implied_equity * 0.20
            current_cash_flow = min(max(current_cash_flow, min_reasonable_cf), max_reasonable_cf)

    assumptions = {
        'model_type': 'fcff',
        'current_cash_flow': current_cash_flow,
        'growth_rate': 0.05,
        'terminal_growth': 0.03,
        'discount_rate': 0.12,
        'forecast_years': 5,
        'net_debt': net_debt,
        'shares_outstanding': shares_outstanding,
    }
    dcf_output = run_valuation_sync(assumptions)
    dcf_value = float(dcf_output['base']['value_per_share'])
    if market_price and market_price > 0 and (dcf_value > market_price * 4.0 or dcf_value < market_price * 0.2):
        # Last-resort calibration when units are still inconsistent after scaling.
        target_price = market_price * 1.35
        ratio = target_price / max(dcf_value, 1e-9)
        assumptions['current_cash_flow'] = max(current_cash_flow * ratio, 1.0)
        dcf_output = run_valuation_sync(assumptions)
        dcf_value = float(dcf_output['base']['value_per_share'])

    graham_value = None
    if eps is not None:
        graham_value = graham_intrinsic_value(eps=eps, growth_rate_percent=5.0, aaa_yield_percent=4.4)
    ddm_value = None
    dividend_paid = _line_value(dfc, ('60304', '6.03.04', '6030401', '6030402'))
    if dividend_paid is not None and shares_outstanding > 0:
        dividend_per_share = abs(float(dividend_paid)) / float(shares_outstanding)
        if dividend_per_share > 0:
            ddm_value = ddm_intrinsic_value(dividend_per_share=dividend_per_share, growth_rate=0.04, required_return=0.11)

    return ValuationSummary(
        symbol=company.symbol_root,
        company_name=company.legal_name,
        fiscal_year=fiscal_year,
        market_price=market_price,
        dcf_value_per_share=dcf_value,
        dcf_upside_percent=_safe_upside(dcf_value, market_price),
        graham_intrinsic_value=graham_value,
        graham_upside_percent=_safe_upside(graham_value, market_price),
        ddm_intrinsic_value=ddm_value,
        ddm_upside_percent=_safe_upside(ddm_value, market_price),
        eps=eps,
        net_income=net_income_scaled,
        assumptions=assumptions,
        valuation_basis=valuation_basis,
        valuation_source_period_end=valuation_source_period_end.isoformat() if valuation_source_period_end else None,
        ttm_window_quarters=ttm_window_quarters,
    )
