from collections.abc import Awaitable, Callable
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.models.enums import Role
from app.models.user import User
from app.repositories.user_repository import get_user_by_id

bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> AppError:
    return AppError(
        401,
        "UNAUTHORIZED",
        "Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    if credentials is None:
        raise _unauthorized()
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except jwt.InvalidTokenError as exc:
        raise _unauthorized() from exc
    user = await get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], Awaitable[User]]:
    """Usage: Depends(require_roles(Role.RIDER)). Role is read from the DB, not the token."""

    async def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise AppError(
                403, "FORBIDDEN", "You do not have permission to perform this action"
            )
        return user

    return checker
