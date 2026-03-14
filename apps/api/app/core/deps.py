from typing import Annotated

import logging
from fastapi import Depends, Header

from apps.api.app.core.problem import ProblemException
from packages.auth.jwt import AuthContext, verify_appwrite_jwt
from packages.auth.rbac import require_role
from packages.common.settings import get_settings
from packages.storage.db import get_db_session

logger = logging.getLogger(__name__)
async def get_current_auth_context(authorization: Annotated[str | None, Header()] = None) -> AuthContext:
    settings = get_settings()
    if settings.auth_dev_mode and not authorization:
        return AuthContext(
            user_id='local-dev-user',
            tenant_id='local-dev-tenant',
            email='local@vallora.dev',
            roles=['admin', 'analyst', 'user'],
            raw_claims={'mode': 'dev_bypass'},
        )

    if not authorization or not authorization.lower().startswith('bearer '):
        raise ProblemException(status=401, title='Unauthorized', detail='Missing bearer token')

    token = authorization.split(' ', 1)[1].strip()
    try:
        return verify_appwrite_jwt(token)
    except Exception as exc:  # pragma: no cover
        logger.warning('JWT verification failed: %s', str(exc))
        raise ProblemException(status=401, title='Unauthorized', detail='Invalid token') from exc


def role_guard(*roles: str):
    async def _guard(ctx: Annotated[AuthContext, Depends(get_current_auth_context)]) -> AuthContext:
        require_role(ctx.roles, set(roles))
        return ctx

    return _guard
