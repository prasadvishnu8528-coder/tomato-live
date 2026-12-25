
from fastapi import FastAPI

from app.models.user import User
from app.models.enums import Role
from app.repositories.user_repository import (
    get_user_by_id,
    get_user_by_email,
)


async def test_get_user_by_id(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="repository_id@example.com",
            full_name="Repository Test",
            password_hash="test-hash",
            role=Role.CUSTOMER,
        )
        session.add(user)
        await session.commit()
        user_id = user.id

    async with app.state.session_factory() as session:
        result = await get_user_by_id(session, user_id)

    assert result is not None
    assert result.id == user_id
    assert result.email == "repository_id@example.com"


async def test_get_user_by_email_normalizes_email(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="repository_email@example.com",
            full_name="Email Test",
            password_hash="test-hash",
            role=Role.CUSTOMER,
        )
        session.add(user)
        await session.commit()

    async with app.state.session_factory() as session:
        result = await get_user_by_email(
            session,
            "  REPOSITORY_EMAIL@EXAMPLE.COM  ",
        )

    assert result is not None
    assert result.email == "repository_email@example.com"
