from typing import Any

import httpx


class AsyncProvider:
    def __init__(self, timeout: float = 30.0):
        self.client = httpx.AsyncClient(timeout=timeout)

    async def close(self) -> None:
        await self.client.aclose()

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    async def get_bytes(self, url: str, params: dict[str, Any] | None = None) -> bytes:
        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return response.content
