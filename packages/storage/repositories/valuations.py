import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.storage.models import Valuation


class ValuationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_hash(self, tenant_id: str, company_id: uuid.UUID, assumptions_hash: str) -> Valuation | None:
        q = select(Valuation).where(
            Valuation.tenant_id == tenant_id,
            Valuation.company_id == company_id,
            Valuation.assumptions_hash == assumptions_hash,
        )
        return (await self.db.execute(q)).scalar_one_or_none()

    async def save(
        self,
        tenant_id: str,
        company_id: uuid.UUID,
        model_type,
        assumptions_hash: str,
        assumptions_json: dict,
        output_json: dict,
        created_by: uuid.UUID | None,
        version: str = 'v1',
    ) -> Valuation:
        row = Valuation(
            tenant_id=tenant_id,
            company_id=company_id,
            model_type=model_type,
            assumptions_hash=assumptions_hash,
            assumptions_json=assumptions_json,
            output_json=output_json,
            created_by=created_by,
            valuation_model_version=version,
            created_at=datetime.utcnow(),
        )
        self.db.add(row)
        await self.db.flush()
        return row
