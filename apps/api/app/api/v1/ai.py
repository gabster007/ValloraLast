from datetime import datetime, timedelta, timezone
import math

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.analysis import _indicators_for_company, _line_value, _shares_outstanding_from_fre
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from apps.api.app.services.valuation_service import run_valuation_sync
from packages.auth.jwt import AuthContext
from packages.common.settings import get_settings
from packages.domain.enums import StatementType
from packages.storage.models import PriceDaily
from packages.storage.repositories.companies import CompanyRepository

router = APIRouter(prefix='/ai', tags=['ai'])


class AnalystRequest(BaseModel):
    symbol: str = Field(min_length=2, max_length=32)
    fiscal_year: int = Field(default=2024, ge=2010, le=2100)
    question: str = Field(min_length=8, max_length=12000)
    local_only: bool = True
    language: str = 'pt-BR'


class AnalystResponse(BaseModel):
    symbol: str
    fiscal_year: int
    report_html: str
    report_markdown: str
    source_policy: dict[str, object]
    fair_values: dict[str, float | None]
    chart: dict[str, object]


def _price_stats(points: list[float]) -> dict[str, float | None]:
    if len(points) < 2:
        return {'return_percent_1y': None, 'vol_annual_percent': None}
    ret = (points[-1] / points[0] - 1.0) * 100.0 if points[0] else None
    daily = []
    for i in range(1, len(points)):
        prev = points[i - 1]
        cur = points[i]
        if prev:
            daily.append(cur / prev - 1.0)
    vol = None
    if len(daily) >= 2:
        mean = sum(daily) / len(daily)
        var = sum((x - mean) ** 2 for x in daily) / (len(daily) - 1)
        vol = math.sqrt(var) * math.sqrt(252) * 100.0
    return {'return_percent_1y': ret, 'vol_annual_percent': vol}


async def _call_openai_html_report(user_question: str, context: dict, language: str) -> tuple[str, str]:
    settings = get_settings()
    if not settings.openai_api_key:
        md = (
            '## Relatório (modo local, sem OpenAI)\n'
            'OpenAI não configurado no servidor (`OPENAI_API_KEY`).\n\n'
            'Use este contexto local para análise:\n'
            f'`{context}`'
        )
        html = '<h2>Relatório (modo local, sem OpenAI)</h2><p>OpenAI não configurado no servidor.</p>'
        return html, md

    system = (
        'You are Vallora AI Analyst. Use ONLY the provided JSON context. '
        'Do not invent values, do not use external facts. '
        'If data is missing, state "Dado indisponível na base local". '
        f'Respond in {language}. '
        'Output two parts: (1) concise markdown, (2) clean semantic HTML fragment with headings, tables and bullet insights.'
    )
    user = (
        'Pergunta do usuário:\n'
        f'{user_question}\n\n'
        'Contexto JSON (base local):\n'
        f'{context}'
    )
    payload = {
        'model': settings.openai_model,
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': user},
        ],
        'temperature': 0.2,
    }
    async with httpx.AsyncClient(timeout=70.0) as client:
        response = await client.post(
            'https://api.openai.com/v1/chat/completions',
            headers={
                'Authorization': f'Bearer {settings.openai_api_key}',
                'Content-Type': 'application/json',
            },
            json=payload,
        )
    if response.status_code >= 400:
        raise ProblemException(502, 'AI Provider Error', f'OpenAI request failed ({response.status_code})')
    content = response.json()['choices'][0]['message']['content']
    if '```html' in content:
        html = content.split('```html', 1)[1].split('```', 1)[0].strip()
    else:
        html = f'<pre>{content}</pre>'
    markdown = content
    return html, markdown


