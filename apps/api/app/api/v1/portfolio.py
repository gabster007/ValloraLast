import uuid
from datetime import datetime
from datetime import timedelta, timezone
from urllib.parse import quote

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from apps.api.app.api.v1.schemas import (
    CompetitionCreateRequest,
    CompetitionJoinRequest,
    CompetitionPerformanceResponse,
    CompetitionResponse,
    CursorPage,
    PositionCreateRequest,
    PositionPerformanceResponse,
    PositionResponse,
    WalletCreateRequest,
    WalletPerformanceResponse,
    WalletResponse,
)
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.idempotency import get_cached_idempotent_response, store_idempotent_response
from apps.api.app.core.problem import ProblemException
from packages.auth.jwt import AuthContext
from packages.providers.bcb.client import BCBProvider
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import AnalysisResult, Company, PriceDaily, User
from packages.storage.repositories.wallets import WalletRepository

router = APIRouter(prefix='/portfolio', tags=['portfolio'])


def _period_days(period: str) -> int:
    return {'1m': 31, '3m': 93, '6m': 186, '1y': 365, '3y': 1095, '5y': 1825}.get(period, 365)


def _align_to_dates(
    series: list[dict[str, float | str]],
    target_dates: list[str],
    value_key: str = 'value',
) -> list[dict[str, float | str]]:
    if not target_dates:
        return []
    src = {str(p['date']): float(p[value_key]) for p in series if p.get('date') is not None and p.get(value_key) is not None}
    out: list[dict[str, float | str]] = []
    last_value = None
    for d in sorted(target_dates):
        if d in src:
            last_value = src[d]
        if last_value is None:
            continue
        out.append({'date': d, 'value': last_value})
    if not out:
        return []
    base = float(out[0]['value'])
    result = []
    for p in out:
        v = float(p['value'])
        ret = ((v / base) - 1.0) * 100.0 if base > 0 else 0.0
        result.append({'date': str(p['date']), 'value': v, 'return_percent': ret})
    return result


def _symbol_candidates(symbol: str) -> list[str]:
    s = symbol.upper().replace('.SA', '')
    root = s[:4]
    return list(dict.fromkeys([f'{s}.SA', f'{root}4.SA', f'{root}3.SA', f'{root}11.SA']))


def _last_price_from_history(history: list[dict[str, object]]) -> float | None:
    if not history:
        return None
    for point in reversed(history):
        close = point.get('close')
        if close is None:
            continue
        try:
            value = float(close)
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


def _competition_user_key(ctx: AuthContext) -> str:
    # Always use the external auth subject for competition membership.
    return str(ctx.user_id).strip()


def _same_user(a: str | None, b: str | None) -> bool:
    return (a or '').strip().lower() == (b or '').strip().lower()


def _user_label(email: str | None, fallback_user_id: str) -> str:
    if email:
        local = email.split('@', 1)[0].strip()
        if local:
            return local
    return fallback_user_id[:8]


def _ctx_display_name(ctx: AuthContext) -> str:
    name = str(ctx.raw_claims.get('name') or '').strip()
    if name:
        return name
    return _user_label(ctx.email, str(ctx.user_id))


async def _db_price_history(
    db: AsyncSession,
    company_id: uuid.UUID,
    start: datetime,
) -> list[dict[str, object]]:
    rows = (
        await db.execute(
            select(PriceDaily.ts, PriceDaily.close)
            .where(PriceDaily.company_id == company_id, PriceDaily.ts >= start)
            .order_by(PriceDaily.ts.asc())
        )
    ).all()
    return [{'ts': r.ts, 'close': float(r.close)} for r in rows if r.close is not None]


async def _local_proxy_benchmark_series(
    db: AsyncSession,
    start: datetime,
    end: datetime,
) -> list[dict[str, object]]:
    proxy_roots = ['VALE', 'ITUB', 'BBDC', 'ABEV', 'WEGE', 'BBAS']
    proxy_ids = (
        await db.execute(select(Company.id).where(Company.symbol_root.in_(proxy_roots)))
    ).scalars().all()
    if not proxy_ids:
        return []

    rows = (
        await db.execute(
            select(PriceDaily.company_id, PriceDaily.ts, PriceDaily.close)
            .where(PriceDaily.company_id.in_(proxy_ids), PriceDaily.ts >= start, PriceDaily.ts <= end)
            .order_by(PriceDaily.company_id.asc(), PriceDaily.ts.asc())
        )
    ).all()
    if not rows:
        return []

    by_proxy: dict[str, dict[str, float]] = {}
    for company_id, ts, close in rows:
        if close is None:
            continue
        by_proxy.setdefault(str(company_id), {})[ts.date().isoformat()] = float(close)

    bench_ret_by_day: dict[str, list[float]] = {}
    for series in by_proxy.values():
        dates = sorted(series.keys())
        for i in range(1, len(dates)):
            d0, d1 = dates[i - 1], dates[i]
            p0, p1 = series[d0], series[d1]
            if p0 > 0:
                bench_ret_by_day.setdefault(d1, []).append((p1 / p0) - 1.0)

    if not bench_ret_by_day:
        return []

    ordered_dates = sorted(bench_ret_by_day.keys())
    level = 100.0
    out: list[dict[str, object]] = []
    if ordered_dates:
        first_dt = datetime.fromisoformat(ordered_dates[0]).replace(tzinfo=timezone.utc)
        out.append({'ts': first_dt, 'close': level})
    for d in ordered_dates:
        returns = bench_ret_by_day.get(d) or []
        if not returns:
            continue
        level *= (1.0 + float(np.mean(returns)))
        out.append({'ts': datetime.fromisoformat(d).replace(tzinfo=timezone.utc), 'close': level})
    return out


