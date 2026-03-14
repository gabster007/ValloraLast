from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx
import jwt
from jwt import PyJWKClient

from packages.common.settings import get_settings


@dataclass
class AuthContext:
    user_id: str
    tenant_id: str
    email: str | None
    roles: list[str]
    raw_claims: dict[str, Any]


@lru_cache(maxsize=1)
def _jwk_client() -> PyJWKClient:
    settings = get_settings()
    return PyJWKClient(settings.appwrite_jwks_effective_url)


def _claims_to_context(claims: dict[str, Any]) -> AuthContext:
    user_id = str(claims.get('sub') or claims.get('userId') or claims.get('$id') or '')
    tenant_id = str(claims.get('tenant_id') or claims.get('projectId') or get_settings().appwrite_project_id or 'default')
    email = claims.get('email')
    roles = claims.get('roles', ['user'])
    if isinstance(roles, str):
        roles = [roles]
    if not user_id:
        raise ValueError('JWT missing user id claim')
    return AuthContext(
        user_id=user_id,
        tenant_id=tenant_id,
        email=email,
        roles=[str(r).lower() for r in roles],
        raw_claims=claims,
    )


def _introspect_with_appwrite(token: str) -> AuthContext:
    settings = get_settings()
    url = f'{settings.appwrite_endpoint.rstrip("/")}/account'
    headers = {
        'X-Appwrite-Project': settings.appwrite_project_id,
        'X-Appwrite-JWT': token,
    }
    with httpx.Client(timeout=8.0) as client:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        payload = resp.json() or {}
    claims = {
        '$id': payload.get('$id'),
        'name': payload.get('name'),
        'email': payload.get('email'),
        'projectId': settings.appwrite_project_id,
        'roles': ['user'],
    }
    return _claims_to_context(claims)


def verify_appwrite_jwt(token: str) -> AuthContext:
    try:
        signing_key = _jwk_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=['RS256', 'RS384', 'RS512', 'ES256', 'EdDSA'],
            options={'verify_aud': False},
        )
        return _claims_to_context(claims)
    except Exception:
        # Fallback for provider-specific JWT formats not covered by local JWK decode.
        return _introspect_with_appwrite(token)
