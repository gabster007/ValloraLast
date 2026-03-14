from fastapi import APIRouter

from apps.api.app.api.v1.ai import router as ai_router
from apps.api.app.api.v1.analysis import router as analysis_router
from apps.api.app.api.v1.auth import router as auth_router
from apps.api.app.api.v1.company import router as company_router
from apps.api.app.api.v1.financials import router as financials_router
from apps.api.app.api.v1.ingestion import router as ingestion_router
from apps.api.app.api.v1.portfolio import router as portfolio_router
from apps.api.app.api.v1.prices import router as prices_router
from apps.api.app.api.v1.valuation import router as valuation_router
from apps.api.app.api.v1.watchlist import router as watchlist_router

router = APIRouter()
router.include_router(ai_router)
router.include_router(auth_router)
router.include_router(portfolio_router)
router.include_router(company_router)
router.include_router(financials_router)
router.include_router(valuation_router)
router.include_router(analysis_router)
router.include_router(prices_router)
router.include_router(ingestion_router)
router.include_router(watchlist_router)
