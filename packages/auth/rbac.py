from packages.domain.errors import AuthorizationError


def require_role(user_roles: list[str], accepted: set[str]) -> None:
    if not set(user_roles).intersection(accepted):
        raise AuthorizationError('User does not have required role')
