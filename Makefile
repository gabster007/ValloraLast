.PHONY: api worker web lint test test-all migrate-up sync-cvm sync-cvm-auto sync-prices stack-up stack-down

api:
	uvicorn apps.api.app.main:app --reload --host 0.0.0.0 --port 8000

worker:
	arq apps.worker.worker.WorkerSettings

web:
	cd apps/web && npm run dev

lint:
	ruff check apps packages tests

format:
	ruff check apps packages tests --fix

test:
	pytest -q tests/unit packages/analytics/tests

test-all:
	pytest -q tests/integration tests/unit packages/analytics/tests

migrate-up:
	alembic upgrade head

sync-cvm:
	python -m apps.worker.sync_cvm

sync-cvm-auto:
	python -m apps.worker.sync_cvm --auto-range --start-year 2010 --statements BPA,BPP,DRE,DFC

sync-prices:
	python -m apps.worker.sync_prices --years-back 10 --limit 5000

stack-up:
	docker compose up -d postgres redis

stack-down:
	docker compose down
