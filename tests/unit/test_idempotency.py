from types import SimpleNamespace

import pytest

from apps.api.app.core.idempotency import (
    get_cached_idempotent_response,
    make_idempotency_cache_key,
    store_idempotent_response,
)
from packages.auth.jwt import AuthContext


def _request(method: str = 'POST', path: str = '/api/v1/portfolio/wallets'):
    return SimpleNamespace(method=method, url=SimpleNamespace(path=path))


def _ctx() -> AuthContext:
    return AuthContext(
        user_id='user-1',
        tenant_id='tenant-1',
        email='a@b.com',
        roles=['user'],
        raw_claims={},
    )


def test_make_idempotency_cache_key() -> None:
    key = make_idempotency_cache_key(_request(), _ctx(), 'abc-123')
    assert key == 'idempotency:tenant-1:user-1:POST:/api/v1/portfolio/wallets:abc-123'


@pytest.mark.asyncio
async def test_get_cached_idempotent_response_returns_dict(monkeypatch) -> None:
    async def fake_get_json(key: str):
        return {'ok': True, 'key': key}

    monkeypatch.setattr('apps.api.app.core.idempotency.cache.get_json', fake_get_json)
    payload = await get_cached_idempotent_response(_request(), _ctx(), 'abc-123')
    assert payload and payload['ok'] is True


@pytest.mark.asyncio
async def test_store_idempotent_response_calls_cache(monkeypatch) -> None:
    calls = {}

    async def fake_set_json(key: str, value: dict, ttl_seconds: int):
        calls['key'] = key
        calls['value'] = value
        calls['ttl'] = ttl_seconds

    monkeypatch.setattr('apps.api.app.core.idempotency.cache.set_json', fake_set_json)
    await store_idempotent_response(_request(), _ctx(), 'abc-123', {'result': 'ok'})
    assert calls['key'].endswith(':abc-123')
    assert calls['value'] == {'result': 'ok'}
    assert calls['ttl'] > 0
