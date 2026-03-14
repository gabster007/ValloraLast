from fastapi import APIRouter, Depends

from apps.api.app.api.v1.schemas import UserMeResponse
from apps.api.app.core.deps import role_guard
from packages.auth.jwt import AuthContext

router = APIRouter(prefix='/auth', tags=['auth'])


@router.get('/me', response_model=UserMeResponse)
async def me(ctx: AuthContext = Depends(role_guard('admin', 'analyst', 'user'))):
    return UserMeResponse(user_id=ctx.user_id, tenant_id=ctx.tenant_id, roles=ctx.roles, email=ctx.email)
