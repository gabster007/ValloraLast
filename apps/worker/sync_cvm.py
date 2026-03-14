import argparse
import asyncio
import json
from datetime import datetime, timezone

from packages.domain.enums import StatementType
from packages.ingestion.pipelines.cvm_sync import sync_cvm_financials, sync_cvm_fre
from packages.providers.cvm.client import CVMProvider
from packages.storage.db import SessionLocal


def _parse_years(raw: str | None) -> list[int]:
    if raw:
        return sorted({int(chunk.strip()) for chunk in raw.split(',') if chunk.strip()})
    now_year = datetime.now(timezone.utc).year
    return [now_year - 1, now_year]


def _parse_statement_types(raw: str | None) -> list[StatementType]:
    if not raw:
        return [StatementType.BPA, StatementType.BPP, StatementType.DRE, StatementType.DFC, StatementType.DVA]
    values = []
    for chunk in raw.split(','):
        value = chunk.strip().upper()
        if not value:
            continue
        values.append(StatementType(value))
    return values


async def _run(
    years: list[int],
    statement_types: list[StatementType],
    include_fre: bool = False,
    document_type: str = 'DFP',
    statement_scope: str = 'con',
) -> None:
    async with SessionLocal() as db:
        result = await sync_cvm_financials(
            db=db,
            years=years,
            statement_types=statement_types,
            document_type=document_type,
            statement_scope=statement_scope,
        )
        if include_fre:
            fre_result = await sync_cvm_fre(db=db, years=years)
            result['fre_sync'] = fre_result
    print(json.dumps(result, ensure_ascii=True, indent=2))


async def _discover_years(start_year: int, end_year: int | None = None, document_type: str = 'DFP') -> list[int]:
    provider = CVMProvider(timeout=30.0)
    try:
        if document_type.upper() == 'ITR':
            available = await provider.list_available_itr_years()
        else:
            available = await provider.list_available_dfp_years()
    finally:
        await provider.close()
    if end_year is not None:
        return [y for y in available if start_year <= y <= end_year]
    return [y for y in available if y >= start_year]


def main() -> None:
    parser = argparse.ArgumentParser(description='Sync CVM DFP financial statements into canonical tables')
    parser.add_argument('--years', help='Comma-separated years (example: 2024,2025)')
    parser.add_argument('--statements', help='Comma-separated statement types (BPA,BPP,DRE,DFC,DVA)')
    parser.add_argument('--auto-range', action='store_true', help='Discover available years automatically from CVM')
    parser.add_argument('--start-year', type=int, default=2010, help='Start year when --auto-range is used')
    parser.add_argument('--end-year', type=int, help='Optional end year filter for --auto-range')
    parser.add_argument('--include-fre', action='store_true', help='Also sync FRE documents for the selected years')
    parser.add_argument('--document', default='DFP', choices=['DFP', 'ITR'], help='CVM document family: DFP (annual) or ITR (quarterly)')
    parser.add_argument('--scope', default='con', choices=['con', 'ind'], help='Statement scope: con (consolidated) or ind (individual)')
    args = parser.parse_args()

    if args.auto_range:
        years = asyncio.run(_discover_years(start_year=args.start_year, end_year=args.end_year, document_type=args.document))
    else:
        years = _parse_years(args.years)
    statement_types = _parse_statement_types(args.statements)
    if not years:
        print(json.dumps({'status': 'no_years_available', 'start_year': args.start_year, 'end_year': args.end_year}, indent=2))
        return
    asyncio.run(
        _run(
            years=years,
            statement_types=statement_types,
            include_fre=args.include_fre,
            document_type=args.document,
            statement_scope=args.scope,
        )
    )


if __name__ == '__main__':
    main()
