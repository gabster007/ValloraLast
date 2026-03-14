import json

from redis.asyncio import Redis

from packages.common.settings import get_settings


class Cache:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.redis = Redis.from_url(self.settings.redis_url, decode_responses=True)

    async def get_json(self, key: str) -> dict | list | None:
        val = await self.redis.get(key)
        if not val:
            return None
        return json.loads(val)

    async def set_json(self, key: str, value: dict | list, ttl_seconds: int) -> None:
        await self.redis.set(key, json.dumps(value), ex=ttl_seconds)


cache = Cache()