async def _ensure_user(db: AsyncSession, ctx: AuthContext) -> uuid.UUID:
    external_id = str(ctx.raw_claims.get('db_user_id') or ctx.user_id)
    row = (await db.execute(select(User).where(User.external_auth_id == external_id).limit(1))).scalar_one_or_none()
    if row:
        return row.id

    try:
        user_id = uuid.UUID(external_id)
    except ValueError:
        user_id = uuid.uuid5(uuid.NAMESPACE_URL, external_id)

    user = User(
        id=user_id,
        tenant_id=ctx.tenant_id,
        external_auth_id=external_id,
        email=(ctx.email or f'{external_id}@local.vallora.dev')[:255],
        role=(ctx.roles[0] if ctx.roles else 'user'),
        status='active',
    )
    db.add(user)
    await db.flush()
    return user_id


async def _wallet_return_series(
    db: AsyncSession,
    positions,
    period: str,
    provider: YahooProvider,
) -> dict:
    position_rows: list[PositionPerformanceResponse] = []
    invested_total = 0.0
    market_total = 0.0
    asset_price_by_date: dict[str, dict[str, float]] = {}
    asset_value_by_date: dict[str, dict[str, float]] = {}
    sector_value_by_date: dict[str, dict[str, float]] = {}
    sector_by_symbol: dict[str, str] = {}
    opened_by_symbol: dict[str, datetime] = {}
    qty_by_symbol: dict[str, float] = {}
    cost_by_symbol: dict[str, float] = {}
    portfolio_daily_return_decimal: dict[str, float] = {}
    period_days = _period_days(period)
    start_ts = datetime.now(timezone.utc) - timedelta(days=period_days + 5)

    aggregated: dict[str, dict[str, object]] = {}
    for pos in positions:
        symbol = pos.symbol.upper()
        opened_at = pos.opened_at if pos.opened_at.tzinfo else pos.opened_at.replace(tzinfo=timezone.utc)
        cur = aggregated.get(symbol)
        if cur is None:
            aggregated[symbol] = {
                'symbol': symbol,
                'quantity': float(pos.quantity),
                'cost_value': float(pos.quantity * pos.avg_cost),
                'opened_at': opened_at,
            }
        else:
            cur['quantity'] = float(cur['quantity']) + float(pos.quantity)
            cur['cost_value'] = float(cur['cost_value']) + float(pos.quantity * pos.avg_cost)
            cur['opened_at'] = min(cur['opened_at'], opened_at)

    for bundle in aggregated.values():
        symbol = str(bundle['symbol'])
        qty = float(bundle['quantity'])
        invested = float(bundle['cost_value'])
        avg_cost = (invested / qty) if qty > 0 else 0.0
        opened_at = bundle['opened_at']
        invested_total += invested
        qty_by_symbol[symbol] = qty
        cost_by_symbol[symbol] = avg_cost
        opened_by_symbol[symbol] = opened_at

        company = (
            await db.execute(
                select(Company).where(or_(Company.symbol_root == symbol, Company.symbol_root == symbol[:4])).limit(1)
                )
            ).scalar_one_or_none()
        current_price = None
        sector = 'Other'
        history = []
        if company:
            sector = str(company.sector or 'Other')
            sector_by_symbol[symbol] = sector
            current_price = (
                await db.execute(
                    select(PriceDaily.close).where(PriceDaily.company_id == company.id).order_by(PriceDaily.ts.desc()).limit(1)
                )
            ).scalar_one_or_none()

        if current_price is None:
            for yahoo_symbol in _symbol_candidates(symbol):
                try:
                    prices = await provider.fetch_prices(
                        yahoo_symbol,
                        start=(datetime.now(timezone.utc) - timedelta(days=20)).date(),
                        end=datetime.now(timezone.utc).date(),
                    )
                    if prices:
                        current_price = float(prices[-1]['close'])
                        break
                except Exception:
                    continue

        if company:
            history = await _db_price_history(db, company.id, start_ts)
        if not history:
            for yahoo_symbol in _symbol_candidates(symbol):
                try:
                    history = await provider.fetch_prices(
                        yahoo_symbol,
                        start=start_ts.date(),
                        end=datetime.now(timezone.utc).date(),
                    )
                    if history:
                        break
                except Exception:
                    continue
        if current_price is None:
            current_price = _last_price_from_history(history)
        for point in history:
            d = point['ts'].date().isoformat()
            asset_price_by_date.setdefault(symbol, {})
            asset_price_by_date[symbol][d] = float(point['close'])

        if current_price is None and avg_cost > 0:
            current_price = avg_cost

        market_value = float(qty * current_price) if current_price is not None else None
        pnl_value = (market_value - invested) if market_value is not None else None
        pnl_percent = ((pnl_value / invested) * 100.0) if (pnl_value is not None and invested > 0) else None
        if market_value is not None:
            market_total += market_value

        position_rows.append(
            PositionPerformanceResponse(
                symbol=symbol,
                quantity=qty,
                avg_cost=avg_cost,
                current_price=float(current_price) if current_price is not None else None,
                invested_value=invested,
                market_value=market_value,
                pnl_value=pnl_value,
                pnl_percent=pnl_percent,
            )
        )

    # Build a consistent calendar from all assets and forward-fill prices to avoid artificial jumps.
    all_dates = sorted({d for values in asset_price_by_date.values() for d in values.keys()})
    portfolio_series: list[dict[str, float | str]] = []
    portfolio_returns_by_date: dict[str, float] = {}

    if all_dates:
        running_price: dict[str, float] = {}
        previous_day_symbol_values: dict[str, float] = {}
        nav_level = 100.0
        for d in all_dates:
            date_obj = datetime.fromisoformat(d).replace(tzinfo=timezone.utc)
            daily_total = 0.0
            daily_invested = 0.0
            current_day_symbol_values: dict[str, float] = {}
            for sym, prices in asset_price_by_date.items():
                if d in prices:
                    running_price[sym] = prices[d]
                if sym not in running_price:
                    continue
                opened = opened_by_symbol.get(sym)
                if opened and date_obj.date() < opened.date():
                    continue
                qty = qty_by_symbol.get(sym, 0.0)
                px = running_price[sym]
                value = px * qty
                daily_total += value
                daily_invested += qty * cost_by_symbol.get(sym, 0.0)
                current_day_symbol_values[sym] = value

                asset_value_by_date.setdefault(sym, {})
                asset_value_by_date[sym][d] = value
                sector = sector_by_symbol.get(sym, 'Other')
                sector_value_by_date.setdefault(sector, {})
                sector_value_by_date[sector][d] = sector_value_by_date[sector].get(d, 0.0) + value

            if daily_total <= 0:
                continue
            prev_holdings_total = 0.0
            current_value_on_prev_holdings = 0.0
            for sym, prev_value in previous_day_symbol_values.items():
                if prev_value <= 0:
                    continue
                cur_value = current_day_symbol_values.get(sym)
                if cur_value is None:
                    continue
                prev_holdings_total += prev_value
                current_value_on_prev_holdings += cur_value

            daily_return_decimal = 0.0
            if prev_holdings_total > 0:
                daily_return_decimal = (current_value_on_prev_holdings / prev_holdings_total) - 1.0
                nav_level *= (1.0 + daily_return_decimal)
                portfolio_daily_return_decimal[d] = daily_return_decimal

            total_return_percent = ((nav_level / 100.0) - 1.0) * 100.0
            portfolio_series.append(
                {
                    'date': d,
                    'value': daily_total,
                    'return_percent': total_return_percent,
                    'nav_value': nav_level,
                }
            )
            previous_day_symbol_values = current_day_symbol_values

    sorted_dates = [str(p['date']) for p in portfolio_series]
    portfolio_values_by_date = {str(p['date']): float(p['value']) for p in portfolio_series}
    portfolio_nav_by_date = {str(p['date']): float(p.get('nav_value', 100.0)) for p in portfolio_series}
    for d, ret in portfolio_daily_return_decimal.items():
        portfolio_returns_by_date[d] = ret * 100.0

    asset_series: dict[str, list[dict[str, float | str]]] = {}
    asset_return_by_symbol: dict[str, dict[str, float]] = {}
    for sym, values in asset_value_by_date.items():
        dates = sorted(values.keys())
        if not dates:
            continue
        base = values[dates[0]]
        series = []
        returns = {}
        for d in dates:
            v = values[d]
            series.append({'date': d, 'value': v, 'return_percent': ((v / base) - 1.0) * 100.0 if base > 0 else 0.0})
        for i in range(1, len(dates)):
            prev = values[dates[i - 1]]
            cur = values[dates[i]]
            if prev > 0:
                returns[dates[i]] = ((cur / prev) - 1.0) * 100.0
        asset_series[sym] = series
        asset_return_by_symbol[sym] = returns

    sector_series: dict[str, list[dict[str, float | str]]] = {}
    sector_return_by_name: dict[str, dict[str, float]] = {}
    for sec, values in sector_value_by_date.items():
        dates = sorted(values.keys())
        if not dates:
            continue
        base = values[dates[0]]
        series = []
        returns = {}
        for d in dates:
            v = values[d]
            series.append({'date': d, 'value': v, 'return_percent': ((v / base) - 1.0) * 100.0 if base > 0 else 0.0})
        for i in range(1, len(dates)):
            prev = values[dates[i - 1]]
            cur = values[dates[i]]
            if prev > 0:
                returns[dates[i]] = ((cur / prev) - 1.0) * 100.0
        sector_series[sec] = series
        sector_return_by_name[sec] = returns

    correlation_matrix: dict[str, dict[str, float]] = {}
    if asset_return_by_symbol:
        frame = pd.DataFrame(asset_return_by_symbol).dropna(how='all')
        if not frame.empty:
            corr = frame.corr()
            correlation_matrix = {
                str(col): {str(idx): float(val) for idx, val in corr[col].fillna(0.0).items()} for col in corr.columns
            }
    sector_correlation_matrix: dict[str, dict[str, float]] = {}
    if sector_return_by_name:
        frame = pd.DataFrame(sector_return_by_name).dropna(how='all')
        if not frame.empty:
            corr = frame.corr()
            sector_correlation_matrix = {
                str(col): {str(idx): float(val) for idx, val in corr[col].fillna(0.0).items()} for col in corr.columns
            }

    rebalance_suggestions: list[dict[str, float | str]] = []
    ticker_allocation: list[dict[str, float | str]] = []
    sector_totals: dict[str, float] = {}
    valid_positions = [p for p in position_rows if p.market_value is not None]
    if valid_positions:
        target_weight = 1.0 / len(valid_positions)
        for p in valid_positions:
            current_weight = (float(p.market_value) / market_total) if market_total > 0 else 0.0
            target_value = market_total * target_weight
            delta = target_value - float(p.market_value)
            action = 'buy' if delta > 0 else 'sell'
            rebalance_suggestions.append(
                {
                    'symbol': p.symbol,
                    'current_weight_percent': current_weight * 100.0,
                    'target_weight_percent': target_weight * 100.0,
                    'delta_value': delta,
                    'action': action,
                }
            )
            sec = sector_by_symbol.get(p.symbol, 'Other')
            ticker_allocation.append(
                {
                    'symbol': p.symbol,
                    'sector': sec,
                    'value': float(p.market_value),
                    'weight_percent': current_weight * 100.0,
                }
            )
            sector_totals[sec] = sector_totals.get(sec, 0.0) + float(p.market_value)

    sector_allocation = [
        {'sector': sec, 'value': value, 'weight_percent': (value / market_total * 100.0) if market_total > 0 else 0.0}
        for sec, value in sorted(sector_totals.items(), key=lambda x: x[1], reverse=True)
    ]

    max_drawdown = None
    annualized_return = None
    annualized_volatility = None
    if sorted_dates:
        values = np.array([portfolio_nav_by_date[d] for d in sorted_dates], dtype=float)
        running_max = np.maximum.accumulate(values)
        drawdowns = (values / running_max - 1.0) * 100.0
        max_drawdown = float(drawdowns.min()) if len(drawdowns) else None
    trading_days = len(sorted_dates)
    if portfolio_returns_by_date:
        daily = np.array(list(portfolio_returns_by_date.values()), dtype=float) / 100.0
        if len(daily) >= 20:
            annualized_volatility = float(daily.std(ddof=1) * np.sqrt(252) * 100.0)
        if len(daily) >= 126 and portfolio_series:
            first_value = float(portfolio_series[0].get('nav_value', 100.0))
            last_value = float(portfolio_series[-1].get('nav_value', 100.0))
            if first_value > 0 and last_value > 0:
                cumulative = last_value / first_value
                years = max(trading_days / 252.0, 1e-6)
                annualized_return = ((cumulative ** (1.0 / years)) - 1.0) * 100.0

    efficient_frontier: list[dict[str, float]] = []
    efficient_frontier_line: list[dict[str, float]] = []
    optimal_portfolio: dict[str, float] | None = None
    if asset_return_by_symbol and len(asset_return_by_symbol) >= 2:
        frame = pd.DataFrame(asset_return_by_symbol).dropna()
        if frame.shape[0] >= 60 and len(asset_return_by_symbol) >= 3:
            mu = frame.mean().values / 100.0
            cov = frame.cov().values / 10000.0
            np.random.seed(42)
            for _ in range(150):
                w = np.random.random(len(mu))
                w = w / w.sum()
                ret = float(np.dot(w, mu) * 252.0 * 100.0)
                risk = float(np.sqrt(np.dot(w.T, np.dot(cov * 252.0, w))) * 100.0)
                sharpe = ret / risk if risk > 0 else 0.0
                efficient_frontier.append({'risk': risk, 'return': ret, 'sharpe': sharpe})
            efficient_frontier.sort(key=lambda x: x['risk'])
            if efficient_frontier:
                optimal_portfolio = max(efficient_frontier, key=lambda p: p['sharpe'])
                running_best = -1e9
                for p in efficient_frontier:
                    if p['return'] >= running_best:
                        efficient_frontier_line.append({'risk': p['risk'], 'return': p['return'], 'sharpe': p['sharpe']})
                        running_best = p['return']

    return {
        'portfolio_series': portfolio_series,
        'position_rows': position_rows,
        'invested_total': invested_total,
        'market_total': market_total,
        'correlation_matrix': correlation_matrix,
        'sector_correlation_matrix': sector_correlation_matrix,
        'rebalance_suggestions': rebalance_suggestions,
        'ticker_allocation': ticker_allocation,
        'sector_allocation': sector_allocation,
        'asset_series': asset_series,
        'sector_series': sector_series,
        'max_drawdown_percent': max_drawdown,
        'annualized_return_percent': annualized_return,
        'annualized_volatility_percent': annualized_volatility,
        'efficient_frontier': efficient_frontier,
        'efficient_frontier_line': efficient_frontier_line,
        'optimal_portfolio': optimal_portfolio,
        'portfolio_returns_by_date': portfolio_returns_by_date,
    }


