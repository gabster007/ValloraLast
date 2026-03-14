import pytest

from packages.auth.rbac import require_role
from packages.domain.errors import AuthorizationError


def test_require_role_accepts_member():
    require_role(['analyst'], {'admin', 'analyst'})


def test_require_role_rejects_missing_role():
    with pytest.raises(AuthorizationError):
        require_role(['user'], {'admin'})
