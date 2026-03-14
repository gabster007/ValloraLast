import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import case, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.common.settings import get_settings
from packages.providers.yahoo.client import YahooProvider
from packages.storage.models import Company, IngestionSnapshot, PriceDaily


def _ticker_map_candidates() -> list[Path]:
    settings = get_settings()
    return [
        Path(settings.data_root) / 'ticker_b3.json',
        Path(settings.data_root) / 'Clean_Data_Json' / 'dados_empresa' / 'ticker_b3.json',
        Path('backend/data/Clean_Data_Json/dados_empresa/ticker_b3.json'),
    ]


def _load_symbol_candidates_by_cvm() -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for path in _ticker_map_candidates():
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            continue
        for row in rows:
            if str(row.get('status') or '').upper() not in {'A', 'ATIVO', ''}:
                continue
            cvm = str(row.get('codeCVM') or '').strip()
            if cvm.endswith('.0'):
                cvm = cvm[:-2]
            root = str(row.get('issuingCompany') or '').strip().upper()
            if not cvm or not root:
                continue
            mapping[cvm] = [f'{root}.SA', f'{root}4.SA', f'{root}3.SA', f'{root}11.SA', f'{root}5.SA', f'{root}6.SA']
        if mapping:
            return mapping
    return mapping


def _normalize_yahoo_symbol(seed: str) -> str:
    symbol = seed.strip().upper()
    if symbol.endswith('.SA'):
        symbol = symbol[:-3]
    return symbol


def _base_symbol(seed: str) -> str:
    symbol = _normalize_yahoo_symbol(seed)
    while symbol and symbol[-1].isdigit():
        symbol = symbol[:-1]
    return symbol


def _candidate_symbols(*seeds: str) -> list[str]:
    out: list[str] = []
    for seed in seeds:
        normalized = _normalize_yahoo_symbol(seed)
        if not normalized:
            continue
        base = _base_symbol(normalized)
        if normalized[-1].isdigit():
            out.append(f'{normalized}.SA')
            if base:
                out.extend([f'{base}4.SA', f'{base}3.SA', f'{base}11.SA', f'{base}5.SA', f'{base}6.SA', f'{base}.SA'])
        else:
            out.extend([f'{normalized}4.SA', f'{normalized}3.SA', f'{normalized}11.SA', f'{normalized}5.SA', f'{normalized}6.SA', f'{normalized}.SA'])
    # keep order and remove duplicates
    return list(dict.fromkeys(out))


async def sync_prices_from_yahoo(
    db: AsyncSession,
    years_back: int = 10,
    limit: int = 200,
) -> dict:
    provider = YahooProvider(timeout=30.0)
    symbol_map = _load_symbol_candidates_by_cvm()
    end = await provider.latest_trading_date()
    start = end - timedelta(days=365 * years_back)
    snapshot = IngestionSnapshot(
        id=uuid.uuid4(),
        provider='yahoo',
        dataset='prices_daily',
        as_of_date=datetime.now(timezone.utc),
        checksum='pending',
        status='running',
        row_count=0,
        started_at=datetime.now(timezone.utc),
        finished_at=None,
        metadata_json={'years_back': years_back, 'limit': limit},
    )
    db.add(snapshot)
    await db.flush()

    result = {'updated_companies': 0, 'rows_inserted': 0, 'errors': []}
    try:
        companies = (
            await db.execute(
                select(Company)
                .order_by(case((Company.symbol_root.like('CVM%'), 1), else_=0), Company.symbol_root.asc())
                .limit(limit)
            )
        ).scalars().all()
        for company in companies:
            cvm_code = str(company.cvm_code or '').strip()
            if cvm_code.endswith('.0'):
                cvm_code = cvm_code[:-2]
            candidates = []
            if cvm_code and cvm_code in symbol_map:
                candidates.extend(symbol_map[cvm_code])
            root = (company.symbol_root or '').strip().upper()
            issuing = str((company.metadata_json or {}).get('issuingCompany') or '').strip().upper()
            if root and not root.startswith('CVM'):
                candidates.extend(_candidate_symbols(root))
            if issuing:
                candidates.extend(_candidate_symbols(issuing))
            # keep order but remove duplicates
            candidates = list(dict.fromkeys(candidates))
            if not candidates:
                continue

            prices = []
            used_symbol = None
            for symbol in candidates:
                try:
                    prices = await provider.fetch_prices(symbol, start=start, end=end)
                    if prices:
                        used_symbol = symbol
                        break
                except Exception:
                    continue
            if not prices:
                continue

            await db.execute(delete(PriceDaily).where(PriceDaily.company_id == company.id, PriceDaily.ts >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)))
            rows = []
            for p in prices:
                rows.append(
                    PriceDaily(
                        id=uuid.uuid4(),
                        company_id=company.id,
                        ts=p['ts'],
                        open=p['open'] or p['close'],
                        high=p['high'] or p['close'],
                        low=p['low'] or p['close'],
                        close=p['close'],
                        volume=p['volume'] or 0.0,
                        source_snapshot_id=snapshot.id,
                    )
                )
            db.add_all(rows)
            company.metadata_json = {**(company.metadata_json or {}), 'yahoo_symbol': used_symbol}
            result['updated_companies'] += 1
            result['rows_inserted'] += len(rows)

        snapshot.status = 'completed'
        snapshot.row_count = result['rows_inserted']
        snapshot.finished_at = datetime.now(timezone.utc)
        snapshot.checksum = str(hash((result['updated_companies'], result['rows_inserted'])))
        snapshot.metadata_json = {**(snapshot.metadata_json or {}), **result}
        await db.commit()
    except Exception as exc:
        await db.rollback()
        fail = IngestionSnapshot(
            id=uuid.uuid4(),
            provider='yahoo',
            dataset='prices_daily',
            as_of_date=datetime.now(timezone.utc),
            checksum='failed',
            status='failed',
            row_count=0,
            started_at=snapshot.started_at,
            finished_at=datetime.now(timezone.utc),
            metadata_json={'error': str(exc)},
        )
        db.add(fail)
        await db.commit()
        result['errors'].append(str(exc))
    finally:
        await provider.close()

    return result
