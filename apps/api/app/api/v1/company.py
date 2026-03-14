from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.schemas import CompanyResponse, CursorPage
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from packages.auth.jwt import AuthContext
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import (
    FreCapitalSocial,
    FreDistribuicaoCapital,
    FreOutroValorMobiliario,
    FreParticipacaoSociedade,
    FrePosicaoAcionaria,
)
from packages.storage.repositories.companies import CompanyRepository

router = APIRouter(prefix='/company', tags=['company'])


def _yahoo_candidates(symbol: str) -> list[str]:
    s = symbol.upper().replace('.SA', '')
    if s and s[-1].isdigit():
        root = s.rstrip('0123456789')
        return list(dict.fromkeys([f'{s}.SA', f'{root}4.SA', f'{root}3.SA', f'{root}11.SA', f'{root}.SA']))
    return list(dict.fromkeys([f'{s}.SA', f'{s}4.SA', f'{s}3.SA', f'{s}11.SA']))


@router.get('', response_model=CursorPage)
async def list_companies(
    cursor: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sector: str | None = Query(default=None),
    market: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    rows, next_cursor = await repo.list_companies(cursor=cursor, limit=limit, q=q, sector=sector, market=market)
    return CursorPage(items=[CompanyResponse.model_validate(r, from_attributes=True).model_dump() for r in rows], next_cursor=next_cursor)


@router.get('/{symbol}', response_model=CompanyResponse)
async def get_company(
    symbol: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    row = await repo.get_by_symbol(symbol)
    if not row:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')
    return CompanyResponse.model_validate(row, from_attributes=True)


@router.get('/{symbol}/overview')
async def get_company_overview(
    symbol: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    row = await repo.get_by_symbol(symbol)
    if not row:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    provider = YahooProvider(timeout=20.0)
    merged = {}
    try:
        for candidate in _yahoo_candidates(symbol) + _yahoo_candidates(row.symbol_root):
            data = await provider.fetch_company_overview(candidate)
            if data.get('last_price') or data.get('long_name') or data.get('market_cap'):
                merged = data
                break
    finally:
        await provider.close()

    return {
        'symbol': row.symbol_root,
        'legal_name': row.legal_name,
        'market': row.market,
        'sector': row.sector,
        'industry': row.industry,
        'cvm_code': row.cvm_code,
        'fca': {
            'segmento_b3': (row.metadata_json or {}).get('fca_valor_mobiliario', {}).get('segment'),
            'valor_mobiliario': (row.metadata_json or {}).get('fca_valor_mobiliario', {}).get('valor_mobiliario'),
            'codigo_negociacao': (row.metadata_json or {}).get('fca_valor_mobiliario', {}).get('symbol'),
            'cnpj': (row.metadata_json or {}).get('fca_valor_mobiliario', {}).get('cnpj'),
            'categoria_registro_cvm': (row.metadata_json or {}).get('fca_geral', {}).get('Categoria_Registro_CVM'),
            'especie_controle_acionario': (row.metadata_json or {}).get('fca_geral', {}).get('Especie_Controle_Acionario'),
            'pagina_web': (row.metadata_json or {}).get('fca_geral', {}).get('Pagina_Web'),
        },
        'fre_summary': {
            'capital_social_rows': (
                await db.execute(select(func.count()).select_from(FreCapitalSocial).where(FreCapitalSocial.company_id == row.id))
            ).scalar_one(),
            'posicao_acionaria_rows': (
                await db.execute(select(func.count()).select_from(FrePosicaoAcionaria).where(FrePosicaoAcionaria.company_id == row.id))
            ).scalar_one(),
            'distribuicao_capital_rows': (
                await db.execute(
                    select(func.count()).select_from(FreDistribuicaoCapital).where(FreDistribuicaoCapital.company_id == row.id)
                )
            ).scalar_one(),
            'outro_valor_mobiliario_rows': (
                await db.execute(
                    select(func.count()).select_from(FreOutroValorMobiliario).where(FreOutroValorMobiliario.company_id == row.id)
                )
            ).scalar_one(),
            'participacao_sociedade_rows': (
                await db.execute(
                    select(func.count()).select_from(FreParticipacaoSociedade).where(FreParticipacaoSociedade.company_id == row.id)
                )
            ).scalar_one(),
        },
        'yahoo': merged,
    }


@router.get('/{symbol}/fre/years')
async def get_company_fre_years(
    symbol: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    row = await repo.get_by_symbol(symbol)
    if not row:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    years = set()
    for model in [FreCapitalSocial, FrePosicaoAcionaria, FreDistribuicaoCapital, FreOutroValorMobiliario, FreParticipacaoSociedade]:
        vals = (await db.execute(select(model.fiscal_year).where(model.company_id == row.id))).scalars().all()
        years.update(int(v) for v in vals if v is not None)
    return {'symbol': row.symbol_root, 'years': sorted(years)}


@router.get('/{symbol}/fre/{fiscal_year}')
async def get_company_fre(
    symbol: str,
    fiscal_year: int,
    limit: int = Query(default=50, ge=1, le=200),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = CompanyRepository(db)
    row = await repo.get_by_symbol(symbol)
    if not row:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    capital_rows = (
        await db.execute(
            select(FreCapitalSocial)
            .where(FreCapitalSocial.company_id == row.id, FreCapitalSocial.fiscal_year == fiscal_year)
            .order_by(desc(FreCapitalSocial.data_referencia))
            .limit(limit)
        )
    ).scalars().all()
    acionaria_rows = (
        await db.execute(
            select(FrePosicaoAcionaria)
            .where(FrePosicaoAcionaria.company_id == row.id, FrePosicaoAcionaria.fiscal_year == fiscal_year)
            .order_by(desc(FrePosicaoAcionaria.percentual_total_acoes_circulacao), FrePosicaoAcionaria.acionista.asc())
            .limit(limit)
        )
    ).scalars().all()
    distrib_rows = (
        await db.execute(
            select(FreDistribuicaoCapital)
            .where(FreDistribuicaoCapital.company_id == row.id, FreDistribuicaoCapital.fiscal_year == fiscal_year)
            .order_by(desc(FreDistribuicaoCapital.data_referencia))
            .limit(limit)
        )
    ).scalars().all()
    outro_rows = (
        await db.execute(
            select(FreOutroValorMobiliario)
            .where(FreOutroValorMobiliario.company_id == row.id, FreOutroValorMobiliario.fiscal_year == fiscal_year)
            .order_by(desc(FreOutroValorMobiliario.data_referencia))
            .limit(limit)
        )
    ).scalars().all()
    sociedade_rows = (
        await db.execute(
            select(FreParticipacaoSociedade)
            .where(FreParticipacaoSociedade.company_id == row.id, FreParticipacaoSociedade.fiscal_year == fiscal_year)
            .order_by(desc(FreParticipacaoSociedade.participacao_emissor))
            .limit(limit)
        )
    ).scalars().all()

    def _as_float(value):
        try:
            return float(value) if value is not None else None
        except Exception:
            return None

    return {
        'symbol': row.symbol_root,
        'fiscal_year': fiscal_year,
        'capital_social': [
            {
                'tipo_capital': r.tipo_capital,
                'valor_capital': _as_float(r.valor_capital),
                'qtd_on': _as_float(r.quantidade_acoes_ordinarias),
                'qtd_pn': _as_float(r.quantidade_acoes_preferenciais),
                'qtd_total': _as_float(r.quantidade_total_acoes),
                'data_referencia': r.data_referencia.isoformat() if r.data_referencia else None,
            }
            for r in capital_rows
        ],
        'top_acionistas': [
            {
                'acionista': r.acionista,
                'cpf_cnpj': r.cpf_cnpj_acionista,
                'percentual_total_acoes_circulacao': _as_float(r.percentual_total_acoes_circulacao),
                'quantidade_total_acoes_circulacao': _as_float(r.quantidade_total_acoes_circulacao),
                'acionista_controlador': r.acionista_controlador,
            }
            for r in acionaria_rows
        ],
        'distribuicao_capital': [
            {
                'acionistas_pf': r.quantidade_acionistas_pf,
                'acionistas_pj': r.quantidade_acionistas_pj,
                'acionistas_institucionais': r.quantidade_acionistas_institucionais,
                'percentual_total_acoes_circulacao': _as_float(r.percentual_total_acoes_circulacao),
                'quantidade_total_acoes_circulacao': _as_float(r.quantidade_total_acoes_circulacao),
            }
            for r in distrib_rows
        ],
        'outros_valores_mobiliarios': [
            {
                'valor_mobiliario': r.valor_mobiliario,
                'identificacao': r.identificacao_valor_mobiliario,
                'quantidade': _as_float(r.quantidade),
                'valor': _as_float(r.valor),
                'saldo_devedor': _as_float(r.saldo_devedor),
                'data_emissao': r.data_emissao.isoformat() if r.data_emissao else None,
                'data_vencimento': r.data_vencimento.isoformat() if r.data_vencimento else None,
            }
            for r in outro_rows
        ],
        'participacoes_societarias': [
            {
                'razao_social': r.razao_social,
                'cnpj': r.sociedade_cnpj,
                'tipo_sociedade': r.tipo_sociedade,
                'participacao_emissor': _as_float(r.participacao_emissor),
                'valor_mercado': _as_float(r.valor_mercado),
                'valor_contabil': _as_float(r.valor_contabil),
            }
            for r in sociedade_rows
        ],
    }
