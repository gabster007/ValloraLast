import hashlib
import json
from datetime import datetime


def snapshot_checksum(rows: list[dict]) -> str:
    payload = json.dumps(rows, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def snapshot_metadata(provider: str, dataset: str, row_count: int) -> dict:
    return {
        'provider': provider,
        'dataset': dataset,
        'row_count': row_count,
        'generated_at': datetime.utcnow().isoformat(),
    }