@router.post('/wallets', response_model=WalletResponse)
async def create_wallet(
    request: Request,
    payload: WalletCreateRequest,
    idempotency_key: str | None = Header(default=None, alias='Idempotency-Key'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    cached = await get_cached_idempotent_response(request, ctx, idempotency_key)
    if cached:
        return WalletResponse(**cached)

    repo = WalletRepository(db)
    user_id = await _ensure_user(db, ctx)
    wallet = await repo.create_wallet(ctx.tenant_id, user_id, payload.name, payload.base_currency)
    await db.commit()
    response = WalletResponse(
        id=wallet.id,
        tenant_id=wallet.tenant_id,
        owner_user_id=wallet.owner_user_id,
        name=wallet.name,
        base_currency=wallet.base_currency,
        created_at=wallet.created_at,
        positions=[],
    )
    await store_idempotent_response(request, ctx, idempotency_key, response.model_dump(mode='json'))
    return response


@router.get('/wallets', response_model=CursorPage)
async def list_wallets(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    user_id = await _ensure_user(db, ctx)
    cursor_created_at = None
    cursor_id = None
    if cursor:
        try:
            created_at_raw, id_raw = cursor.split('|', 1)
            cursor_created_at = datetime.fromisoformat(created_at_raw)
            cursor_id = uuid.UUID(id_raw)
        except ValueError as exc:
            raise ProblemException(400, 'Bad Request', 'Invalid cursor format') from exc

    repo = WalletRepository(db)
    rows, next_cursor = await repo.list_wallets(
        tenant_id=ctx.tenant_id,
        owner_user_id=user_id,
        cursor_created_at=cursor_created_at,
        cursor_id=cursor_id,
        limit=limit,
    )
    return CursorPage(items=[WalletResponse.model_validate(r, from_attributes=True).model_dump(mode='json') for r in rows], next_cursor=next_cursor)


@router.post('/wallets/{wallet_id}/positions', response_model=PositionResponse)
async def add_position(
    request: Request,
    wallet_id: uuid.UUID,
    payload: PositionCreateRequest,
    idempotency_key: str | None = Header(default=None, alias='Idempotency-Key'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    cached = await get_cached_idempotent_response(request, ctx, idempotency_key)
    if cached:
        return PositionResponse(**cached)

    repo = WalletRepository(db)
    user_id = await _ensure_user(db, ctx)
    wallet = await repo.get_wallet(ctx.tenant_id, wallet_id, owner_user_id=user_id)
    if not wallet:
        raise ProblemException(404, 'Not Found', 'Wallet not found')

    opened_at = payload.bought_at
    if opened_at and opened_at.tzinfo is None:
        opened_at = opened_at.replace(tzinfo=timezone.utc)
    pos = await repo.add_position(
        wallet_id=wallet_id,
        symbol=payload.symbol,
        quantity=payload.quantity,
        avg_cost=payload.avg_cost,
        opened_at=opened_at,
    )
    await db.commit()
    response = PositionResponse(
        id=pos.id,
        symbol=pos.symbol,
        quantity=pos.quantity,
        avg_cost=pos.avg_cost,
        opened_at=pos.opened_at,
    )
    await store_idempotent_response(request, ctx, idempotency_key, response.model_dump(mode='json'))
    return response


@router.delete('/wallets/{wallet_id}')
async def delete_wallet(
    wallet_id: uuid.UUID,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = WalletRepository(db)
    user_id = await _ensure_user(db, ctx)
    deleted = await repo.delete_wallet(ctx.tenant_id, wallet_id, owner_user_id=user_id)
    if not deleted:
        raise ProblemException(404, 'Not Found', 'Wallet not found')
    await db.commit()
    return {'status': 'deleted'}


@router.delete('/wallets/{wallet_id}/positions/{position_id}')
async def delete_position(
    wallet_id: uuid.UUID,
    position_id: uuid.UUID,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = WalletRepository(db)
    user_id = await _ensure_user(db, ctx)
    wallet = await repo.get_wallet(ctx.tenant_id, wallet_id, owner_user_id=user_id)
    if not wallet:
        raise ProblemException(404, 'Not Found', 'Wallet not found')
    deleted = await repo.remove_position(wallet_id, position_id)
    if not deleted:
        raise ProblemException(404, 'Not Found', 'Position not found')
    await db.commit()
    return {'status': 'deleted'}


@router.get('/wallets/{wallet_id}/performance', response_model=WalletPerformanceResponse)
async def wallet_performance(
    wallet_id: uuid.UUID,
    period: str = Query(default='1y'),
    benchmark: str = Query(default='^BVSP'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = WalletRepository(db)
    user_id = await _ensure_user(db, ctx)
    wallet = await repo.get_wallet(ctx.tenant_id, wallet_id, owner_user_id=user_id)
    if not wallet:
        raise ProblemException(404, 'Not Found', 'Wallet not found')

    provider = YahooProvider(timeout=20.0)
    cdi_provider = BCBProvider(timeout=20.0)
    try:
        positions = await repo.list_positions(wallet_id)
        metrics = await _wallet_return_series(
            db=db,
            positions=positions,
            period=period,
            provider=provider,
        )
        portfolio_series = metrics['portfolio_series']
        position_rows = metrics['position_rows']
        invested_total = float(metrics['invested_total'])
        market_total = float(metrics['market_total'])
        correlation_matrix = metrics['correlation_matrix']
        sector_correlation_matrix = metrics['sector_correlation_matrix']
        rebalance_suggestions = metrics['rebalance_suggestions']
        ticker_allocation = metrics['ticker_allocation']
        sector_allocation = metrics['sector_allocation']
        asset_series = metrics['asset_series']
        sector_series = metrics['sector_series']
        max_drawdown_percent = metrics['max_drawdown_percent']
        annualized_return_percent = metrics['annualized_return_percent']
        annualized_volatility_percent = metrics['annualized_volatility_percent']
        efficient_frontier = metrics['efficient_frontier']

        pnl_total = market_total - invested_total
        pnl_percent = (pnl_total / invested_total * 100.0) if invested_total > 0 else 0.0

        period_days = _period_days(period)
        benchmark_start = datetime.now(timezone.utc) - timedelta(days=period_days + 5)
        benchmark_prices = await provider.fetch_prices(
            benchmark,
            start=benchmark_start.date(),
            end=datetime.now(timezone.utc).date(),
        )
        if not benchmark_prices and benchmark == '^BVSP':
            benchmark_prices = await _local_proxy_benchmark_series(
                db,
                start=benchmark_start,
                end=datetime.now(timezone.utc),
            )
        benchmark_return = None
        if len(benchmark_prices) >= 2:
            first = float(benchmark_prices[0]['close'])
            last = float(benchmark_prices[-1]['close'])
            if first > 0:
                benchmark_return = ((last / first) - 1.0) * 100.0

        try:
            cdi_raw = await cdi_provider.fetch_cdi(
                start=(datetime.now(timezone.utc) - timedelta(days=period_days + 10)).date(),
                end=datetime.now(timezone.utc).date(),
            )
        except Exception:
            cdi_raw = []
    finally:
        await provider.close()
        await cdi_provider.close()

    benchmark_series = []
    if benchmark_prices:
        base = float(benchmark_prices[0]['close'])
        for p in benchmark_prices:
            close = float(p['close'])
            ret = ((close / base) - 1.0) * 100.0 if base > 0 else 0.0
            benchmark_series.append({'date': p['ts'].date().isoformat(), 'value': close, 'return_percent': ret})

    cdi_series = []
    if cdi_raw:
        base = 100.0
        level = base
        first_level = base
        for r in cdi_raw:
            raw_rate = float(r.get('annual_rate_percent') or 0.0)
            # BCB series may arrive as daily % or annualized %. Handle both robustly.
            if raw_rate > 2.0:
                annual = raw_rate / 100.0
                daily = (1.0 + annual) ** (1.0 / 252.0) - 1.0
            else:
                daily = raw_rate / 100.0
            level *= (1.0 + daily)
            ret = ((level / first_level) - 1.0) * 100.0
            cdi_series.append({'date': str(r.get('date')), 'value': level, 'return_percent': ret})

    # Align benchmark and CDI to portfolio dates (B3 working days only).
    portfolio_dates = [str(p['date']) for p in portfolio_series]
    benchmark_series = _align_to_dates(benchmark_series, portfolio_dates)
    cdi_series = _align_to_dates(cdi_series, portfolio_dates)

    sharpe_ratio = None
    sortino_ratio = None
    if metrics['portfolio_returns_by_date']:
        portfolio_daily: list[float] = []
        downside_daily: list[float] = []
        cdi_by_date = {str(p['date']): float(p.get('value', 0.0)) for p in cdi_series}
        sorted_return_dates = sorted(metrics['portfolio_returns_by_date'].keys())
        for i, d in enumerate(sorted_return_dates):
            r_p = float(metrics['portfolio_returns_by_date'][d]) / 100.0
            if i == 0:
                r_f = 0.0
            else:
                prev_d = sorted_return_dates[i - 1]
                prev_cdi = cdi_by_date.get(prev_d)
                cur_cdi = cdi_by_date.get(d)
                r_f = ((cur_cdi / prev_cdi) - 1.0) if prev_cdi and cur_cdi and prev_cdi > 0 else 0.0
            excess = r_p - r_f
            portfolio_daily.append(excess)
            if excess < 0:
                downside_daily.append(excess)
        if len(portfolio_daily) >= 20:
            mean_excess = float(np.mean(portfolio_daily))
            std_excess = float(np.std(portfolio_daily, ddof=1))
            if std_excess > 0:
                sharpe_ratio = (mean_excess / std_excess) * np.sqrt(252.0)
            if len(downside_daily) >= 10:
                downside_std = float(np.std(downside_daily, ddof=1))
                if downside_std > 0:
                    sortino_ratio = (mean_excess / downside_std) * np.sqrt(252.0)

    return WalletPerformanceResponse(
        wallet_id=wallet_id,
        invested_total=invested_total,
        market_value_total=market_total,
        pnl_total=pnl_total,
        pnl_percent=pnl_percent,
        benchmark_symbol=benchmark,
        benchmark_return_percent=benchmark_return,
        portfolio_series=portfolio_series,
        benchmark_series=benchmark_series,
        cdi_series=cdi_series,
        asset_series=asset_series,
        sector_series=sector_series,
        correlation_matrix=correlation_matrix,
        sector_correlation_matrix=sector_correlation_matrix,
        rebalance_suggestions=rebalance_suggestions,
        ticker_allocation=ticker_allocation,
        sector_allocation=sector_allocation,
        max_drawdown_percent=max_drawdown_percent,
        annualized_return_percent=annualized_return_percent,
        annualized_volatility_percent=annualized_volatility_percent,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        efficient_frontier=efficient_frontier,
        efficient_frontier_line=metrics['efficient_frontier_line'],
        optimal_portfolio=metrics['optimal_portfolio'],
        positions=position_rows,
    )


@router.post('/competitions', response_model=CompetitionResponse)
async def create_competition(
    payload: CompetitionCreateRequest,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = WalletRepository(db)
    user_id_db = await _ensure_user(db, ctx)
    wallet = await repo.get_wallet(ctx.tenant_id, payload.wallet_id, owner_user_id=user_id_db)
    if not wallet:
        raise ProblemException(404, 'Not Found', 'Wallet not found')

    competition_id = str(uuid.uuid4())
    code = uuid.uuid4().hex[:10].upper()
    creator = _competition_user_key(ctx)
    creator_name = _ctx_display_name(ctx)
    created_at = datetime.now(timezone.utc).isoformat()
    participants = [{'user_id': creator, 'user_name': creator_name, 'wallet_id': str(payload.wallet_id), 'joined_at': created_at}]

    row = AnalysisResult(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant_id,
        analysis_type='competition',
        subject_type='competition',
        subject_id=competition_id,
        payload_json={'name': payload.name, 'code': code, 'owner_user_id': creator, 'participants': participants},
    )
    db.add(row)
    await db.commit()

    join_url = f'http://localhost:5173/competition?competition_code={code}'
    qr_code_url = f'https://quickchart.io/qr?size=220&text={quote(join_url)}'
    return CompetitionResponse(
        id=competition_id,
        name=payload.name,
        code=code,
        owner_user_id=creator,
        participants=participants,
        join_url=join_url,
        qr_code_url=qr_code_url,
        created_at=created_at,
    )


@router.get('/competitions', response_model=list[CompetitionResponse])
async def list_competitions(
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    user_id = _competition_user_key(ctx)
    user_id_db = await _ensure_user(db, ctx)
    repo = WalletRepository(db)
    rows = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'competition',
                AnalysisResult.subject_type == 'competition',
            ).order_by(AnalysisResult.computed_at.desc())
        )
    ).scalars().all()
    output: list[CompetitionResponse] = []
    for row in rows:
        payload = row.payload_json or {}
        participants = payload.get('participants') or []
        is_member = False
        for p in participants:
            participant_user = str(p.get('user_id') or '')
            if _same_user(participant_user, user_id):
                is_member = True
                break
            wallet_id_raw = p.get('wallet_id')
            if wallet_id_raw:
                try:
                    w = await repo.get_wallet(ctx.tenant_id, uuid.UUID(str(wallet_id_raw)), owner_user_id=user_id_db)
                    if w:
                        is_member = True
                        break
                except Exception:
                    continue
        if not is_member:
            continue
        code = str(payload.get('code') or '')
        join_url = f'http://localhost:5173/competition?competition_code={code}'
        output.append(
            CompetitionResponse(
                id=row.subject_id,
                name=str(payload.get('name') or 'Competition'),
                code=code,
                owner_user_id=str(payload.get('owner_user_id') or ''),
                participants=[
                    {
                        'user_id': str(p.get('user_id')),
                        'user_name': str(p.get('user_name') or ''),
                        'wallet_id': str(p.get('wallet_id')),
                    }
                    for p in participants
                ],
                join_url=join_url,
                qr_code_url=f'https://quickchart.io/qr?size=220&text={quote(join_url)}',
                created_at=row.computed_at.isoformat(),
            )
        )
    return output


@router.post('/competitions/join', response_model=CompetitionResponse)
async def join_competition(
    payload: CompetitionJoinRequest,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    repo = WalletRepository(db)
    user_id_db = await _ensure_user(db, ctx)
    wallet = await repo.get_wallet(ctx.tenant_id, payload.wallet_id, owner_user_id=user_id_db)
    if not wallet:
        raise ProblemException(404, 'Not Found', 'Wallet not found')

    code = ''.join(ch for ch in payload.code.upper().strip() if ch.isalnum())
    if not code:
        raise ProblemException(400, 'Bad Request', 'Competition code is required')

    row = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'competition',
                AnalysisResult.subject_type == 'competition',
                AnalysisResult.payload_json['code'].astext == code,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if not row:
        raise ProblemException(404, 'Not Found', 'Competition code not found')

    user_id = _competition_user_key(ctx)
    display_name = _ctx_display_name(ctx)
    data = dict(row.payload_json or {})
    participants = list(data.get('participants') or [])
    participant = next((p for p in participants if _same_user(str(p.get('user_id') or ''), user_id)), None)
    if participant:
        updated = []
        for p in participants:
            if _same_user(str(p.get('user_id') or ''), user_id):
                updated.append(
                    {
                        'user_id': user_id,
                        'user_name': display_name,
                        'wallet_id': str(payload.wallet_id),
                        'joined_at': datetime.now(timezone.utc).isoformat(),
                    }
                )
            else:
                updated.append(
                    {
                        'user_id': str(p.get('user_id') or ''),
                        'user_name': str(p.get('user_name') or ''),
                        'wallet_id': str(p.get('wallet_id') or ''),
                        'joined_at': str(p.get('joined_at') or ''),
                    }
                )
        data['participants'] = updated
        row.payload_json = data
        flag_modified(row, 'payload_json')
        await db.commit()
    else:
        participants.append(
            {
                'user_id': user_id,
                'user_name': display_name,
                'wallet_id': str(payload.wallet_id),
                'joined_at': datetime.now(timezone.utc).isoformat(),
            }
        )
        data['participants'] = [
            {
                'user_id': str(p.get('user_id') or ''),
                'user_name': str(p.get('user_name') or ''),
                'wallet_id': str(p.get('wallet_id') or ''),
                'joined_at': str(p.get('joined_at') or ''),
            }
            for p in participants
        ]
        row.payload_json = data
        flag_modified(row, 'payload_json')
        await db.commit()

    join_url = f'http://localhost:5173/competition?competition_code={code}'
    return CompetitionResponse(
        id=row.subject_id,
        name=str(data.get('name') or 'Competition'),
        code=str(data.get('code') or code),
        owner_user_id=str(data.get('owner_user_id') or ''),
        participants=[
            {
                'user_id': str(p.get('user_id')),
                'user_name': str(p.get('user_name') or ''),
                'wallet_id': str(p.get('wallet_id')),
            }
            for p in participants
        ],
        join_url=join_url,
        qr_code_url=f'https://quickchart.io/qr?size=220&text={quote(join_url)}',
        created_at=row.computed_at.isoformat(),
    )


@router.delete('/competitions/{competition_id}')
async def delete_competition(
    competition_id: str,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'competition',
                AnalysisResult.subject_type == 'competition',
                AnalysisResult.subject_id == competition_id,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if not row:
        raise ProblemException(404, 'Not Found', 'Competition not found')

    user_id = _competition_user_key(ctx)
    payload = row.payload_json or {}
    owner = str(payload.get('owner_user_id') or '')
    if not _same_user(owner, user_id):
        raise ProblemException(403, 'Forbidden', 'Only competition owner can delete it')

    await db.delete(row)
    await db.commit()
    return {'status': 'deleted'}


@router.get('/competitions/{competition_id}/performance', response_model=CompetitionPerformanceResponse)
async def competition_performance(
    competition_id: str,
    period: str = Query(default='1y'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'competition',
                AnalysisResult.subject_type == 'competition',
                AnalysisResult.subject_id == competition_id,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if not row:
        raise ProblemException(404, 'Not Found', 'Competition not found')

    payload = row.payload_json or {}
    participants = payload.get('participants') or []
    user_id = _competition_user_key(ctx)
    if not any(_same_user(str(p.get('user_id') or ''), user_id) for p in participants):
        raise ProblemException(403, 'Forbidden', 'Not a participant in this competition')
    provider = YahooProvider(timeout=20.0)
    try:
        participant_ids = [str(p.get('user_id') or '') for p in participants if p.get('user_id')]
        user_labels: dict[str, str] = {}
        if participant_ids:
            user_rows = (
                await db.execute(
                    select(User.external_auth_id, User.email).where(User.external_auth_id.in_(participant_ids))
                )
            ).all()
            for r in user_rows:
                uid = str(r.external_auth_id)
                user_labels[uid] = _user_label(r.email, uid)

        series = []
        leaderboard = []
        repo = WalletRepository(db)
        for p in participants:
            user_id = str(p.get('user_id'))
            label = str(p.get('user_name') or '').strip() or user_labels.get(user_id, _user_label(None, user_id))
            wallet_id_raw = p.get('wallet_id')
            if not wallet_id_raw:
                series.append({'user_id': user_id, 'user_label': label, 'wallet_id': '', 'points': []})
                leaderboard.append({'user_id': user_id, 'user_label': label, 'wallet_id': '', 'return_percent': 0.0})
                continue
            wallet = await repo.get_wallet(ctx.tenant_id, uuid.UUID(str(wallet_id_raw)))
            if not wallet:
                series.append({'user_id': user_id, 'user_label': label, 'wallet_id': str(wallet_id_raw), 'points': []})
                leaderboard.append({'user_id': user_id, 'user_label': label, 'wallet_id': str(wallet_id_raw), 'return_percent': 0.0})
                continue
            positions = await repo.list_positions(wallet.id)
            metrics = await _wallet_return_series(
                db=db,
                positions=positions,
                period=period,
                provider=provider,
            )
            portfolio_series = metrics['portfolio_series']
            if not portfolio_series:
                today = datetime.now(timezone.utc).date().isoformat()
                portfolio_series = [{'date': today, 'value': 100.0, 'return_percent': 0.0}]
            last_return = float(portfolio_series[-1]['return_percent']) if portfolio_series else 0.0
            series.append({'user_id': user_id, 'user_label': label, 'wallet_id': str(wallet.id), 'points': portfolio_series})
            leaderboard.append({'user_id': user_id, 'user_label': label, 'wallet_id': str(wallet.id), 'return_percent': last_return})
        leaderboard.sort(key=lambda x: x['return_percent'], reverse=True)
    finally:
        await provider.close()

    return CompetitionPerformanceResponse(
        id=competition_id,
        name=str(payload.get('name') or 'Competition'),
        period=period,
        series=series,
        leaderboard=leaderboard,
    )
