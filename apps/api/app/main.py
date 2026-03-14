from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from apps.api.app.api.v1 import router as v1_router
from apps.api.app.core.problem import (
    ProblemException,
    http_exception_handler,
    problem_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from apps.api.app.middleware.rate_limit import InMemoryRateLimitMiddleware
from packages.common.settings import get_settings
from packages.observability.logging import setup_logging
from packages.observability.tracing import setup_tracing

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(title=settings.app_name, version='1.0.0')
app.add_exception_handler(ProblemException, problem_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)
app.add_middleware(InMemoryRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)
setup_tracing(
    app,
    service_name='vallora-api',
    otlp_endpoint=settings.otel_exporter_otlp_endpoint,
    enabled=settings.otel_enabled,
)

app.include_router(v1_router, prefix=settings.api_prefix)


@app.get('/healthz')
async def healthz() -> dict[str, str]:
    return {'status': 'ok'}
