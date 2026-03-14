from fastapi import Request

from packages.auth.jwt import AuthContext
from packages.common.cache import cache

IDEMPOTENCY_TTL_SECONDS = 60 * 60 * 24


def make_idempotency_cache_key(request: Request, ctx: AuthContext, idempotency_key: str) -> str:
    return ':'.join(
        [
            'idempotency',
            ctx.tenant_id,
            ctx.user_id,
            request.method.upper(),
            request.url.path,
            idempotency_key.strip(),
        ]
    )


async def get_cached_idempotent_response(request: Request, ctx: AuthContext, idempotency_key: str | None) -> dict | None:
    if not idempotency_key:
        return None

    key = make_idempotency_cache_key(request, ctx, idempotency_key)
    try:
        cached = await cache.get_json(key)
    except Exception:  # pragma: no cover - redis outages should not fail write paths
        return None

    if isinstance(cached, dict):
        return cached
    return None


async def store_idempotent_response(
    request: Request,
    ctx: AuthContext,
    idempotency_key: str | None,
    response_payload: dict,
) -> None:
    if not idempotency_key:
        return

    key = make_idempotency_cache_key(request, ctx, idempotency_key)
    try:
        await cache.set_json(key, response_payload, ttl_seconds=IDEMPOTENCY_TTL_SECONDS)
    except Exception:  # pragma: no cover - redis outages should not fail write paths
        return
