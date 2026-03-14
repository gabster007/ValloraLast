import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.schemas import PricePoint, PriceSeriesResponse
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from packages.auth.jwt import AuthContext
from packages.common.cache import cache
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import PriceDaily
from packages.storage.repositories.companies import CompanyRepository

router = APIRouter(prefix='/prices', tags=['prices'])


def _normalize_seed(seed: str) -> str:
    s = seed.strip().upper()
    if s.endswith('.SA'):
        s = s[:-3]
    return s


def _candidate_symbols(*seeds: str) -> list[str]:
    candidates: list[str] = []
    for seed in seeds:
        s = _normalize_seed(seed)
        if not s:
            continue
        if s[-1].isdigit():
            base = s.rstrip('0123456789')
            candidates.append(f'{s}.SA')
            if base:
                candidates.extend([f'{base}4.SA', f'{base}3.SA', f'{base}11.SA', f'{base}5.SA', f'{base}6.SA', f'{base}.SA'])
        else:
            candidates.extend([f'{s}.SA', f'{s}4.SA', f'{s}3.SA', f'{s}11.SA', f'{s}5.SA', f'{s}6.SA'])
    return list(dict.fromkeys(candidates))


def _period_days(period: str) -> int:
    token = period.lower().strip()
    mapping = {'1m': 31, '3m': 93, '6m': 186, '1y': 366, '3y': 1096, '5y': 1827, '10y': 3653}
    return mapping.get(token, 366)


@router.get('/{symbol}/{period}', response_model=PriceSeriesResponse)
async def get_prices(
    symbol: str,
    period: str,
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    key = f'prices:{symbol}:{period}'
    try:
        cached = await cache.get_json(key)
        if cached:
            return PriceSeriesResponse(**cached)
    except Exception:
        cached = None

    repo = CompanyRepository(db)
    company = await repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    lookback_days = _period_days(period)
    start_ts = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    q = (
        select(PriceDaily)
        .where(PriceDaily.company_id == company.id, PriceDaily.ts >= start_ts)
        .order_by(PriceDaily.ts.desc())
        .limit(4000)
    )
    rows = (await db.execute(q)).scalars().all()

    if not rows:
        provider = YahooProvider(timeout=20.0)
        end = await provider.latest_trading_date()
        start = end - timedelta(days=lookback_days)
        meta = company.metadata_json or {}
        candidates = _candidate_symbols(
            symbol,
            company.symbol_root,
            str(meta.get('yahoo_symbol') or ''),
            str(meta.get('issuingCompany') or ''),
        )
        fetched = []
        for candidate in candidates:
            try:
                fetched = await provider.fetch_prices(candidate, start=start, end=end)
            except Exception:
                fetched = []
            if fetched:
                break
        await provider.close()

        if fetched:
            await db.execute(delete(PriceDaily).where(PriceDaily.company_id == company.id, PriceDaily.ts >= start_ts))
            db.add_all(
                [
                    PriceDaily(
                        id=uuid.uuid4(),
                        company_id=company.id,
                        ts=p['ts'],
                        open=p.get('open') or p.get('close') or 0.0,
                        high=p.get('high') or p.get('close') or 0.0,
                        low=p.get('low') or p.get('close') or 0.0,
                        close=p.get('close') or 0.0,
                        volume=p.get('volume') or 0.0,
                        source_snapshot_id=None,
                    )
                    for p in fetched
                    if p.get('close') is not None
                ]
            )
            await db.commit()

        points = [PricePoint(ts=p['ts'], close=p['close']) for p in fetched if p.get('close') is not None]
        payload = PriceSeriesResponse(symbol=symbol.upper(), period=period, points=points).model_dump(mode='json')
        try:
            await cache.set_json(key, payload, ttl_seconds=60)
        except Exception:
            pass
        return PriceSeriesResponse(**payload)

    points = [PricePoint(ts=r.ts, close=r.close) for r in reversed(rows)]
    payload = PriceSeriesResponse(symbol=symbol.upper(), period=period, points=points).model_dump(mode='json')
    try:
        await cache.set_json(key, payload, ttl_seconds=60)
    except Exception:
        pass
    return PriceSeriesResponse(**payload)
