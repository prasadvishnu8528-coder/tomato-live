
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_password, verify_password
from app.models.enums import Role
from app.models.user import User
from app.repositories.user_repository import get_user_by_email
from app.schemas.user import UserCreate


async def register_user(
    session: AsyncSession,
    payload: UserCreate,
) -> User:

    # Public registration only allows CUSTOMER accounts.
    if payload.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Public registration is only available for customers",
        )

    email = str(payload.email).lower().strip()

    existing_user = await get_user_by_email(session, email)

    if existing_user:
        raise AppError(
            409,
            "EMAIL_ALREADY_EXISTS",
            "An account with this email already exists",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=Role.CUSTOMER,
    )

    try:
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user

    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            409,
            "EMAIL_ALREADY_EXISTS",
            "An account with this email already exists",
        ) from exc


async def authenticate_user(
    session: AsyncSession,
    email: str,
    password: str,
) -> User:

    user = await get_user_by_email(session, email)

    if user is None or not verify_password(password, user.password_hash):
        raise AppError(
            401,
            "INVALID_CREDENTIALS",
            "Incorrect email or password",
        )

    if not user.is_active:
        raise AppError(
            401,
            "ACCOUNT_INACTIVE",
            "Your account is inactive",
        )

    return user
