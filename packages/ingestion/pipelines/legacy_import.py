import json
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from packages.common.settings import get_settings
from packages.domain.enums import StatementType
from packages.storage.models import Company, FinancialStatement


async def import_legacy_companies(db: AsyncSession) -> int:
    settings = get_settings()
    ticker_path = Path(settings.data_root) / 'Clean_Data_Json' / 'dados_empresa' / 'ticker_b3.json'
    if not ticker_path.exists():
        return 0

    rows = json.loads(ticker_path.read_text(encoding='utf-8'))
    inserted = 0
    for row in rows:
        symbol_root = (row.get('issuingCompany') or '').upper().strip()
        if not symbol_root:
            continue
        exists = await db.execute(
            Company.__table__.select().where(Company.symbol_root == symbol_root)
        )
        if exists.first():
            continue

        db.add(
            Company(
                market='B3',
                symbol_root=symbol_root,
                cvm_code=str(row.get('codeCVM') or ''),
                legal_name=row.get('companyName') or symbol_root,
                sector=None,
                industry=None,
                metadata_json=row,
            )
        )
        inserted += 1

    await db.commit()
    return inserted


async def import_legacy_financials(db: AsyncSession, year: int, statement_type: StatementType) -> int:
    settings = get_settings()
    file_path = Path(settings.data_root) / 'Clean_Data_Json' / statement_type.value / f'dfp_cia_aberta_{statement_type.value}_con_{year}.json'
    if not file_path.exists():
        return 0

    rows = json.loads(file_path.read_text(encoding='utf-8'))
    inserted = 0
    for row in rows:
        symbol_root = (row.get('DENOM_CIA') or '').split(' ')[0].upper().strip()
        company = await db.execute(Company.__table__.select().where(Company.symbol_root == symbol_root))
        company_row = company.first()
        if not company_row:
            continue

        db.add(
            FinancialStatement(
                company_id=company_row[0],
                statement_type=statement_type,
                fiscal_year=year,
                period_type='annual',
                line_code=str(row.get('CD_CONTA', '')),
                line_name=str(row.get('DS_CONTA', '')),
                value=float(row.get('VL_CONTA', 0)) * 1000,
                currency='BRL',
                source_snapshot_id=None,
            )
        )
        inserted += 1

    await db.commit()
    return inserted
