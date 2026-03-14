import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.schemas import WatchlistCreateRequest, WatchlistResponse, WatchlistSymbolRequest
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.problem import ProblemException
from packages.auth.jwt import AuthContext
from packages.storage.models import AnalysisResult

router = APIRouter(prefix='/watchlist', tags=['watchlist'])


def _watchlist_subject(user_id: str) -> str:
    return f'user:{user_id}'


@router.get('', response_model=list[WatchlistResponse])
async def list_watchlists(
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    rows = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'watchlist',
                AnalysisResult.subject_type == 'user',
                AnalysisResult.subject_id == _watchlist_subject(ctx.user_id),
            )
        )
    ).scalars().all()
    return [
        WatchlistResponse(
            id=str(r.id),
            name=str((r.payload_json or {}).get('name') or 'Watchlist'),
            symbols=list((r.payload_json or {}).get('symbols') or []),
            created_at=r.computed_at.isoformat(),
        )
        for r in rows
    ]


@router.post('', response_model=WatchlistResponse)
async def create_watchlist(
    payload: WatchlistCreateRequest,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    row = AnalysisResult(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant_id,
        analysis_type='watchlist',
        subject_type='user',
        subject_id=_watchlist_subject(ctx.user_id),
        payload_json={'name': payload.name, 'symbols': []},
        computed_at=datetime.now(timezone.utc),
        expires_at=None,
    )
    db.add(row)
    await db.commit()
    return WatchlistResponse(id=str(row.id), name=payload.name, symbols=[], created_at=row.computed_at.isoformat())


@router.post('/{watchlist_id}/symbols', response_model=WatchlistResponse)
async def add_watchlist_symbol(
    watchlist_id: uuid.UUID,
    payload: WatchlistSymbolRequest,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.id == watchlist_id,
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'watchlist',
                AnalysisResult.subject_type == 'user',
                AnalysisResult.subject_id == _watchlist_subject(ctx.user_id),
            )
        )
    ).scalar_one_or_none()
    if not row:
        raise ProblemException(404, 'Not Found', 'Watchlist not found')
    payload_json = row.payload_json or {}
    symbols = [str(s).upper() for s in (payload_json.get('symbols') or [])]
    symbol = payload.symbol.upper().strip()
    if symbol not in symbols:
        symbols.append(symbol)
    payload_json['symbols'] = symbols
    row.payload_json = payload_json
    row.computed_at = datetime.now(timezone.utc)
    await db.commit()
    return WatchlistResponse(id=str(row.id), name=str(payload_json.get('name') or 'Watchlist'), symbols=symbols, created_at=row.computed_at.isoformat())


@router.delete('/{watchlist_id}/symbols/{symbol}', response_model=WatchlistResponse)
async def remove_watchlist_symbol(
    watchlist_id: uuid.UUID,
    symbol: str,
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.id == watchlist_id,
                AnalysisResult.tenant_id == ctx.tenant_id,
                AnalysisResult.analysis_type == 'watchlist',
                AnalysisResult.subject_type == 'user',
                AnalysisResult.subject_id == _watchlist_subject(ctx.user_id),
            )
        )
    ).scalar_one_or_none()
    if not row:
        raise ProblemException(404, 'Not Found', 'Watchlist not found')
    payload_json = row.payload_json or {}
    symbols = [str(s).upper() for s in (payload_json.get('symbols') or []) if str(s).upper() != symbol.upper()]
    payload_json['symbols'] = symbols
    row.payload_json = payload_json
    row.computed_at = datetime.now(timezone.utc)
    await db.commit()
    return WatchlistResponse(id=str(row.id), name=str(payload_json.get('name') or 'Watchlist'), symbols=symbols, created_at=row.computed_at.isoformat())
