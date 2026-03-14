# Vallora Production Platform (Strangler v1)

This repository now contains a new production-grade SaaS architecture running in parallel with the legacy stack.

## New monorepo layout

- `apps/api`: FastAPI v1 backend (`/api/v1/*`)
- `apps/worker`: Arq background worker
- `apps/web`: React + TypeScript + Tailwind + ECharts frontend
- `packages/domain`: domain enums/errors
- `packages/analytics`: deterministic financial models (DCF/ratios/beta/portfolio)
- `packages/ingestion`: ingestion and validation pipeline
- `packages/providers`: async provider adapters (CVM/B3/Yahoo/BCB)
- `packages/storage`: SQLAlchemy models/repositories + Alembic migrations
- `packages/auth`: Appwrite JWT verification + RBAC
- `packages/observability`: structured logging + tracing setup

## Run locally

1. `cp .env.example .env`
2. `docker compose up -d postgres redis`
3. `pip install -e .[dev]`
4. `alembic upgrade head`
5. `make api`
6. `make worker`
7. `cd apps/web && npm install && npm run dev`

### Local auth for development

- `AUTH_DEV_MODE=true` in `.env` enables backend local auth bypass for requests without Appwrite JWT.
- Keep this disabled in staging/production.

## Data sync (CVM)

- Manual sync (current and previous year, all statements):
  - `make sync-cvm`
- Auto range sync (2010 -> latest year available on CVM):
  - `make sync-cvm-auto`
- Manual sync for specific scope:
  - `python -m apps.worker.sync_cvm --years 2024,2025 --statements BPA,BPP,DRE,DFC`
- Automatic sync:
  - run `make worker` and keep worker process alive; Arq cron runs daily at 03:00.
  - price sync from Yahoo runs daily at 04:00.

## Prices sync (Yahoo)

- Manual sync:
  - `make sync-prices`
- API-triggered sync:
  - `POST /api/v1/ingestion/sync/prices?years_back=10&limit=5000`

## Test commands

- Backend lint: `make lint`
- Full Python tests: `make test-all`
- Frontend lint: `cd apps/web && npm run lint`
- Frontend build: `cd apps/web && npm run build`

## API surface

- `/api/v1/auth`
- `/api/v1/portfolio`
- `/api/v1/company`
- `/api/v1/financials`
- `/api/v1/valuation`
- `/api/v1/analysis`
- `/api/v1/prices`

## Notes

- Legacy code (`backend/`, `frontend_clean/`) remains intact for migration safety.
- New backend enforces auth and tenant-aware access at API level.
