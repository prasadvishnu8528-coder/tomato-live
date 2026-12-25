
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import IntegrityError
from app.core.errors import AppError
from app.models.enums import Role
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.auth_service import register_user, authenticate_user


from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.restaurant_service import create_restaurant


@pytest.mark.asyncio
async def test_create_restaurant_success():
    session = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    payload = SimpleNamespace(
        name="Test Restaurant",
        address="Ghaziabad, Uttar Pradesh",
        latitude=28.6692,
        longitude=77.4538,
    )

    owner = SimpleNamespace(id=5)

    restaurant = await create_restaurant(
        session=session,
        payload=payload,
        owner=owner,
    )

    assert restaurant.owner_id == 5
    assert restaurant.name == "Test Restaurant"
    assert restaurant.address == "Ghaziabad, Uttar Pradesh"
    assert restaurant.latitude == 28.6692
    assert restaurant.longitude == 77.4538

    session.add.assert_called_once_with(restaurant)
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(restaurant)


@pytest.mark.asyncio
async def test_register_customer_success(monkeypatch):
    session = AsyncMock()
    session.add = lambda user: None
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=None),
    )

    payload = UserCreate(
        email="  TEST@EXAMPLE.COM  ",
        full_name=" Vishnu ",
        password="StrongPassword123",
        role=Role.CUSTOMER,
    )

    user = await register_user(session, payload)

    assert user.email == "test@example.com"
    assert user.full_name == "Vishnu"
    assert user.role == Role.CUSTOMER
    assert user.password_hash != "StrongPassword123"
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(user)


@pytest.mark.asyncio
async def test_register_rejects_non_customer():
    session = AsyncMock()

    payload = UserCreate(
        email="rider@example.com",
        full_name="Rider",
        password="StrongPassword123",
        role=Role.RIDER,
    )

    with pytest.raises(AppError) as exc:
        await register_user(session, payload)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_register_rejects_existing_email(monkeypatch):
    session = AsyncMock()

    existing_user = User(
        email="test@example.com",
        full_name="Existing",
        password_hash="hash",
        role=Role.CUSTOMER,
    )

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=existing_user),
    )

    payload = UserCreate(
        email="test@example.com",
        full_name="New User",
        password="StrongPassword123",
        role=Role.CUSTOMER,
    )

    with pytest.raises(AppError) as exc:
        await register_user(session, payload)

    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_authenticate_success(monkeypatch):
    user = User(
        email="test@example.com",
        full_name="Vishnu",
        password_hash="hashed-password",
        role=Role.CUSTOMER,
        is_active=True,
    )

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=user),
    )
    monkeypatch.setattr(
        "app.services.auth_service.verify_password",
        lambda password, hashed: password == "correct-password",
    )

    result = await authenticate_user(
        AsyncMock(),
        "test@example.com",
        "correct-password",
    )

    assert result is user


@pytest.mark.asyncio
async def test_authenticate_invalid_credentials(monkeypatch):
    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=None),
    )

    with pytest.raises(AppError) as exc:
        await authenticate_user(
            AsyncMock(),
            "missing@example.com",
            "wrong-password",
        )

    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_authenticate_inactive_user(monkeypatch):
    user = User(
        email="inactive@example.com",
        full_name="Inactive",
        password_hash="hashed-password",
        role=Role.CUSTOMER,
        is_active=False,
    )

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=user),
    )
    monkeypatch.setattr(
        "app.services.auth_service.verify_password",
        lambda password, hashed: True,
    )

    with pytest.raises(AppError) as exc:
        await authenticate_user(
            AsyncMock(),
            "inactive@example.com",
            "correct-password",
        )

    assert exc.value.status_code == 401
    assert exc.value.code == "ACCOUNT_INACTIVE"





@pytest.mark.asyncio
async def test_register_integrity_error_rolls_back(monkeypatch):
    session = AsyncMock()
    session.add = lambda user: None
    session.commit = AsyncMock(
        side_effect=IntegrityError("INSERT", {}, Exception("duplicate"))
    )
    session.rollback = AsyncMock()

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=None),
    )

    payload = UserCreate(
        email="duplicate@example.com",
        full_name="Test User",
        password="StrongPassword123",
        role=Role.CUSTOMER,
    )

    with pytest.raises(AppError) as exc:
        await register_user(session, payload)

    assert exc.value.status_code == 409
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_authenticate_wrong_password(monkeypatch):
    user = User(
        email="test@example.com",
        full_name="Test User",
        password_hash="hashed-password",
        role=Role.CUSTOMER,
        is_active=True,
    )

    monkeypatch.setattr(
        "app.services.auth_service.get_user_by_email",
        AsyncMock(return_value=user),
    )
    monkeypatch.setattr(
        "app.services.auth_service.verify_password",
        lambda password, hashed: False,
    )

    with pytest.raises(AppError) as exc:
        await authenticate_user(
            AsyncMock(),
            "test@example.com",
            "wrong-password",
        )

    assert exc.value.status_code == 401
    assert exc.value.code == "INVALID_CREDENTIALS"
