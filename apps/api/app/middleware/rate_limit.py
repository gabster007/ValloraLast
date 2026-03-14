import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from packages.common.settings import get_settings


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.settings = get_settings()
        self.window = 60
        self.max_requests = self.settings.rate_limit_per_minute
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        key = request.headers.get('Authorization') or request.client.host
        now = time.time()
        bucket = self.hits[key]

        while bucket and bucket[0] < now - self.window:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            from apps.api.app.core.problem import problem_response

            return problem_response(
                request,
                status=429,
                title='Too Many Requests',
                detail='Rate limit exceeded',
                type_='https://docs.vallora.dev/errors/rate-limit',
            )

        bucket.append(now)
        return await call_next(request)
