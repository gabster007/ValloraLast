from typing import Sequence

from datetime import datetime, timezone

from sqlalchemy import cast, desc
from sqlalchemy import String as SAString
from sqlalchemy import not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.storage.models import Company, FinancialStatement


class CompanyRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        s = symbol.upper().strip()
        if s.endswith('.SA'):
            s = s[:-3]
        return s

    @staticmethod
    def _symbol_root(symbol: str) -> str:
        s = CompanyRepository._normalize_symbol(symbol)
        while s and s[-1].isdigit():
            s = s[:-1]
        return s or CompanyRepository._normalize_symbol(symbol)

    async def list_companies(
        self,
        cursor: str | None,
        limit: int = 50,
        q: str | None = None,
        sector: str | None = None,
        market: str | None = None,
    ) -> tuple[Sequence[Company], str | None]:
        active_b3_symbol = cast(Company.metadata_json['fca_valor_mobiliario']['symbol'].astext, SAString)
        listed_market = cast(Company.metadata_json['fca_valor_mobiliario']['market_type'].astext, SAString)
        is_active = cast(Company.metadata_json['fca_valor_mobiliario']['is_active'].astext, SAString)
        query = (
            select(Company)
            .where(
                Company.market.in_(['B3', 'BOLSA', 'BALCAO']),
                active_b3_symbol.isnot(None),
                or_(
                    is_active.is_(None),
                    is_active == '',
                    is_active.ilike('true'),
                    is_active == '1',
                    listed_market.ilike('B3%'),
                    listed_market.ilike('%BOLSA%'),
                    listed_market.ilike('%BALCAO%'),
                ),
            )
            .order_by(Company.symbol_root.asc())
            .limit(limit + 1)
        )
        if q:
            token = f'%{q.upper()}%'
            query = query.where(or_(Company.symbol_root.ilike(token), Company.legal_name.ilike(f'%{q}%')))
        if sector:
            query = query.where(Company.sector.ilike(sector.strip()))
        if market:
            query = query.where(Company.market.ilike(market.strip()))
        if cursor:
            query = query.where(Company.symbol_root > cursor)
        rows = (await self.db.execute(query)).scalars().all()
        next_cursor = None
        if len(rows) > limit:
            next_cursor = rows[-2].symbol_root
            rows = rows[:limit]
        return rows, next_cursor

    async def list_peers(self, company_id, sector: str | None, industry: str | None, limit: int = 50) -> Sequence[Company]:
        selected: list[Company] = []
        selected_ids = {company_id}

        if industry:
            industry_query = (
                select(Company)
                .where(Company.id != company_id, Company.industry == industry)
                .order_by(Company.symbol_root.asc())
                .limit(limit)
            )
            industry_rows = (await self.db.execute(industry_query)).scalars().all()
            selected.extend(industry_rows)
            selected_ids.update(company.id for company in industry_rows)

        remaining = limit - len(selected)
        if remaining <= 0:
            return selected[:limit]

        if sector:
            sector_query = (
                select(Company)
                .where(
                    Company.id != company_id,
                    Company.sector == sector,
                    not_(Company.id.in_(selected_ids)),
                )
                .order_by(Company.symbol_root.asc())
                .limit(remaining)
            )
            sector_rows = (await self.db.execute(sector_query)).scalars().all()
            selected.extend(sector_rows)

        return selected[:limit]

    async def get_by_symbol(self, symbol_root: str) -> Company | None:
        symbol = self._normalize_symbol(symbol_root)
        root = self._symbol_root(symbol)
        q = (
            select(Company)
            .where(
                or_(
                    Company.symbol_root == symbol,
                    Company.symbol_root == root,
                    cast(Company.metadata_json['issuingCompany'].astext, SAString) == root,
                )
            )
            .limit(1)
        )
        return (await self.db.execute(q)).scalar_one_or_none()

    async def get_financials(
        self,
        company_id,
        statement_type,
        fiscal_year: int,
        period_type: str | None = 'annual',
        fiscal_period: str | None = None,
    ):
        q = select(FinancialStatement).where(
            FinancialStatement.company_id == company_id,
            FinancialStatement.statement_type == statement_type,
            FinancialStatement.fiscal_year == fiscal_year,
        )
        if period_type:
            q = q.where(FinancialStatement.period_type == period_type)
        if fiscal_period:
            q = q.where(FinancialStatement.fiscal_period == fiscal_period)
        if period_type == 'quarterly' and not fiscal_period:
            period_end = await self.get_latest_period_end(company_id, statement_type, fiscal_year, period_type='quarterly')
            if period_end is None:
                return []
            q = q.where(FinancialStatement.period_end_date == period_end)
        return (await self.db.execute(q)).scalars().all()

    async def get_financials_matrix(
        self,
        company_id,
        statement_type,
        start_year: int,
        end_year: int,
        period_type: str | None = 'annual',
    ):
        q = select(FinancialStatement).where(
            FinancialStatement.company_id == company_id,
            FinancialStatement.statement_type == statement_type,
            FinancialStatement.fiscal_year >= start_year,
            FinancialStatement.fiscal_year <= end_year,
        )
        if period_type:
            q = q.where(FinancialStatement.period_type == period_type)
        return (await self.db.execute(q)).scalars().all()

    async def list_period_ends(
        self,
        company_id,
        statement_type,
        period_type: str = 'quarterly',
        up_to_year: int | None = None,
        limit: int = 4,
    ) -> list[datetime]:
        q = (
            select(FinancialStatement.period_end_date)
            .where(
                FinancialStatement.company_id == company_id,
                FinancialStatement.statement_type == statement_type,
                FinancialStatement.period_type == period_type,
                FinancialStatement.period_end_date.isnot(None),
            )
        )
        if up_to_year is not None:
            up_to = datetime(up_to_year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
            q = q.where(FinancialStatement.period_end_date <= up_to)
        q = q.distinct().order_by(desc(FinancialStatement.period_end_date)).limit(limit)
        rows = (await self.db.execute(q)).scalars().all()
        return [r for r in rows if r is not None]

    async def get_latest_period_end(self, company_id, statement_type, fiscal_year: int, period_type: str = 'quarterly') -> datetime | None:
        rows = await self.list_period_ends(
            company_id=company_id,
            statement_type=statement_type,
            period_type=period_type,
            up_to_year=fiscal_year,
            limit=1,
        )
        return rows[0] if rows else None

    async def get_financials_for_period_end(self, company_id, statement_type, period_end_date: datetime, period_type: str = 'quarterly'):
        q = select(FinancialStatement).where(
            FinancialStatement.company_id == company_id,
            FinancialStatement.statement_type == statement_type,
            FinancialStatement.period_type == period_type,
            FinancialStatement.period_end_date == period_end_date,
        )
        return (await self.db.execute(q)).scalars().all()

    async def list_available_years(self, company_id, period_type: str | None = None) -> dict[str, list[int]]:
        q = select(FinancialStatement.statement_type, FinancialStatement.fiscal_year).where(
            FinancialStatement.company_id == company_id
        )
        if period_type:
            q = q.where(FinancialStatement.period_type == period_type)
        q = q.distinct()
        rows = (await self.db.execute(q)).all()
        output: dict[str, set[int]] = {}
        for statement_type, fiscal_year in rows:
            key = str(statement_type.value if hasattr(statement_type, 'value') else statement_type)
            output.setdefault(key, set()).add(int(fiscal_year))
        return {k: sorted(v, reverse=True) for k, v in output.items()}
