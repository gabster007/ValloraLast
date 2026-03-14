import uuid
from datetime import datetime
from typing import Sequence

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from packages.storage.models import PortfolioPosition, Wallet


class WalletRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_wallet(self, tenant_id: str, owner_user_id: uuid.UUID, name: str, base_currency: str = 'BRL') -> Wallet:
        wallet = Wallet(tenant_id=tenant_id, owner_user_id=owner_user_id, name=name, base_currency=base_currency)
        self.db.add(wallet)
        await self.db.flush()
        return wallet

    async def get_wallet(self, tenant_id: str, wallet_id: uuid.UUID, owner_user_id: uuid.UUID | None = None) -> Wallet | None:
        q = select(Wallet).options(selectinload(Wallet.positions)).where(Wallet.id == wallet_id, Wallet.tenant_id == tenant_id)
        if owner_user_id is not None:
            q = q.where(Wallet.owner_user_id == owner_user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def list_wallets(
        self,
        tenant_id: str,
        owner_user_id: uuid.UUID | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> tuple[Sequence[Wallet], str | None]:
        q = select(Wallet).options(selectinload(Wallet.positions)).where(Wallet.tenant_id == tenant_id)
        if owner_user_id is not None:
            q = q.where(Wallet.owner_user_id == owner_user_id)
        if cursor_created_at and cursor_id:
            q = q.where(
                or_(
                    Wallet.created_at < cursor_created_at,
                    and_(Wallet.created_at == cursor_created_at, Wallet.id < cursor_id),
                )
            )
        q = q.order_by(Wallet.created_at.desc(), Wallet.id.desc()).limit(limit + 1)
        rows = (await self.db.execute(q)).scalars().all()
        next_cursor = None
        if len(rows) > limit:
            rows = rows[:limit]
            last = rows[-1]
            next_cursor = f'{last.created_at.isoformat()}|{last.id}'
        return rows, next_cursor

    async def add_position(
        self,
        wallet_id: uuid.UUID,
        symbol: str,
        quantity: float,
        avg_cost: float,
        opened_at: datetime | None = None,
    ) -> PortfolioPosition:
        pos = PortfolioPosition(
            wallet_id=wallet_id,
            symbol=symbol.upper(),
            quantity=quantity,
            avg_cost=avg_cost,
            opened_at=opened_at or datetime.utcnow(),
        )
        self.db.add(pos)
        await self.db.flush()
        return pos

    async def list_positions(self, wallet_id: uuid.UUID) -> Sequence[PortfolioPosition]:
        q = select(PortfolioPosition).where(PortfolioPosition.wallet_id == wallet_id)
        return (await self.db.execute(q)).scalars().all()

    async def remove_position(self, wallet_id: uuid.UUID, position_id: uuid.UUID) -> bool:
        q = select(PortfolioPosition).where(PortfolioPosition.id == position_id, PortfolioPosition.wallet_id == wallet_id)
        row = (await self.db.execute(q)).scalar_one_or_none()
        if not row:
            return False
        await self.db.delete(row)
        await self.db.flush()
        return True

    async def delete_wallet(self, tenant_id: str, wallet_id: uuid.UUID, owner_user_id: uuid.UUID | None = None) -> bool:
        wallet = await self.get_wallet(tenant_id, wallet_id, owner_user_id=owner_user_id)
        if not wallet:
            return False
        await self.db.delete(wallet)
        await self.db.flush()
        return True
