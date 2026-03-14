from packages.providers.base import AsyncProvider


class B3Provider(AsyncProvider):
    async def fetch_listed_companies(self) -> list[dict]:
        return []
