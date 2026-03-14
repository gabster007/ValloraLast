import argparse
import asyncio
import json

from packages.ingestion.pipelines.prices_sync import sync_prices_from_yahoo
from packages.storage.db import SessionLocal


async def _run(years_back: int, limit: int) -> None:
    async with SessionLocal() as db:
        result = await sync_prices_from_yahoo(db=db, years_back=years_back, limit=limit)
    print(json.dumps(result, ensure_ascii=True, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description='Sync daily prices from Yahoo into prices_daily')
    parser.add_argument('--years-back', type=int, default=10)
    parser.add_argument('--limit', type=int, default=5000, help='Number of companies to attempt in one run')
    args = parser.parse_args()
    asyncio.run(_run(years_back=args.years_back, limit=args.limit))


if __name__ == '__main__':
    main()
