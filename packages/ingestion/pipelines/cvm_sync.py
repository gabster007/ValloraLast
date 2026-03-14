import io
import json
import uuid
import zipfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.domain.enums import StatementType
from packages.providers.cvm.client import CVMProvider
from packages.common.settings import get_settings
from packages.storage.models import (
    Company,
    FinancialStatement,
    FreCapitalSocial,
    FreDistribuicaoCapital,
    FreOutroValorMobiliario,
    FreParticipacaoSociedade,
    FrePosicaoAcionaria,
    IngestionSnapshot,
)


def _sanitize_record(record: dict) -> dict:
    output: dict = {}
    for key, value in record.items():
        if pd.isna(value):
            output[key] = None
        else:
            output[key] = value
    return output


def _normalize_cvm_code(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''
    if raw.endswith('.0'):
        raw = raw[:-2]
    return raw


def _normalize_cnpj(value: object) -> str:
    return ''.join(ch for ch in str(value or '') if ch.isdigit())


def _normalize_ticker(value: object) -> str:
    return str(value or '').strip().upper().replace('.SA', '')


def _ticker_rank(ticker: str) -> int:
    t = _normalize_ticker(ticker)
    if t.endswith('3'):
        return 0
    if t.endswith('4'):
        return 1
    if t.endswith('11'):
        return 2
    return 9


def _statement_member_candidates(
    statement_type: StatementType,
    year: int,
    document_type: str,
    statement_scope: str,
) -> list[str]:
    doc = document_type.lower()
    scope = statement_scope.lower()
    prefix = 'dfp' if doc == 'dfp' else 'itr'

    if statement_type == StatementType.DFC:
        return [
            f'{prefix}_cia_aberta_DFC_MI_{scope}_{year}.csv',
            f'{prefix}_cia_aberta_DFC_MD_{scope}_{year}.csv',
        ]
    return [f'{prefix}_cia_aberta_{statement_type.value}_{scope}_{year}.csv']


def _read_cvm_csv_payload(payload: bytes, members: list[str]) -> pd.DataFrame:
    if payload[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            member_names = {name.lower(): name for name in zf.namelist()}
            selected_members = [member_names[m.lower()] for m in members if m.lower() in member_names]
            if not selected_members:
                raise ValueError(f'zip payload missing expected members: {members}')
            frames = []
            for member in selected_members:
                with zf.open(member) as fp:
                    frames.append(
                        pd.read_csv(
                            fp,
                            sep=';',
                            encoding='latin1',
                            decimal=',',
                            thousands='.',
                            low_memory=False,
                        )
                    )
            return pd.concat(frames, ignore_index=True)

    return pd.read_csv(
        io.BytesIO(payload),
        sep=';',
        encoding='latin1',
        decimal=',',
        thousands='.',
        low_memory=False,
    )


def _parse_year(value: object) -> int | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if len(raw) >= 4 and raw[:4].isdigit():
        return int(raw[:4])
    return None


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    raw = str(value).strip()
    if not raw:
        return None
    if ',' in raw and '.' in raw:
        raw = raw.replace('.', '').replace(',', '.')
    elif ',' in raw:
        raw = raw.replace(',', '.')
    else:
        raw = raw
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def _to_int(value: object) -> int | None:
    dec = _to_decimal(value)
    if dec is None:
        return None
    try:
        return int(dec)
    except Exception:
        return None


def _to_datetime(value: object) -> datetime | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    dt = pd.to_datetime(raw, errors='coerce')
    if pd.isna(dt):
        return None
    ts = dt.to_pydatetime()
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts


def _derive_fiscal_period(period_end: datetime | None, document_type: str) -> str | None:
    if period_end is None:
        return None
    if document_type.upper() == 'DFP':
        return 'FY'
    quarter = ((period_end.month - 1) // 3) + 1
    quarter = max(1, min(4, quarter))
    return f'Q{quarter}'


async def _company_by_cvm_code(db: AsyncSession) -> dict[str, uuid.UUID]:
    rows = (await db.execute(select(Company.id, Company.cvm_code))).all()
    output: dict[str, uuid.UUID] = {}
    for company_id, cvm_code in rows:
        if cvm_code:
            output[_normalize_cvm_code(cvm_code)] = company_id
    return output


async def _company_by_cnpj(db: AsyncSession) -> dict[str, uuid.UUID]:
    rows = (await db.execute(select(Company.id, Company.metadata_json))).all()
    output: dict[str, uuid.UUID] = {}
    for company_id, metadata in rows:
        meta = metadata or {}
        cnpj_candidates = [
            ((meta.get('fca_valor_mobiliario') or {}).get('cnpj')),
            ((meta.get('fca_geral') or {}).get('CNPJ_Companhia')),
            ((meta.get('cad') or {}).get('CNPJ_CIA')),
            ((meta.get('cad') or {}).get('CNPJ_Companhia')),
        ]
        for value in cnpj_candidates:
            cnpj = _normalize_cnpj(value)
            if cnpj:
                output[cnpj] = company_id
                break
    return output


def _is_active_b3_equity(row: dict) -> bool:
    entidade = str(row.get('Sigla_Entidade_Administradora') or '').strip().upper()
    fim = str(row.get('Data_Fim_Negociacao') or '').strip()
    ticker = _normalize_ticker(row.get('Codigo_Negociacao'))
    valor = str(row.get('Valor_Mobiliario') or '').strip().casefold()
    is_b3 = entidade == 'B3'
    is_active = not fim
    is_equity = ('ação' in valor) or ('acoes' in valor) or ('ordin' in valor) or ('prefer' in valor)
    return is_b3 and is_active and bool(ticker) and is_equity


def _find_member_name(zip_names: list[str], needle: str, year: int) -> str | None:
    needle_lower = needle.lower()
    year_s = str(year)
    for name in zip_names:
        lower = name.lower()
        if needle_lower in lower and year_s in lower and lower.endswith('.csv'):
            return name
    for name in zip_names:
        lower = name.lower()
        if needle_lower in lower and lower.endswith('.csv'):
            return name
    return None


async def _latest_fca_maps(provider: CVMProvider) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return maps keyed by CVM code:
    - ticker map from fca_valor_mobiliario (B3 active equities only)
    - master data map from fca_geral
    """
    years = await provider.list_available_fca_years()
    target_years = [y for y in years if y >= 2024] or years[-3:]
    if not target_years:
        return {}, {}

    valor_frames: list[pd.DataFrame] = []
    geral_frames: list[pd.DataFrame] = []
    for year in target_years:
        payload = await provider.fetch_fca_year_zip(year)
        valor = _read_cvm_csv_payload(payload, [f'fca_cia_aberta_valor_mobiliario_{year}.csv'])
        geral = _read_cvm_csv_payload(payload, [f'fca_cia_aberta_geral_{year}.csv'])
        valor['__year'] = year
        geral['__year'] = year
        valor_frames.append(valor)
        geral_frames.append(geral)

    valor_df = pd.concat(valor_frames, ignore_index=True) if valor_frames else pd.DataFrame()
    geral_df = pd.concat(geral_frames, ignore_index=True) if geral_frames else pd.DataFrame()
    if valor_df.empty and geral_df.empty:
        return {}, {}

    ticker_map: dict[str, dict] = {}
    if not valor_df.empty:
        valor_df['CNPJ_NORM'] = valor_df['CNPJ_Companhia'].map(_normalize_cnpj)
        valor_df['Codigo_Negociacao_NORM'] = valor_df['Codigo_Negociacao'].map(_normalize_ticker)
        valor_df['Versao_num'] = pd.to_numeric(valor_df.get('Versao'), errors='coerce').fillna(0).astype(int)
        valor_df = valor_df[valor_df.apply(lambda r: _is_active_b3_equity(r.to_dict()), axis=1)].copy()
        valor_df['ticker_rank'] = valor_df['Codigo_Negociacao_NORM'].map(_ticker_rank)
        # Keep latest version and best ticker class per CNPJ.
        valor_df = valor_df.sort_values(['CNPJ_NORM', 'Versao_num', '__year', 'ticker_rank'], ascending=[True, False, False, True])
        valor_latest = valor_df.drop_duplicates(subset=['CNPJ_NORM'], keep='first')
    else:
        valor_latest = pd.DataFrame()

    geral_map_by_cnpj: dict[str, dict] = {}
    if not geral_df.empty:
        geral_df['CNPJ_NORM'] = geral_df['CNPJ_Companhia'].map(_normalize_cnpj)
        geral_df['Versao_num'] = pd.to_numeric(geral_df.get('Versao'), errors='coerce').fillna(0).astype(int)
        geral_df = geral_df.sort_values(['CNPJ_NORM', 'Versao_num', '__year'], ascending=[True, False, False])
        geral_latest = geral_df.drop_duplicates(subset=['CNPJ_NORM'], keep='first')
        for _, row in geral_latest.iterrows():
            rec = _sanitize_record(row.to_dict())
            cnpj = _normalize_cnpj(rec.get('CNPJ_Companhia'))
            if cnpj:
                geral_map_by_cnpj[cnpj] = rec

    geral_map_by_cvm: dict[str, dict] = {}
    for _cnpj, rec in geral_map_by_cnpj.items():
        code = _normalize_cvm_code(rec.get('Codigo_CVM'))
        if code:
            geral_map_by_cvm[code] = rec

    if not valor_latest.empty:
        for _, row in valor_latest.iterrows():
            rec = _sanitize_record(row.to_dict())
            cnpj = _normalize_cnpj(rec.get('CNPJ_Companhia'))
            geral = geral_map_by_cnpj.get(cnpj, {})
            cvm_code = _normalize_cvm_code(geral.get('Codigo_CVM') or rec.get('Codigo_CVM'))
            if not cvm_code:
                continue
            ticker = _normalize_ticker(rec.get('Codigo_Negociacao'))
            ticker_map[cvm_code] = {
                'symbol': ticker,
                'segment': rec.get('Segmento'),
                'market': rec.get('Mercado'),
                'valor_mobiliario': rec.get('Valor_Mobiliario'),
                'cnpj': cnpj,
            }

    return ticker_map, geral_map_by_cvm


async def sync_cvm_companies(db: AsyncSession, provider: CVMProvider) -> dict:
    payload = await provider.fetch_company_registry_csv()
    df = _read_cvm_csv_payload(payload, members=['cad_cia_aberta.csv'])
    existing = (await db.execute(select(Company))).scalars().all()
    by_cvm = {str(row.cvm_code).strip(): row for row in existing if row.cvm_code}
    symbol_owner = {row.symbol_root: str(row.cvm_code).strip() for row in existing if row.symbol_root}

    settings = get_settings()
    ticker_map: dict[str, dict] = {}
    fca_master_by_cvm: dict[str, dict] = {}
    try:
        ticker_map, fca_master_by_cvm = await _latest_fca_maps(provider)
    except Exception:
        ticker_map = {}
        fca_master_by_cvm = {}

    # Fallback to legacy local map only if FCA is unavailable.
    if not ticker_map:
        ticker_candidates = [
            Path(settings.data_root) / 'ticker_b3.json',
            Path(settings.data_root) / 'Clean_Data_Json' / 'dados_empresa' / 'ticker_b3.json',
            Path('backend/data/Clean_Data_Json/dados_empresa/ticker_b3.json'),
        ]
        for ticker_file in ticker_candidates:
            if ticker_file.exists():
                try:
                    rows = json.loads(ticker_file.read_text(encoding='utf-8'))
                    for item in rows:
                        code = _normalize_cvm_code(item.get('codeCVM'))
                        symbol = str(item.get('issuingCompany') or '').strip().upper()
                        if code and symbol:
                            ticker_map[code] = {
                                'symbol': symbol,
                                'segment': item.get('segment'),
                                'market': item.get('market'),
                                'valor_mobiliario': None,
                                'cnpj': None,
                            }
                    break
                except Exception:
                    pass

    inserted = 0
    updated = 0
    seen_new_codes: set[str] = set()
    for row in df.to_dict(orient='records'):
        clean_row = _sanitize_record(row)
        cvm_code = _normalize_cvm_code(clean_row.get('CD_CVM'))
        if not cvm_code:
            continue
        legal_name = str(clean_row.get('DENOM_SOCIAL') or clean_row.get('DENOM_CIA') or f'CVM {cvm_code}').strip()
        market = str(clean_row.get('TP_MERC') or 'B3').strip() or 'B3'
        if market.lower() == 'nan':
            market = 'B3'
        ticker_info = ticker_map.get(cvm_code) or {}
        fca_master = fca_master_by_cvm.get(cvm_code) or {}
        # If FCA map is available, keep only active B3 equities.
        if ticker_map and not ticker_info:
            continue
        desired_symbol = _normalize_ticker(ticker_info.get('symbol')) or f'CVM{cvm_code}'
        mapped_sector = fca_master.get('Setor_Atividade')
        mapped_industry = ticker_info.get('segment') or fca_master.get('Categoria_Registro_CVM')
        owner = symbol_owner.get(desired_symbol)
        symbol_root = desired_symbol if owner in (None, cvm_code) else f'CVM{cvm_code}'
        entity = by_cvm.get(cvm_code)
        merged_metadata = {'cad': clean_row, 'fca_geral': fca_master, 'fca_valor_mobiliario': ticker_info}
        if entity:
            entity.legal_name = legal_name
            entity.market = market
            entity.metadata_json = merged_metadata
            if symbol_root:
                entity.symbol_root = symbol_root
                symbol_owner[symbol_root] = cvm_code
            if mapped_sector:
                entity.sector = str(mapped_sector)
            if mapped_industry:
                entity.industry = str(mapped_industry)
            updated += 1
            continue
        if cvm_code in seen_new_codes:
            continue

        db.add(
            Company(
                id=uuid.uuid4(),
                market=market,
                symbol_root=symbol_root,
                cvm_code=cvm_code,
                legal_name=legal_name,
                sector=str(mapped_sector) if mapped_sector else None,
                industry=str(mapped_industry) if mapped_industry else None,
                metadata_json=merged_metadata,
            )
        )
        symbol_owner[symbol_root] = cvm_code
        seen_new_codes.add(cvm_code)
        inserted += 1

    await db.commit()
    return {'rows_raw': int(df.shape[0]), 'inserted': inserted, 'updated': updated}


def _fre_target_members(year: int) -> dict[str, str]:
    return {
        'capital_social': f'fre_cia_aberta_capital_social_{year}.csv',
        'posicao_acionaria': f'fre_cia_aberta_posicao_acionaria_{year}.csv',
        'distribuicao_capital': f'fre_cia_aberta_distribuicao_capital_{year}.csv',
        'outro_valor_mobiliario': f'fre_cia_aberta_outro_valor_mobiliario_{year}.csv',
        'participacao_sociedade': f'fre_cia_aberta_participacao_sociedade_{year}.csv',
    }


async def sync_cvm_fre(db: AsyncSession, years: list[int]) -> dict:
    provider = CVMProvider(timeout=120.0)
    started_at = datetime.now(timezone.utc)
    result = {
        'started_at': started_at.isoformat(),
        'rows_inserted': 0,
        'rows_skipped': 0,
        'snapshots': [],
        'errors': [],
    }

    try:
        company_map = await _company_by_cvm_code(db)
        company_map_cnpj = await _company_by_cnpj(db)
        for year in years:
            try:
                payload = await provider.fetch_fre_year_zip(year)
            except Exception as exc:
                for dataset_suffix in _fre_target_members(year):
                    dataset = f'fre_{dataset_suffix}_{year}'
                    result['errors'].append({'dataset': dataset, 'error': str(exc)})
                    result['snapshots'].append({'dataset': dataset, 'status': 'missing_year_archive'})
                continue

            if payload[:2] != b'PK':
                for dataset_suffix in _fre_target_members(year):
                    dataset = f'fre_{dataset_suffix}_{year}'
                    result['errors'].append({'dataset': dataset, 'error': 'FRE payload is not a zip file'})
                    result['snapshots'].append({'dataset': dataset, 'status': 'invalid_archive'})
                continue

            with zipfile.ZipFile(io.BytesIO(payload)) as zf:
                member_map = {n.lower(): n for n in zf.namelist()}
                targets = _fre_target_members(year)
                for suffix, expected in targets.items():
                    dataset = f'fre_{suffix}_{year}'
                    snapshot = IngestionSnapshot(
                        id=uuid.uuid4(),
                        provider='cvm',
                        dataset=dataset,
                        as_of_date=datetime.now(timezone.utc),
                        checksum='pending',
                        status='running',
                        row_count=0,
                        started_at=datetime.now(timezone.utc),
                        finished_at=None,
                        metadata_json={'source': 'dados.cvm.gov.br'},
                    )
                    db.add(snapshot)
                    await db.flush()

                    try:
                        member = member_map.get(expected.lower()) or _find_member_name(zf.namelist(), suffix, year)
                        if not member:
                            snapshot.status = 'missing_member'
                            snapshot.finished_at = datetime.now(timezone.utc)
                            snapshot.checksum = 'missing'
                            snapshot.metadata_json = {'source': 'dados.cvm.gov.br', 'missing_member': expected}
                            result['snapshots'].append({'dataset': dataset, 'status': 'missing_member'})
                            await db.commit()
                            continue

                        with zf.open(member) as fp:
                            df = pd.read_csv(
                                fp,
                                sep=';',
                                encoding='latin1',
                                dtype=str,
                                on_bad_lines='skip',
                                low_memory=False,
                            )

                        if suffix == 'capital_social':
                            await db.execute(delete(FreCapitalSocial).where(FreCapitalSocial.fiscal_year == year))
                        elif suffix == 'posicao_acionaria':
                            await db.execute(delete(FrePosicaoAcionaria).where(FrePosicaoAcionaria.fiscal_year == year))
                        elif suffix == 'distribuicao_capital':
                            await db.execute(delete(FreDistribuicaoCapital).where(FreDistribuicaoCapital.fiscal_year == year))
                        elif suffix == 'outro_valor_mobiliario':
                            await db.execute(delete(FreOutroValorMobiliario).where(FreOutroValorMobiliario.fiscal_year == year))
                        elif suffix == 'participacao_sociedade':
                            await db.execute(delete(FreParticipacaoSociedade).where(FreParticipacaoSociedade.fiscal_year == year))

                        inserted = 0
                        skipped = 0
                        batch = []
                        for row in df.to_dict(orient='records'):
                            clean = _sanitize_record(row)
                            cvm_code = _normalize_cvm_code(clean.get('Codigo_CVM') or clean.get('CD_CVM'))
                            company_id = company_map.get(cvm_code) if cvm_code else None
                            if not company_id:
                                cnpj = _normalize_cnpj(clean.get('CNPJ_Companhia') or clean.get('CNPJ_CIA'))
                                company_id = company_map_cnpj.get(cnpj)
                            if not company_id:
                                skipped += 1
                                continue

                            ref_dt = _to_datetime(clean.get('Data_Referencia') or clean.get('DT_REFER'))
                            doc_id = str(clean.get('ID_Documento') or clean.get('ID_DOC') or '').strip() or None
                            if suffix == 'capital_social':
                                batch.append(
                                    FreCapitalSocial(
                                        id=uuid.uuid4(),
                                        company_id=company_id,
                                        fiscal_year=year,
                                        data_referencia=ref_dt,
                                        document_id=doc_id,
                                        tipo_capital=clean.get('Tipo_Capital'),
                                        valor_capital=_to_decimal(clean.get('Valor_Capital')),
                                        quantidade_acoes_ordinarias=_to_decimal(clean.get('Quantidade_Acoes_Ordinarias')),
                                        quantidade_acoes_preferenciais=_to_decimal(clean.get('Quantidade_Acoes_Preferenciais')),
                                        quantidade_total_acoes=_to_decimal(clean.get('Quantidade_Total_Acoes')),
                                        payload_json=clean,
                                        source_snapshot_id=snapshot.id,
                                    )
                                )
                            elif suffix == 'posicao_acionaria':
                                batch.append(
                                    FrePosicaoAcionaria(
                                        id=uuid.uuid4(),
                                        company_id=company_id,
                                        fiscal_year=year,
                                        data_referencia=ref_dt,
                                        document_id=doc_id,
                                        acionista=clean.get('Acionista'),
                                        cpf_cnpj_acionista=_normalize_cnpj(clean.get('CPF_CNPJ_Acionista')),
                                        quantidade_total_acoes_circulacao=_to_decimal(clean.get('Quantidade_Total_Acoes_Circulacao')),
                                        percentual_total_acoes_circulacao=_to_decimal(clean.get('Percentual_Total_Acoes_Circulacao')),
                                        acionista_controlador=str(clean.get('Acionista_Controlador') or '').strip(),
                                        payload_json=clean,
                                        source_snapshot_id=snapshot.id,
                                    )
                                )
                            elif suffix == 'distribuicao_capital':
                                batch.append(
                                    FreDistribuicaoCapital(
                                        id=uuid.uuid4(),
                                        company_id=company_id,
                                        fiscal_year=year,
                                        data_referencia=ref_dt,
                                        document_id=doc_id,
                                        quantidade_acionistas_pf=_to_int(clean.get('Quantidade_Acionistas_PF')),
                                        quantidade_acionistas_pj=_to_int(clean.get('Quantidade_Acionistas_PJ')),
                                        quantidade_acionistas_institucionais=_to_int(clean.get('Quantidade_Acionistas_Investidores_Institucionais')),
                                        quantidade_total_acoes_circulacao=_to_decimal(clean.get('Quantidade_Total_Acoes_Circulacao')),
                                        percentual_total_acoes_circulacao=_to_decimal(clean.get('Percentual_Total_Acoes_Circulacao')),
                                        payload_json=clean,
                                        source_snapshot_id=snapshot.id,
                                    )
                                )
                            elif suffix == 'outro_valor_mobiliario':
                                batch.append(
                                    FreOutroValorMobiliario(
                                        id=uuid.uuid4(),
                                        company_id=company_id,
                                        fiscal_year=year,
                                        data_referencia=ref_dt,
                                        document_id=doc_id,
                                        valor_mobiliario=clean.get('Valor_Mobiliario'),
                                        identificacao_valor_mobiliario=clean.get('Identificacao_Valor_Mobiliario'),
                                        data_emissao=_to_datetime(clean.get('Data_Emissao')),
                                        data_vencimento=_to_datetime(clean.get('Data_Vencimento')),
                                        quantidade=_to_decimal(clean.get('Quantidade')),
                                        valor=_to_decimal(clean.get('Valor')),
                                        saldo_devedor=_to_decimal(clean.get('Saldo_Devedor')),
                                        payload_json=clean,
                                        source_snapshot_id=snapshot.id,
                                    )
                                )
                            elif suffix == 'participacao_sociedade':
                                batch.append(
                                    FreParticipacaoSociedade(
                                        id=uuid.uuid4(),
                                        company_id=company_id,
                                        fiscal_year=year,
                                        data_referencia=ref_dt,
                                        document_id=doc_id,
                                        razao_social=clean.get('Razao_Social'),
                                        sociedade_cnpj=_normalize_cnpj(clean.get('CNPJ')),
                                        tipo_sociedade=clean.get('Tipo_Sociedade'),
                                        participacao_emissor=_to_decimal(clean.get('Participacao_Emissor')),
                                        valor_mercado=_to_decimal(clean.get('Valor_Mercado')),
                                        valor_contabil=_to_decimal(clean.get('Valor_Contabil')),
                                        payload_json=clean,
                                        source_snapshot_id=snapshot.id,
                                    )
                                )
                            inserted += 1

                        if batch:
                            db.add_all(batch)

                        snapshot.status = 'completed'
                        snapshot.row_count = inserted
                        snapshot.finished_at = datetime.now(timezone.utc)
                        snapshot.checksum = str(hash((dataset, inserted)))
                        snapshot.metadata_json = {
                            'source': 'dados.cvm.gov.br',
                            'rows_raw': int(df.shape[0]),
                            'rows_inserted': inserted,
                            'rows_skipped': skipped,
                            'member': member,
                        }
                        result['rows_inserted'] += inserted
                        result['rows_skipped'] += skipped
                        result['snapshots'].append({'dataset': dataset, 'status': 'completed', 'rows_inserted': inserted})
                        await db.commit()
                    except Exception as exc:
                        await db.rollback()
                        failed_snapshot = IngestionSnapshot(
                            id=uuid.uuid4(),
                            provider='cvm',
                            dataset=dataset,
                            as_of_date=datetime.now(timezone.utc),
                            checksum='failed',
                            status='failed',
                            row_count=0,
                            started_at=snapshot.started_at,
                            finished_at=datetime.now(timezone.utc),
                            metadata_json={'error': str(exc)},
                        )
                        db.add(failed_snapshot)
                        result['errors'].append({'dataset': dataset, 'error': str(exc)})
                        result['snapshots'].append({'dataset': dataset, 'status': 'failed'})
                        await db.commit()
    finally:
        await provider.close()

    result['finished_at'] = datetime.now(timezone.utc).isoformat()
    return result


async def sync_cvm_financials(
    db: AsyncSession,
    years: list[int],
    statement_types: list[StatementType],
    document_type: str = 'DFP',
    statement_scope: str = 'con',
) -> dict:
    provider = CVMProvider(timeout=120.0)
    document_type = document_type.upper()
    statement_scope = statement_scope.lower()
    if document_type not in {'DFP', 'ITR'}:
        raise ValueError('document_type must be DFP or ITR')
    if statement_scope not in {'con', 'ind'}:
        raise ValueError('statement_scope must be con or ind')
    period_type = 'annual' if document_type == 'DFP' else 'quarterly'
    dataset_prefix = document_type.lower()

    started_at = datetime.now(timezone.utc)
    result = {
        'started_at': started_at.isoformat(),
        'document_type': document_type,
        'statement_scope': statement_scope,
        'period_type': period_type,
        'rows_inserted': 0,
        'rows_skipped': 0,
        'snapshots': [],
        'errors': [],
    }

    try:
        company_sync = await sync_cvm_companies(db, provider)
        result['company_sync'] = company_sync
        company_map = await _company_by_cvm_code(db)
        year_archives: dict[int, bytes] = {}
        for year in years:
            if year not in year_archives:
                try:
                    if document_type == 'DFP':
                        year_archives[year] = await provider.fetch_dfp_year_zip(year)
                    else:
                        year_archives[year] = await provider.fetch_itr_year_zip(year)
                except Exception as exc:
                    for statement_type in statement_types:
                        dataset = f'{dataset_prefix}_{statement_type.value}_{statement_scope}_{year}'
                        result['errors'].append({'dataset': dataset, 'error': str(exc)})
                        result['snapshots'].append({'dataset': dataset, 'status': 'missing_year_archive'})
                    continue
            for statement_type in statement_types:
                dataset = f'{dataset_prefix}_{statement_type.value}_{statement_scope}_{year}'
                snapshot = IngestionSnapshot(
                    id=uuid.uuid4(),
                    provider='cvm',
                    dataset=dataset,
                    as_of_date=datetime.now(timezone.utc),
                    checksum='pending',
                    status='running',
                    row_count=0,
                    started_at=datetime.now(timezone.utc),
                    finished_at=None,
                    metadata_json={'source': 'dados.cvm.gov.br'},
                )
                db.add(snapshot)
                await db.flush()

                try:
                    payload = year_archives[year]
                    members = _statement_member_candidates(statement_type, year, document_type, statement_scope)
                    df = _read_cvm_csv_payload(payload, members)

                    # Replace year/type slice for deterministic reload behavior.
                    await db.execute(
                        delete(FinancialStatement).where(
                            FinancialStatement.statement_type == statement_type,
                            FinancialStatement.fiscal_year == year,
                            FinancialStatement.period_type == period_type,
                        )
                    )

                    inserted = 0
                    skipped = 0
                    rows_to_insert: list[FinancialStatement] = []
                    for row in df.to_dict(orient='records'):
                        cvm_code = _normalize_cvm_code(row.get('CD_CVM'))
                        company_id = company_map.get(cvm_code)
                        if not company_id:
                            skipped += 1
                            continue

                        fiscal_year = _parse_year(row.get('DT_FIM_EXERC')) or _parse_year(row.get('DT_REFER'))
                        if fiscal_year != year:
                            skipped += 1
                            continue

                        ordem_exerc = str(row.get('ORDEM_EXERC') or '').upper()
                        if ordem_exerc and 'ÚLTIMO' not in ordem_exerc and 'ULTIMO' not in ordem_exerc:
                            skipped += 1
                            continue

                        value = _to_decimal(row.get('VL_CONTA'))
                        if value is None:
                            skipped += 1
                            continue
                        period_end = _to_datetime(row.get('DT_FIM_EXERC')) or _to_datetime(row.get('DT_REFER'))
                        fiscal_period = _derive_fiscal_period(period_end, document_type=document_type)
                        # DFC values may arrive with legacy over-scaling; normalize to BRL base.
                        if statement_type == StatementType.DFC and abs(value) >= Decimal('1000000000000'):
                            value = value / Decimal('1000000000')
                        if abs(value) >= Decimal('1000000000000000000'):
                            skipped += 1
                            continue

                        rows_to_insert.append(
                            FinancialStatement(
                                id=uuid.uuid4(),
                                company_id=company_id,
                                statement_type=statement_type,
                                fiscal_year=year,
                                period_type=period_type,
                                period_end_date=period_end,
                                fiscal_period=fiscal_period,
                                line_code=str(row.get('CD_CONTA') or ''),
                                line_name=str(row.get('DS_CONTA') or ''),
                                value=value,
                                currency='BRL',
                                source_snapshot_id=snapshot.id,
                            )
                        )
                        inserted += 1

                    db.add_all(rows_to_insert)
                    snapshot.status = 'completed'
                    snapshot.row_count = inserted
                    snapshot.finished_at = datetime.now(timezone.utc)
                    snapshot.checksum = str(hash((dataset, inserted)))
                    snapshot.metadata_json = {
                        'source': 'dados.cvm.gov.br',
                        'rows_raw': int(df.shape[0]),
                        'rows_inserted': inserted,
                        'rows_skipped': skipped,
                    }
                    result['rows_inserted'] += inserted
                    result['rows_skipped'] += skipped
                    result['snapshots'].append({'dataset': dataset, 'status': 'completed', 'rows_inserted': inserted})
                    await db.commit()
                except Exception as exc:
                    await db.rollback()
                    failed_snapshot = IngestionSnapshot(
                        id=uuid.uuid4(),
                        provider='cvm',
                        dataset=dataset,
                        as_of_date=datetime.now(timezone.utc),
                        checksum='failed',
                        status='failed',
                        row_count=0,
                        started_at=snapshot.started_at,
                        finished_at=datetime.now(timezone.utc),
                        metadata_json={'error': str(exc)},
                    )
                    db.add(failed_snapshot)
                    result['errors'].append({'dataset': dataset, 'error': str(exc)})
                    result['snapshots'].append({'dataset': dataset, 'status': 'failed'})
                    await db.commit()
    finally:
        await provider.close()

    result['finished_at'] = datetime.now(timezone.utc).isoformat()
    return result
