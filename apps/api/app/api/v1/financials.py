from io import BytesIO
import re

import pandas as pd
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.schemas import FinancialLineResponse, FinancialMatrixResponse, FinancialMatrixRowResponse
from apps.api.app.api.v1.analysis import _indicators_for_company
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from apps.api.app.services.research_service import compute_company_valuation_summary
from packages.auth.jwt import AuthContext
from packages.domain.enums import StatementType
from packages.storage.repositories.companies import CompanyRepository

router = APIRouter(prefix='/financials', tags=['financials'])


def _code_norm(value: str) -> str:
    return ''.join(ch for ch in str(value or '') if ch.isdigit())


def _name_norm(value: str) -> str:
    return re.sub(r'\s+', ' ', str(value or '').strip().casefold())


def _pick_canonical_name(df: pd.DataFrame) -> dict[str, str]:
    out: dict[str, str] = {}
    if df.empty:
        return out
    for code, group in df.groupby('CodeNorm'):
        # Most frequent cleaned label; tie-break by longest original label.
        ranked = (
            group.groupby(['AccountNorm', 'Account'], as_index=False)
            .size()
            .sort_values(['size', 'Account'], ascending=[False, False])
        )
        out[str(code)] = str(ranked.iloc[0]['Account'])
    return out


def _clean_statement_rows(rows) -> pd.DataFrame:
    data = []
    for r in rows:
        code = str(r.line_code)
        code_norm = _code_norm(code)
        value = float(r.value)
        # DFC normalization for old over-scaled rows.
        if code_norm.startswith('6') and abs(value) >= 1_000_000_000_000.0:
            value = value / 1_000_000_000.0
        period_end = getattr(r, 'period_end_date', None)
        fiscal_period = str(getattr(r, 'fiscal_period', '') or '')
        if period_end is not None:
            quarter = ((int(period_end.month) - 1) // 3) + 1
            period_label = f'{int(period_end.year)}Q{quarter}'
            period_order = int(period_end.year) * 10 + quarter
        elif fiscal_period and fiscal_period.startswith('Q'):
            period_label = f'{int(r.fiscal_year)}{fiscal_period}'
            period_order = int(r.fiscal_year) * 10 + int(fiscal_period[1:])
        else:
            period_label = str(int(r.fiscal_year))
            period_order = int(r.fiscal_year) * 10 + 4
        data.append(
            {
                'Code': code,
                'Account': str(r.line_name),
                'Year': int(r.fiscal_year),
                'PeriodLabel': period_label,
                'PeriodOrder': period_order,
                'Value (BRL)': value,
                'CodeNorm': code_norm,
                'AccountNorm': _name_norm(str(r.line_name)),
            }
        )
    df = pd.DataFrame(data)
    if df.empty:
        return df

    # Normalize repeated codes and keep the strongest magnitude per code/year.
    idx = df.assign(abs_v=df['Value (BRL)'].abs()).groupby(['CodeNorm', 'Year'])['abs_v'].idxmax()
    dedup = df.loc[idx].copy()
    canonical = _pick_canonical_name(df)
    dedup['Code'] = dedup['CodeNorm']
    dedup['Account'] = dedup['CodeNorm'].map(canonical).fillna(dedup['Account'])
    return dedup[['Code', 'Account', 'Year', 'PeriodLabel', 'PeriodOrder', 'Value (BRL)']]


def _lookup(metrics: dict[str, float], *codes: str) -> float | None:
    for code in codes:
        c = _code_norm(code)
        if c in metrics:
            return metrics[c]
    return None


def _normalize_year(value: int) -> int:
    if 0 <= value < 100:
        return 2000 + value
    return value


def _quote_sheet(sheet_name: str) -> str:
    return f"'{sheet_name}'"


@router.get('/{symbol}/matrix/{statement_type}', response_model=FinancialMatrixResponse)
async def get_financials_matrix(
    symbol: str,
    statement_type: StatementType,
    start_year: int = 2010,
    end_year: int = 2026,
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    rows = await repo.get_financials_matrix(company.id, statement_type, start_year, end_year, period_type=period_type)
    matrix: dict[tuple[str, str], dict[str, float]] = {}
    labels_set: set[str] = set()
    label_orders: dict[str, int] = {}
    for r in rows:
        key = (r.line_code, r.line_name)
        matrix.setdefault(key, {})
        if period_type == 'quarterly':
            if r.period_end_date is not None:
                quarter = ((int(r.period_end_date.month) - 1) // 3) + 1
                label = f'{int(r.period_end_date.year)}Q{quarter}'
                order = int(r.period_end_date.year) * 10 + quarter
            elif r.fiscal_period and str(r.fiscal_period).startswith('Q'):
                label = f'{int(r.fiscal_year)}{str(r.fiscal_period)}'
                order = int(r.fiscal_year) * 10 + int(str(r.fiscal_period)[1:])
            else:
                label = str(r.fiscal_year)
                order = int(r.fiscal_year) * 10 + 4
        else:
            label = str(r.fiscal_year)
            order = int(r.fiscal_year)
        matrix[key][label] = float(r.value)
        labels_set.add(label)
        label_orders[label] = order

    ordered_years = [k for k, _ in sorted(label_orders.items(), key=lambda item: item[1])]
    response_rows = [
        FinancialMatrixRowResponse(line_code=code, line_name=name, values_by_year=values)
        for (code, name), values in matrix.items()
    ]
    response_rows.sort(key=lambda x: x.line_code)

    return FinancialMatrixResponse(
        symbol=company.symbol_root,
        statement_type=statement_type.value,
        start_year=start_year,
        end_year=end_year,
        years=[str(y) for y in ordered_years],
        rows=response_rows,
    )


@router.get('/{symbol}/export.xlsx')
async def export_financials_excel(
    symbol: str,
    start_year: int = Query(default=2010, ge=0, le=2100),
    end_year: int = Query(default=2026, ge=0, le=2100),
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    statements: str = Query(default='DRE,BPA,BPP,DFC,DVA'),
    include_analysis: bool = Query(default=False),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    start_year = _normalize_year(start_year)
    end_year = _normalize_year(end_year)
    if start_year > end_year:
        raise ProblemException(400, 'Bad Request', 'start_year must be <= end_year')

    statement_values = [token.strip().upper() for token in statements.split(',') if token.strip()]
    selected_types: list[StatementType] = []
    for token in statement_values:
        try:
            selected_types.append(StatementType(token))
        except ValueError:
            continue
    if not selected_types:
        raise ProblemException(400, 'Bad Request', 'No valid statements requested')

    try:
        import openpyxl  # noqa: F401
    except Exception as exc:
        raise ProblemException(500, 'Dependency Missing', 'Install openpyxl: pip install openpyxl') from exc

    output = BytesIO()
    Alignment = Font = PatternFill = None
    try:
        from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore
        from openpyxl.utils import get_column_letter  # type: ignore
    except Exception:
        get_column_letter = None
    statement_maps: dict[str, dict[str, float]] = {}
    statement_cell_refs: dict[str, dict[str, str]] = {}
    statement_period_cell_refs: dict[str, dict[str, dict[str, str]]] = {}
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        for statement_type in selected_types:
            rows = await repo.get_financials_matrix(
                company.id,
                statement_type,
                start_year,
                end_year,
                period_type=period_type,
            )
            if not rows:
                continue

            df = _clean_statement_rows(rows)
            if df.empty:
                continue
            column_field = 'Year' if period_type == 'annual' else 'PeriodLabel'
            pivot = (
                df.pivot_table(
                    index=['Code', 'Account'],
                    columns=column_field,
                    values='Value (BRL)',
                    aggfunc='max',
                )
                .sort_index()
                .reset_index()
            )
            pivot.to_excel(writer, sheet_name=statement_type.value, index=False)
            ws = writer.book[statement_type.value]

            if period_type == 'annual':
                latest = df[df['Year'] == end_year].set_index('Code')['Value (BRL)'].to_dict()
                latest_label = str(end_year)
            else:
                latest_label = df.sort_values('PeriodOrder')['PeriodLabel'].iloc[-1]
                latest = df[df['PeriodLabel'] == latest_label].set_index('Code')['Value (BRL)'].to_dict()
            statement_maps[statement_type.value] = {str(k): float(v) for k, v in latest.items()}
            if get_column_letter is not None:
                header_values = [ws.cell(row=1, column=i).value for i in range(1, ws.max_column + 1)]
                latest_col_idx = None
                for idx, header in enumerate(header_values, start=1):
                    if str(header) == str(latest_label):
                        latest_col_idx = idx
                        break
                period_ref_map: dict[str, dict[str, str]] = {}
                for idx, header in enumerate(header_values, start=1):
                    if idx <= 2 or header is None:
                        continue
                    label = str(header)
                    col_letter = get_column_letter(idx)
                    per_code: dict[str, str] = {}
                    for row_idx in range(2, ws.max_row + 1):
                        code = _code_norm(str(ws.cell(row=row_idx, column=1).value or ''))
                        if code:
                            per_code[code] = f'{_quote_sheet(statement_type.value)}!{col_letter}{row_idx}'
                    period_ref_map[label] = per_code
                statement_period_cell_refs[statement_type.value] = period_ref_map
                if latest_label in period_ref_map:
                    statement_cell_refs[statement_type.value] = period_ref_map[latest_label]

        meta_df = pd.DataFrame(
            [
                ['Company', company.legal_name],
                ['Symbol', company.symbol_root],
                ['CVM Code', company.cvm_code or ''],
                ['Years', f'{start_year} - {end_year}'],
                ['Statements', ', '.join([s.value for s in selected_types])],
                ['Normalized Codes', 'Yes (duplicates merged by normalized code and strongest yearly value)'],
                ['Include Analysis', 'Yes' if include_analysis else 'No'],
            ],
            columns=['Field', 'Value'],
        )
        meta_df.to_excel(writer, sheet_name='README', index=False)

        if include_analysis:
            valuation = await compute_company_valuation_summary(db, symbol, end_year, period_type=period_type)
            assumptions = (valuation.assumptions or {}) if valuation else {}
            indicator_groups = await _indicators_for_company(
                repo,
                db,
                company.id,
                end_year,
                company.symbol_root,
                allow_yahoo_fallback=True,
                period_type=period_type,
            )
            indicator_valuation = indicator_groups.get('valuation', {})
            indicator_profitability = indicator_groups.get('profitability', {})
            indicator_growth = indicator_groups.get('growth', {})
            indicator_leverage = indicator_groups.get('leverage', {})
            dre = statement_maps.get('DRE', {})
            bpa = statement_maps.get('BPA', {})
            bpp = statement_maps.get('BPP', {})
            dfc = statement_maps.get('DFC', {})

            market_price = float(indicator_valuation.get('market_price')) if indicator_valuation.get('market_price') is not None else (
                float(valuation.market_price) if valuation and valuation.market_price is not None else None
            )
            shares = float(indicator_valuation.get('shares_outstanding')) if indicator_valuation.get('shares_outstanding') is not None else (
                float((valuation.assumptions or {}).get('shares_outstanding', 0)) if valuation else 0.0
            )
            eps = float(indicator_valuation.get('eps')) if indicator_valuation.get('eps') is not None else (
                float(valuation.eps) if valuation and valuation.eps is not None else (_lookup(dre, '3990102', '3990202') or 0.0)
            )
            net_income = float(valuation.net_income) if valuation and valuation.net_income is not None else (_lookup(dre, '31101', '311') or 0.0)
            revenue_end = _lookup(dre, '301') or 0.0
            ebit = _lookup(dre, '305') or 0.0
            equity_total = _lookup(bpp, '203') or 0.0
            non_control = _lookup(bpp, '20309') or 0.0
            equity = equity_total - non_control
            current_assets = _lookup(bpa, '101') or 0.0
            current_liabilities = _lookup(bpp, '201') or 0.0
            total_debt = (_lookup(bpp, '201') or 0.0) + (_lookup(bpp, '202') or 0.0)
            total_liabilities = _lookup(bpp, '2') or ((_lookup(bpp, '201') or 0.0) + (_lookup(bpp, '202') or 0.0) + equity)
            depreciation = _lookup(dre, '70401') or 0.0
            ebitda = ebit - depreciation if depreciation else ebit
            cfo = _lookup(dfc, '601') or 0.0
            rev_start_rows = await repo.get_financials(
                company.id,
                StatementType.DRE,
                start_year,
                period_type=period_type,
            )
            rev_start = 0.0
            ni_start = 0.0
            for r in rev_start_rows:
                code_n = _code_norm(str(r.line_code))
                if code_n == '301':
                    rev_start = float(r.value)
                if code_n in ('31101', '311'):
                    ni_start = float(r.value)
            years_span = max(end_year - start_year, 1)
            book_value_per_share = float(indicator_valuation.get('book_value_per_share')) if indicator_valuation.get('book_value_per_share') is not None else ((equity / shares) if shares else None)
            dividend_yield_percent = float(indicator_valuation.get('dividend_yield_percent')) if indicator_valuation.get('dividend_yield_percent') is not None else None
            dividend_per_share = assumptions.get('dividend_per_share')
            if dividend_per_share is None and market_price is not None and dividend_yield_percent is not None:
                dividend_per_share = market_price * (dividend_yield_percent / 100.0)
            enterprise_value = float(indicator_valuation.get('enterprise_value')) if indicator_valuation.get('enterprise_value') is not None else None

            def stmt_ref(sheet: str, *codes: str, default_value: float | int | None = None) -> str:
                refs = statement_cell_refs.get(sheet, {})
                for code in codes:
                    normalized = _code_norm(code)
                    if normalized and normalized in refs:
                        return refs[normalized]
                if default_value is None:
                    return '""'
                return str(float(default_value))

            def stmt_ref_period(sheet: str, label: str, *codes: str, default_value: float | int | None = None) -> str:
                refs = (statement_period_cell_refs.get(sheet) or {}).get(str(label), {})
                for code in codes:
                    normalized = _code_norm(code)
                    if normalized and normalized in refs:
                        return refs[normalized]
                if default_value is None:
                    return '""'
                return str(float(default_value))

            def bd(key: str) -> str:
                return f'INDEX(BaseData!$B:$B,MATCH("{key}",BaseData!$A:$A,0))'

            base_data = pd.DataFrame(
                [
                    ['MarketPrice', market_price, 'Latest market price per share'],
                    ['SharesOutstanding', shares, 'Shares used in valuation'],
                    ['EPS', f'=IFERROR(({stmt_ref("DRE", "31101", "311", default_value=net_income)}-ABS({stmt_ref("DRE", "31102", default_value=0)}))/{bd("SharesOutstanding")},"")', 'Earnings per share from DRE / shares'],
                    ['NetIncome', f'=IFERROR({stmt_ref("DRE", "31101", "311", default_value=net_income)}-ABS({stmt_ref("DRE", "31102", default_value=0)}),"")', 'Net income used from DRE'],
                    ['RevenueEnd', f'=IFERROR({stmt_ref("DRE", "301", default_value=revenue_end)},"")', f'Revenue in {end_year} from DRE'],
                    ['RevenueStart', f'=IFERROR({stmt_ref_period("DRE", str(start_year), "301", default_value=rev_start)},"")', f'Revenue in {start_year}'],
                    ['NetIncomeStart', f'=IFERROR({stmt_ref_period("DRE", str(start_year), "31101", "311", default_value=ni_start)}-ABS({stmt_ref_period("DRE", str(start_year), "31102", default_value=0)}),"")', f'Net income in {start_year}'],
                    ['EBIT', f'=IFERROR({stmt_ref("DRE", "305", default_value=ebit)},"")', f'EBIT in {end_year} from DRE'],
                    ['Equity', f'=IFERROR({stmt_ref("BPP", "203", default_value=equity_total)}-ABS({stmt_ref("BPP", "20309", default_value=non_control)}),"")', f'Equity in {end_year} from BPP'],
                    ['CurrentAssets', f'=IFERROR({stmt_ref("BPA", "101", default_value=current_assets)},"")', f'Current assets in {end_year} from BPA'],
                    ['CurrentLiabilities', f'=IFERROR({stmt_ref("BPP", "201", default_value=current_liabilities)},"")', f'Current liabilities in {end_year} from BPP'],
                    ['CashAndEquivalents', f'=IFERROR({stmt_ref("BPA", "10101", default_value=_lookup(bpa, "10101") or 0.0)},"")', f'Cash and equivalents in {end_year} from BPA'],
                    ['ShortTermDebt', f'=IFERROR({stmt_ref("BPP", "20104", "2010401", default_value=_lookup(bpp, "20104", "2010401") or 0.0)},"")', 'Short-term debt from BPP'],
                    ['LongTermDebt', f'=IFERROR({stmt_ref("BPP", "20201", "2020101", default_value=_lookup(bpp, "20201", "2020101") or 0.0)},"")', 'Long-term debt from BPP'],
                    ['TotalDebt', '=IFERROR(INDEX(BaseData!$B:$B,MATCH("ShortTermDebt",BaseData!$A:$A,0))+INDEX(BaseData!$B:$B,MATCH("LongTermDebt",BaseData!$A:$A,0)),"")', f'Total debt in {end_year} from BPP'],
                    ['TotalLiabilities', f'=IFERROR({stmt_ref("BPP", "2", default_value=total_liabilities)},"")', f'Total liabilities in {end_year} from BPP'],
                    ['TotalAssets', f'=IFERROR({stmt_ref("BPA", "1", default_value=_lookup(bpa, "1") or 0.0)},"")', f'Total assets in {end_year} from BPA'],
                    ['DepreciationAmortization', f'=IFERROR(ABS({stmt_ref("DRE", "70401", default_value=depreciation)}),"")', f'D&A in {end_year} from DRE/DFC'],
                    ['EBITDA', '=IFERROR(INDEX(BaseData!$B:$B,MATCH("EBIT",BaseData!$A:$A,0))+INDEX(BaseData!$B:$B,MATCH("DepreciationAmortization",BaseData!$A:$A,0)),"")', f'EBITDA from EBIT + D&A'],
                    ['BookValuePerShare', '=IFERROR(INDEX(BaseData!$B:$B,MATCH("Equity",BaseData!$A:$A,0))/INDEX(BaseData!$B:$B,MATCH("SharesOutstanding",BaseData!$A:$A,0)),"")', 'Book value per share from BPP / shares'],
                    ['YearsSpan', years_span, 'Years for CAGR'],
                    ['CurrentCashFlow', f'=IFERROR({stmt_ref("DFC", "601", default_value=cfo)},"")', 'Current operating cash flow from DFC'],
                    ['GrowthRate', float(assumptions.get('growth_rate') or 0.0), 'Growth rate from valuation assumptions'],
                    ['DiscountRate', float(assumptions.get('discount_rate') or 0.0), 'Discount/WACC from valuation assumptions'],
                    ['TerminalGrowth', float(assumptions.get('terminal_growth') or 0.0), 'Terminal growth from valuation assumptions'],
                    ['NetDebt', '=IFERROR(INDEX(BaseData!$B:$B,MATCH("TotalDebt",BaseData!$A:$A,0))-INDEX(BaseData!$B:$B,MATCH("CashAndEquivalents",BaseData!$A:$A,0)),"")', 'Net debt from BPP/BPA'],
                    ['DividendPerShare', dividend_per_share, 'Dividend/share from assumptions or implied by DY'],
                    ['EnterpriseValue', enterprise_value, 'Enterprise value from indicators'],
                    ['RevenueCagrEnginePct', indicator_growth.get('revenue_cagr_percent'), 'Engine revenue CAGR (%)'],
                    ['EarningsCagrEnginePct', indicator_growth.get('earnings_cagr_percent'), 'Engine earnings CAGR (%)'],
                    ['RoeEnginePct', indicator_profitability.get('roe_percent'), 'Engine ROE (%)'],
                    ['EbitMarginEnginePct', indicator_profitability.get('ebit_margin_percent'), 'Engine EBIT Margin (%)'],
                    ['CurrentRatioEngine', indicator_leverage.get('current_ratio'), 'Engine current ratio'],
                    ['DebtEquityEngine', indicator_leverage.get('debt_to_equity'), 'Engine debt/equity'],
                ],
                columns=['Key', 'Value', 'Description'],
            )
            base_data.to_excel(writer, sheet_name='BaseData', index=False)

            metrics = pd.DataFrame(
                [
                    ['Market Cap', f'=IFERROR({bd("MarketPrice")}*{bd("SharesOutstanding")},"")', 'Price * Shares'],
                    ['P/E', f'=IFERROR({bd("MarketPrice")}/{bd("EPS")},"")', 'Price / EPS'],
                    ['P/B', f'=IFERROR({bd("MarketPrice")}/{bd("BookValuePerShare")},"")', 'Price / BVPS'],
                    ['ROE', f'=IFERROR({bd("NetIncome")}/{bd("Equity")}*100,"")', 'NetIncome / Equity (%)'],
                    ['EBIT Margin', f'=IFERROR({bd("EBIT")}/{bd("RevenueEnd")}*100,"")', 'EBIT / Revenue (%)'],
                    ['Current Ratio', f'=IFERROR({bd("CurrentAssets")}/{bd("CurrentLiabilities")},"")', 'CurrentAssets / CurrentLiabilities'],
                    ['Debt/Equity', f'=IFERROR({bd("TotalDebt")}/{bd("Equity")},"")', 'Debt / Equity'],
                    ['Revenue CAGR', f'=IFERROR(({bd("RevenueEnd")}/{bd("RevenueStart")})^(1/{bd("YearsSpan")})-1,"")', 'CAGR from start/end range'],
                    ['Constrained CAGR', '=IFERROR(MIN(MAX(B9,-0.30),0.35),"")', 'CAGR constrained to [-30%, 35%]'],
                    ['DCF/Share', f'=IFERROR((((({bd("CurrentCashFlow")}*(1+{bd("GrowthRate")}))/( {bd("DiscountRate")}-{bd("TerminalGrowth")}))- {bd("NetDebt")}))/ {bd("SharesOutstanding")},"")', 'DCF proxy from BaseData assumptions'],
                    ['Graham', f'=IFERROR(SQRT(22.5*{bd("EPS")}*{bd("BookValuePerShare")}),"")', 'sqrt(22.5*EPS*BVPS)'],
                    ['DDM', f'=IFERROR(({bd("DividendPerShare")}*(1+{bd("TerminalGrowth")}))/({bd("DiscountRate")}-{bd("TerminalGrowth")}),"")', 'Dividend discount model (Gordon)'],
                    ['DCF Upside %', f'=IFERROR(B11/{bd("MarketPrice")}-1,"")', 'DCF/Share vs current price'],
                    ['Graham Upside %', f'=IFERROR(B12/{bd("MarketPrice")}-1,"")', 'Graham vs current price'],
                    ['DDM Upside %', f'=IFERROR(B13/{bd("MarketPrice")}-1,"")', 'DDM vs current price'],
                    ['Net Debt/Equity', f'=IFERROR({bd("NetDebt")}/{bd("Equity")},"")', 'NetDebt / Equity'],
                    ['Net Debt/EBIT', f'=IFERROR({bd("NetDebt")}/{bd("EBIT")},"")', 'NetDebt / EBIT'],
                    ['Equity/Assets', f'=IFERROR({bd("Equity")}/{bd("TotalAssets")},"")', 'Equity / TotalAssets'],
                    ['Passivos/Ativos', f'=IFERROR(({bd("TotalLiabilities")}-{bd("Equity")})/{bd("TotalAssets")},"")', '(TotalLiabilities-Equity)/TotalAssets'],
                    ['ROA', f'=IFERROR({bd("NetIncome")}/{bd("TotalAssets")}*100,"")', 'NetIncome / TotalAssets (%)'],
                    ['ROIC', f'=IFERROR({bd("EBIT")}/{bd("TotalLiabilities")}*100,"")', 'EBIT / TotalLiabilities (%)'],
                    ['Giro do Ativo', f'=IFERROR({bd("RevenueEnd")}/{bd("TotalAssets")},"")', 'Revenue / TotalAssets'],
                    ['CAGR Lucros', f'=IFERROR(({bd("NetIncome")}/{bd("NetIncomeStart")})^(1/{bd("YearsSpan")})-1,"")', 'NetIncome CAGR'],
                    ['Dividend Yield', f'=IFERROR({bd("DividendPerShare")}/{bd("MarketPrice")}*100,"")', 'DividendPerShare / Price (%)'],
                    ['PEG', '=IFERROR(B3/(B23*100),"")', 'P/E divided by earnings CAGR'],
                    ['EV/EBIT', f'=IFERROR({bd("EnterpriseValue")}/{bd("EBIT")},"")', 'Enterprise Value / EBIT'],
                    ['EV/EBITDA', f'=IFERROR({bd("EnterpriseValue")}/{bd("EBITDA")},"")', 'Enterprise Value / EBITDA'],
                    ['Preço/EBIT', '=IFERROR(B2/INDEX(BaseData!$B:$B,MATCH("EBIT",BaseData!$A:$A,0)),"")', 'MarketCap / EBIT'],
                    ['Preço/EBITDA', '=IFERROR(B2/INDEX(BaseData!$B:$B,MATCH("EBITDA",BaseData!$A:$A,0)),"")', 'MarketCap / EBITDA'],
                    ['Preço/Ativos', '=IFERROR(B2/INDEX(BaseData!$B:$B,MATCH("TotalAssets",BaseData!$A:$A,0)),"")', 'MarketCap / Assets'],
                    ['LPA', f'=IFERROR({bd("EPS")},"")', 'Lucro por Ação'],
                    ['PSR', '=IFERROR(B2/INDEX(BaseData!$B:$B,MATCH("RevenueEnd",BaseData!$A:$A,0)),"")', 'MarketCap / Revenue'],
                    ['Revenue CAGR (Engine %)', f'=IFERROR({bd("RevenueCagrEnginePct")},"")', 'Reference from API indicators'],
                    ['Earnings CAGR (Engine %)', f'=IFERROR({bd("EarningsCagrEnginePct")},"")', 'Reference from API indicators'],
                    ['ROE (Engine %)', f'=IFERROR({bd("RoeEnginePct")},"")', 'Reference from API indicators'],
                    ['EBIT Margin (Engine %)', f'=IFERROR({bd("EbitMarginEnginePct")},"")', 'Reference from API indicators'],
                ],
                columns=['Metric', 'Formula', 'Definition'],
            )
            metrics.to_excel(writer, sheet_name='Metrics', index=False)

            dfc_calc = pd.DataFrame(
                [
                    ['Caixa Líquido Atividades Operacionais', f'=IFERROR({stmt_ref("DFC", "601", default_value=_lookup(dfc, "601") or 0.0)},"")', 'DFC 601'],
                    ['Caixa Líquido Atividades de Investimento', f'=IFERROR({stmt_ref("DFC", "602", default_value=_lookup(dfc, "602") or 0.0)},"")', 'DFC 602'],
                    ['Caixa Líquido Atividades de Financiamento', f'=IFERROR({stmt_ref("DFC", "603", default_value=_lookup(dfc, "603") or 0.0)},"")', 'DFC 603'],
                    ['Variação Cambial s/ Caixa', f'=IFERROR({stmt_ref("DFC", "604", default_value=_lookup(dfc, "604") or 0.0)},"")', 'DFC 604'],
                    ['Aumento (Redução) de Caixa Calculado', '=IFERROR(B2+B3+B4+B5,"")', '601 + 602 + 603 + 604'],
                    ['Aumento (Redução) de Caixa Reportado', f'=IFERROR({stmt_ref("DFC", "605", default_value=_lookup(dfc, "605") or 0.0)},"")', 'DFC 605'],
                    ['Saldo Inicial de Caixa', f'=IFERROR({stmt_ref("DFC", "60501", default_value=_lookup(dfc, "60501") or 0.0)},"")', 'DFC 60501'],
                    ['Saldo Final de Caixa Calculado', '=IFERROR(B7+B6,"")', '60501 + 605'],
                    ['Saldo Final de Caixa Reportado', f'=IFERROR({stmt_ref("DFC", "60502", default_value=_lookup(dfc, "60502") or 0.0)},"")', 'DFC 60502'],
                    ['Diferença de Fechamento', '=IFERROR(B8-B9,"")', 'Calculated final cash - reported final cash'],
                ],
                columns=['Field', 'Formula', 'Definition'],
            )
            dfc_calc.to_excel(writer, sheet_name='DFC_Calc', index=False)

            valuation_sheet = pd.DataFrame(
                [
                    ['Last Price', '=BaseData!B2'],
                    ['DCF/Share (formula)', '=Metrics!B11'],
                    ['Graham (formula)', '=Metrics!B12'],
                    ['DDM (formula)', '=Metrics!B13'],
                    ['DCF Upside %', '=Metrics!B14'],
                    ['Graham Upside %', '=Metrics!B15'],
                    ['DDM Upside %', '=Metrics!B16'],
                    ['Engine DCF/Share (reference)', valuation.dcf_value_per_share if valuation else None],
                    ['Engine Graham (reference)', valuation.graham_intrinsic_value if valuation else None],
                    ['Engine DDM (reference)', valuation.ddm_intrinsic_value if valuation else None],
                    ['Assumptions JSON (reference)', str(valuation.assumptions) if valuation else ''],
                ],
                columns=['Field', 'Value'],
            )
            valuation_sheet.to_excel(writer, sheet_name='Valuation', index=False)

        wb = writer.book
        for ws in wb.worksheets:
            if Alignment and Font and PatternFill:
                for cell in ws[1]:
                    cell.font = Font(bold=True, color='FFFFFF')
                    cell.fill = PatternFill(start_color='1E293B', end_color='1E293B', fill_type='solid')
                    cell.alignment = Alignment(horizontal='center')
            ws.freeze_panes = 'A2'
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                max_len = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 2, 10), 60)
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
                for cell in row:
                    if isinstance(cell.value, (int, float)):
                        cell.number_format = '#,##0.00'

    output.seek(0)
    filename = f'{company.symbol_root}_financials_{start_year}_{end_year}.xlsx'
    return StreamingResponse(
        output,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.get('/{symbol}/{statement_type}/{fiscal_year}', response_model=list[FinancialLineResponse])
async def get_financials(
    symbol: str,
    statement_type: StatementType,
    fiscal_year: int,
    period_type: str = Query(default='annual', pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    rows = await repo.get_financials(company.id, statement_type, fiscal_year, period_type=period_type)
    return [
        FinancialLineResponse(
            line_code=r.line_code,
            line_name=r.line_name,
            value=float(r.value),
            currency=r.currency,
        )
        for r in rows
    ]


@router.get('/{symbol}/years')
async def get_financial_years(
    symbol: str,
    period_type: str | None = Query(default=None, pattern='^(annual|quarterly)$'),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    return await repo.list_available_years(company.id, period_type=period_type)
