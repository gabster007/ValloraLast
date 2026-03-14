# Step-by-step migration plan (Legacy -> v1)

1. Deploy v1 infrastructure (Postgres/Timescale, Redis, API, Worker) alongside legacy stack.
2. Backfill canonical company metadata into `companies`.
3. Migrate wallets and positions from legacy JSON into `wallets` and `portfolio_positions`.
4. Start CVM/B3/Yahoo/BCB ingestion jobs writing to `financial_statements` and `prices_daily`.
5. Enable `/api/v1/portfolio` for internal users and validate tenant isolation.
6. Enable `/api/v1/company`, `/financials`, `/prices` and cut frontend data reads to v1.
7. Enable `/api/v1/valuation` with sync + async DCF paths and cache.
8. Roll out new `apps/web` pages behind feature flag per route.
9. Decommission legacy duplicated modules/routes after traffic reaches 100% on v1.
