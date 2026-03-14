from datetime import datetime, timezone

from arq import cron

from apps.api.app.services.valuation_service import run_valuation_sync
from packages.domain.enums import StatementType
from packages.ingestion.pipelines.cvm_sync import sync_cvm_financials
from packages.ingestion.pipelines.prices_sync import sync_prices_from_yahoo
from packages.providers.cvm.client import CVMProvider
from packages.storage.db import SessionLocal


async def run_valuation(ctx, payload: dict) -> dict:
    assumptions = payload['assumptions']
    return run_valuation_sync(assumptions)


async def ingest_canonical_data(ctx) -> dict:
    provider = CVMProvider(timeout=30.0)
    try:
        available = await provider.list_available_dfp_years()
    finally:
        await provider.close()
    if not available:
        return {'status': 'no_years_available'}
    latest = max(available)
    years = sorted({y for y in [latest - 1, latest] if y in set(available)})
    async with SessionLocal() as db:
        result = await sync_cvm_financials(
            db=db,
            years=years,
            statement_types=[StatementType.BPA, StatementType.BPP, StatementType.DRE, StatementType.DFC, StatementType.DVA],
        )
    return {'status': 'completed', **result}


async def ingest_prices_data(ctx) -> dict:
    async with SessionLocal() as db:
        result = await sync_prices_from_yahoo(db=db, years_back=10, limit=5000)
    return {'status': 'completed', **result}


class WorkerSettings:
    functions = [run_valuation, ingest_canonical_data, ingest_prices_data]
    cron_jobs = [
        cron(ingest_canonical_data, hour={3}, minute={0}),
        cron(ingest_prices_data, hour={4}, minute={0}),
    ]
