import argparse
import asyncio
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from packages.common.settings import get_settings
from packages.domain.enums import StatementType
from packages.ingestion.pipelines.cvm_sync import _statement_member_candidates
from packages.providers.cvm.client import CVMProvider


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


def _normalize_code(value: object) -> str:
    return ''.join(ch for ch in str(value or '') if ch.isdigit())


def _normalize_name(value: object) -> str:
    return re.sub(r'\s+', ' ', str(value or '').strip().casefold())


def _pick_output_base_dir() -> Path:
    settings = get_settings()
    candidates = [
        Path('Clean_Data_Json'),
        Path(settings.data_root) / 'Clean_Data_Json',
        Path('backend/data/Clean_Data_Json'),
    ]
    for base in candidates:
        if base.exists():
            return base
    return candidates[0]


def _clean_df(df: pd.DataFrame, statement_type: StatementType) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.fillna('').copy()
    if 'CD_CONTA' not in df.columns:
        return df

    if 'VL_CONTA' in df.columns:
        v = pd.to_numeric(df['VL_CONTA'], errors='coerce').fillna(0.0)
        if statement_type == StatementType.DFC:
            v = v.where(v.abs() < 1_000_000_000_000.0, v / 1_000_000_000.0)
        df['VL_CONTA'] = v

    df['CODE_NORM'] = df['CD_CONTA'].map(_normalize_code)
    if 'DS_CONTA' in df.columns:
        df['NAME_NORM'] = df['DS_CONTA'].map(_normalize_name)
    else:
        df['DS_CONTA'] = ''
        df['NAME_NORM'] = ''

    # For each company/date/exercise/code keep row with strongest magnitude.
    id_cols = ['CD_CVM', 'DT_REFER', 'ORDEM_EXERC', 'CODE_NORM']
    for c in id_cols:
        if c not in df.columns:
            df[c] = ''
    if 'VL_CONTA' in df.columns:
        idx = df.assign(_abs_v=df['VL_CONTA'].abs()).groupby(id_cols, dropna=False)['_abs_v'].idxmax()
        dedup = df.loc[idx].copy()
    else:
        dedup = df.drop_duplicates(subset=id_cols).copy()

    # Canonical account label by normalized code.
    ranked = (
        df.groupby(['CODE_NORM', 'NAME_NORM', 'DS_CONTA'], as_index=False)
        .size()
        .sort_values(['CODE_NORM', 'size', 'DS_CONTA'], ascending=[True, False, False])
    )
    canonical = ranked.drop_duplicates(subset=['CODE_NORM'], keep='first').set_index('CODE_NORM')['DS_CONTA'].to_dict()

    dedup['CD_CONTA'] = dedup['CODE_NORM']
    dedup['DS_CONTA'] = dedup['CODE_NORM'].map(canonical).fillna(dedup['DS_CONTA'])
    dedup = dedup.drop(columns=['CODE_NORM', 'NAME_NORM'], errors='ignore')

    # Keep stable, useful columns first.
    first_cols = [c for c in ['CD_CVM', 'DENOM_CIA', 'DT_REFER', 'VERSAO', 'GRUPO_DFP', 'ORDEM_EXERC', 'DT_INI_EXERC', 'DT_FIM_EXERC', 'CD_CONTA', 'DS_CONTA', 'VL_CONTA'] if c in dedup.columns]
    other_cols = [c for c in dedup.columns if c not in first_cols]
    dedup = dedup[first_cols + other_cols]
    sort_cols = [c for c in ['CD_CVM', 'DT_REFER', 'ORDEM_EXERC', 'CD_CONTA'] if c in dedup.columns]
    if sort_cols:
        dedup = dedup.sort_values(sort_cols)
    return dedup


async def _discover_years(start_year: int, end_year: int | None = None) -> list[int]:
    provider = CVMProvider(timeout=30.0)
    try:
        available = await provider.list_available_dfp_years()
    finally:
        await provider.close()
    if end_year is not None:
        return [y for y in available if start_year <= y <= end_year]
    return [y for y in available if y >= start_year]


async def _run(years: list[int], statement_types: list[StatementType], write_combined: bool) -> None:
    output_base = _pick_output_base_dir()
    provider = CVMProvider(timeout=60.0)
    summary: dict[str, object] = {'base_dir': str(output_base), 'files': []}
    combined_frames: dict[StatementType, list[pd.DataFrame]] = {st: [] for st in statement_types}
    try:
        for year in years:
            archive = await provider.fetch_dfp_year_zip(year)
            zf = zipfile.ZipFile(io.BytesIO(archive))
            members = set(zf.namelist())
            for st in statement_types:
                member = next((m for m in _statement_member_candidates(st, year) if m in members), None)
                if not member:
                    summary['files'].append({'statement': st.value, 'year': year, 'status': 'missing_in_zip'})
                    continue
                raw = zf.read(member)
                df = pd.read_csv(io.BytesIO(raw), sep=';', encoding='latin1', dtype=str, low_memory=False)
                cleaned = _clean_df(df, st)
                out_dir = output_base / st.value
                out_dir.mkdir(parents=True, exist_ok=True)
                out_file = out_dir / f'dfp_cia_aberta_{st.value}_con_{year}.json'
                out_file.write_text(cleaned.to_json(orient='records', force_ascii=False, indent=2), encoding='utf-8')
                combined_frames[st].append(cleaned)
                summary['files'].append(
                    {
                        'statement': st.value,
                        'year': year,
                        'status': 'written',
                        'rows': int(len(cleaned)),
                        'path': str(out_file),
                    }
                )
        if write_combined:
            for st, frames in combined_frames.items():
                if not frames:
                    continue
                combined = pd.concat(frames, ignore_index=True)
                out_dir = output_base / st.value
                out_dir.mkdir(parents=True, exist_ok=True)
                combined_file = out_dir / f'dfp_cia_aberta_{st.value}_con_all_years.json'
                combined_file.write_text(
                    combined.to_json(orient='records', force_ascii=False, indent=2),
                    encoding='utf-8',
                )
                summary['files'].append(
                    {
                        'statement': st.value,
                        'year': 'all',
                        'status': 'written_combined',
                        'rows': int(len(combined)),
                        'path': str(combined_file),
                    }
                )
    finally:
        await provider.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description='Download and normalize CVM DFP statements into Clean_Data_Json')
    parser.add_argument('--years', help='Comma-separated years (example: 2020,2021,2024)')
    parser.add_argument('--statements', help='Comma-separated statement types (BPA,BPP,DRE,DFC,DVA)')
    parser.add_argument('--auto-range', action='store_true', help='Discover available years automatically from CVM')
    parser.add_argument('--start-year', type=int, default=2010, help='Start year when --auto-range is used')
    parser.add_argument('--end-year', type=int, help='Optional end year filter for --auto-range')
    parser.add_argument('--write-combined', action='store_true', help='Also write one combined all-years JSON per statement')
    args = parser.parse_args()

    if args.auto_range:
        years = asyncio.run(_discover_years(start_year=args.start_year, end_year=args.end_year))
    else:
        years = _parse_years(args.years)
    statement_types = _parse_statement_types(args.statements)
    if not years:
        print(json.dumps({'status': 'no_years_available', 'start_year': args.start_year, 'end_year': args.end_year}, indent=2))
        return
    asyncio.run(_run(years=years, statement_types=statement_types, write_combined=args.write_combined))


if __name__ == '__main__':
    main()
