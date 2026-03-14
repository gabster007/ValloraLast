from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.core.deps import get_db_session, role_guard
from packages.auth.jwt import AuthContext
from packages.domain.enums import StatementType
from packages.ingestion.pipelines.cvm_sync import sync_cvm_companies, sync_cvm_financials, sync_cvm_fre
from packages.ingestion.pipelines.prices_sync import sync_prices_from_yahoo
from packages.providers.cvm.client import CVMProvider
from packages.storage.models import IngestionSnapshot

router = APIRouter(prefix='/ingestion', tags=['ingestion'])


@router.post('/sync/cvm')
async def sync_cvm(
    years: str = Query(default='2024'),
    statements: str = Query(default='BPA,BPP,DRE,DFC,DVA'),
    document: str = Query(default='DFP', pattern='^(DFP|ITR)$'),
    scope: str = Query(default='con', pattern='^(con|ind)$'),
    auto_range: bool = Query(default=False),
    start_year: int = Query(default=2010),
    end_year: int | None = Query(default=None),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst')),
    db: AsyncSession = Depends(get_db_session),
):
    document = document.upper()
    scope = scope.lower()
    if auto_range:
        provider = CVMProvider(timeout=30.0)
        try:
            if document == 'DFP':
                available = await provider.list_available_dfp_years()
            else:
                available = await provider.list_available_itr_years()
        finally:
            await provider.close()
        year_values = [y for y in available if y >= start_year and (end_year is None or y <= end_year)]
    else:
        year_values = sorted({int(chunk.strip()) for chunk in years.split(',') if chunk.strip()})
    statement_values = [StatementType(chunk.strip().upper()) for chunk in statements.split(',') if chunk.strip()]
    result = await sync_cvm_financials(
        db=db,
        years=year_values,
        statement_types=statement_values,
        document_type=document,
        statement_scope=scope,
    )
    return result


@router.post('/sync/cvm/companies')
async def sync_cvm_companies_only(
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst')),
    db: AsyncSession = Depends(get_db_session),
):
    provider = CVMProvider(timeout=120.0)
    try:
        result = await sync_cvm_companies(db=db, provider=provider)
    finally:
        await provider.close()
    return result


@router.post('/sync/cvm/fre')
async def sync_cvm_fre_documents(
    years: str = Query(default='2024'),
    auto_range: bool = Query(default=False),
    start_year: int = Query(default=2010),
    end_year: int | None = Query(default=None),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst')),
    db: AsyncSession = Depends(get_db_session),
):
    if auto_range:
        provider = CVMProvider(timeout=30.0)
        try:
            available = await provider.list_available_fre_years()
        finally:
            await provider.close()
        year_values = [y for y in available if y >= start_year and (end_year is None or y <= end_year)]
    else:
        year_values = sorted({int(chunk.strip()) for chunk in years.split(',') if chunk.strip()})
    return await sync_cvm_fre(db=db, years=year_values)


@router.get('/snapshots')
async def list_snapshots(
    limit: int = Query(default=20, ge=1, le=200),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    rows = (
        await db.execute(select(IngestionSnapshot).order_by(IngestionSnapshot.finished_at.desc()).limit(limit))
    ).scalars().all()
    return [
        {
            'id': str(row.id),
            'provider': row.provider,
            'dataset': row.dataset,
            'status': row.status,
            'row_count': row.row_count,
            'started_at': row.started_at.isoformat() if row.started_at else None,
            'finished_at': row.finished_at.isoformat() if row.finished_at else None,
        }
        for row in rows
    ]


@router.post('/sync/prices')
async def sync_prices(
    years_back: int = Query(default=10, ge=1, le=20),
    limit: int = Query(default=5000, ge=1, le=5000),
    _ctx: AuthContext = Depends(role_guard('admin', 'analyst')),
    db: AsyncSession = Depends(get_db_session),
):
    return await sync_prices_from_yahoo(db=db, years_back=years_back, limit=limit)