@router.post('/analyst', response_model=AnalystResponse)
async def analyst_report(
    payload: AnalystRequest,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    symbol = payload.symbol.upper().replace('.SA', '')
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    # Strict local-only mode by default and enforced if requested by user.
    force_local = payload.local_only or 'meus dados' in payload.question.lower() or 'my data' in payload.question.lower()
    if not force_local:
        # We currently support local-only analysis in this endpoint.
        raise ProblemException(400, 'Invalid Request', 'This analyst endpoint currently supports only local data mode.')

    dre = await repo.get_financials(company.id, StatementType.DRE, payload.fiscal_year)
    bpa = await repo.get_financials(company.id, StatementType.BPA, payload.fiscal_year)
    bpp = await repo.get_financials(company.id, StatementType.BPP, payload.fiscal_year)
    dfc = await repo.get_financials(company.id, StatementType.DFC, payload.fiscal_year)
    indicators = await _indicators_for_company(
        repo=repo,
        db=db,
        company_id=company.id,
        fiscal_year=payload.fiscal_year,
        symbol_root=company.symbol_root,
        allow_yahoo_fallback=False,
    )

    shares = await _shares_outstanding_from_fre(db, company.id, payload.fiscal_year)
    market_price = indicators.get('valuation', {}).get('market_price')
    eps = indicators.get('valuation', {}).get('eps')
    bvps = indicators.get('valuation', {}).get('book_value_per_share')
    graham = math.sqrt(22.5 * eps * bvps) if eps and bvps and eps > 0 and bvps > 0 else None

    cfo = _line_value(dfc, ('601', '6.01')) or 0.0
    capex = _line_value(dfc, ('60205', '6.02.05', '602', '6.02')) or 0.0
    current_cf = cfo + capex
    if current_cf <= 0:
        current_cf = abs((_line_value(dre, ('31101', '3.11.01', '311', '3.11')) or 1.0)) * 0.8
    dcf = None
    if shares and shares > 0:
        try:
            dcf = float(
                run_valuation_sync(
                    {
                        'model_type': 'fcff',
                        'current_cash_flow': float(current_cf),
                        'growth_rate': 0.05,
                        'terminal_growth': 0.03,
                        'discount_rate': 0.12,
                        'forecast_years': 5,
                        'net_debt': float((bpp and ((_line_value(bpp, ('20104', '2.01.04')) or 0.0) + (_line_value(bpp, ('20201', '2.02.01')) or 0.0))) or 0.0),
                        'shares_outstanding': float(shares),
                    }
                )['base']['value_per_share']
            )
        except Exception:
            dcf = None

    trailing_dividend = None
    dividend_paid = _line_value(dfc, ('60304', '6.03.04', '6030401', '6030402'))
    if dividend_paid and shares and shares > 0:
        trailing_dividend = abs(float(dividend_paid)) / float(shares)
    ddm = None
    if trailing_dividend and trailing_dividend > 0:
        required = 0.11
        growth = 0.04
        if required > growth:
            ddm = (trailing_dividend * (1 + growth)) / (required - growth)

    now = datetime.now(timezone.utc)
    start = now - timedelta(days=365)
    price_rows = (
        await db.execute(
            select(PriceDaily.ts, PriceDaily.close)
            .where(PriceDaily.company_id == company.id, PriceDaily.ts >= start)
            .order_by(PriceDaily.ts.asc())
        )
    ).all()
    chart_points = [{'date': ts.date().isoformat(), 'price': float(close)} for ts, close in price_rows]
    stats = _price_stats([float(close) for _, close in price_rows])
    fair_line = {
        'dcf': dcf,
        'graham': graham,
        'ddm': ddm,
        'market_price': float(market_price) if market_price is not None else None,
    }

    context = {
        'company': {
            'symbol': company.symbol_root,
            'name': company.legal_name,
            'market': company.market,
            'sector': company.sector,
            'industry': company.industry,
            'fiscal_year': payload.fiscal_year,
        },
        'financials': {
            'revenue_301': _line_value(dre, ('301', '3.01')),
            'ebit_305': _line_value(dre, ('305', '3.05')),
            'net_income_31101': _line_value(dre, ('31101', '3.11.01')),
            'equity_203': _line_value(bpp, ('203', '2.03')),
            'assets_1': _line_value(bpa, ('1', '1.00')),
            'cash_10101': _line_value(bpa, ('10101', '1.01.01')),
            'cfo_601': _line_value(dfc, ('601', '6.01')),
            'dividends_60304': _line_value(dfc, ('60304', '6.03.04')),
        },
        'indicators': indicators,
        'fair_values': fair_line,
        'price_stats_1y': stats,
    }

    html, markdown = await _call_openai_html_report(payload.question, context, payload.language)

    return AnalystResponse(
        symbol=company.symbol_root,
        fiscal_year=payload.fiscal_year,
        report_html=html,
        report_markdown=markdown,
        source_policy={
            'local_only_enforced': True,
            'used_local_data': True,
            'used_external_data': False,
            'external_sources': [],
            'note': 'Analysis generated only from Vallora local database and internal calculations.',
        },
        fair_values=fair_line,
        chart={
            'price_points': chart_points,
            'fair_value_lines': fair_line,
        },
    )
