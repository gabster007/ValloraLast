import uuid

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.api.v1.schemas import DCFRequest, DCFResponse, EnqueueResponse
from apps.api.app.core.deps import get_db_session, role_guard
from apps.api.app.core.idempotency import get_cached_idempotent_response, store_idempotent_response
from apps.api.app.core.problem import ProblemException
from apps.api.app.services.valuation_service import enqueue_valuation_job, run_valuation_sync
from packages.analytics.dcf import assumptions_hash
from packages.auth.jwt import AuthContext
from packages.domain.enums import ValuationModel
from packages.storage.repositories.companies import CompanyRepository
from packages.storage.repositories.valuations import ValuationRepository

router = APIRouter(prefix='/valuation', tags=['valuation'])


@router.post('/{symbol}/dcf', response_model=DCFResponse)
async def run_dcf(
    request: Request,
    symbol: str,
    payload: DCFRequest,
    idempotency_key: str | None = Header(default=None, alias='Idempotency-Key'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
    db: AsyncSession = Depends(get_db_session),
):
    cached = await get_cached_idempotent_response(request, ctx, idempotency_key)
    if cached:
        return DCFResponse(**cached)

    company_repo = CompanyRepository(db)
    val_repo = ValuationRepository(db)

    company = await company_repo.get_by_symbol(symbol)
    if not company:
        raise ProblemException(404, 'Not Found', f'Company {symbol} not found')

    payload_dict = payload.model_dump()
    hash_ = assumptions_hash(payload_dict)
    existing = await val_repo.get_by_hash(ctx.tenant_id, company.id, hash_)
    if existing:
        return DCFResponse(**existing.output_json)

    output = run_valuation_sync(payload_dict)
    claim_user = ctx.raw_claims.get('db_user_id') or ctx.user_id
    try:
        created_by = uuid.UUID(str(claim_user))
    except ValueError:
        created_by = uuid.uuid5(uuid.NAMESPACE_URL, str(claim_user))

    await val_repo.save(
        tenant_id=ctx.tenant_id,
        company_id=company.id,
        model_type=ValuationModel.DCF_FCFF if payload.model_type == 'fcff' else ValuationModel.DCF_FCFE,
        assumptions_hash=hash_,
        assumptions_json=payload_dict,
        output_json=output,
        created_by=created_by,
    )
    await db.commit()
    response = DCFResponse(**output)
    await store_idempotent_response(request, ctx, idempotency_key, response.model_dump(mode='json'))
    return response


@router.post('/{symbol}/dcf/jobs', response_model=EnqueueResponse)
async def enqueue_dcf(
    request: Request,
    symbol: str,
    payload: DCFRequest,
    idempotency_key: str | None = Header(default=None, alias='Idempotency-Key'),
    ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user')),
):
    cached = await get_cached_idempotent_response(request, ctx, idempotency_key)
    if cached:
        return EnqueueResponse(**cached)

    job_id = await enqueue_valuation_job({'symbol': symbol, 'tenant_id': ctx.tenant_id, 'assumptions': payload.model_dump()})
    response = EnqueueResponse(job_id=job_id)
    await store_idempotent_response(request, ctx, idempotency_key, response.model_dump(mode='json'))
    return response
