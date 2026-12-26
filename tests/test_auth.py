from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.models.enums import Role


def test_password_hashing() -> None:
    hashed = hash_password("correct-password")
    assert hashed != "correct-password"
    assert verify_password("correct-password", hashed)
    assert not verify_password("wrong-password", hashed)


def test_token_round_trip_and_expiry() -> None:
    settings = get_settings()
    assert decode_access_token(create_access_token(7, settings), settings) == 7
    expired = create_access_token(7, settings, expires_in=timedelta(seconds=-1))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired, settings)


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.RIDER, 200), (Role.CUSTOMER, 403)]
)
async def test_role_dependency(
    app: FastAPI, client: AsyncClient, role: Role, expected: int
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="u@example.com",
            full_name="U",
            password_hash=hash_password("password1"),
            role=role,
        )
        session.add(user)
        await session.commit()
    token = create_access_token(user.id, get_settings())
    response = await client.get(
        "/_test/rider", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == expected
    assert "password_hash" not in response.text


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}])
async def test_bad_credentials(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get("/_test/rider", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_decode_access_token_rejects_invalid_subject() -> None:
    settings = get_settings()

    # JWT ko manually invalid subject ke saath create kar rahe hain.
    token = jwt.encode(
        {
            "sub": "not-a-number",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(jwt.InvalidTokenError, match="Invalid subject"):
        decode_access_token(token, settings)


async def test_inactive_user_cannot_access_protected_route(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="inactive@example.com",
            full_name="Inactive User",
            password_hash=hash_password("password1"),
            role=Role.RIDER,
            is_active=False,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        token = create_access_token(user.id, get_settings())

    response = await client.get(
        "/_test/rider",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_decode_access_token_rejects_null_subject() -> None:
    settings = get_settings()

    token = jwt.encode(
        {
            "sub": None,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, settings)


async def test_deleted_user_cannot_access_protected_route(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="deleted@example.com",
            full_name="Deleted User",
            password_hash=hash_password("password1"),
            role=Role.RIDER,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        token = create_access_token(user.id, get_settings())

        await session.delete(user)
        await session.commit()

    response = await client.get(
        "/_test/rider",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
