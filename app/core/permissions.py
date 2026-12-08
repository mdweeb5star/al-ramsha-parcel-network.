from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from app.api.dependencies import get_current_user
from app.models.identity import User


def require_permission(permission_key: str) -> Callable:
    def guard(user: User = Depends(get_current_user)) -> User:
        permission_keys = {permission.key for role in user.roles for permission in role.permissions}
        if permission_key not in permission_keys:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="permission_denied")
        return user

    return guard
