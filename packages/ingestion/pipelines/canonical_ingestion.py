from datetime import datetime

import pandas as pd

from packages.ingestion.schemas.financials import financial_statement_schema


class CanonicalIngestionPipeline:
    def normalize_financials(self, rows: list[dict]) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        validated = financial_statement_schema.validate(df)
        return validated

    def validate_balance_integrity(self, rows: list[dict]) -> list[str]:
        # Lightweight integrity hook. Extend with statement equation checks by company/year.
        issues: list[str] = []
        seen = set()
        for row in rows:
            key = (row.get('company_symbol'), row.get('statement_type'), row.get('fiscal_year'), row.get('line_code'))
            if key in seen:
                issues.append(f'duplicate_line:{key}')
            seen.add(key)
        return issues

    def build_run_record(self, provider: str, dataset: str, row_count: int) -> dict:
        return {
            'provider': provider,
            'dataset': dataset,
            'row_count': row_count,
            'started_at': datetime.utcnow().isoformat(),
            'status': 'completed',
        }
