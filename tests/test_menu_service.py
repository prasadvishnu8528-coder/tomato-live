
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AppError
from app.models.enums import Role
from app.models.menu_item import MenuItem
from app.models.restaurant import Restaurant
from app.services.menu_service import (
    create_menu_item,
    get_restaurant_menu,
)


@pytest.mark.asyncio
async def test_create_menu_item_success():
    session = AsyncMock()
    session.add = MagicMock()

    restaurant = MagicMock(spec=Restaurant)
    restaurant.id = 1
    restaurant.owner_id = 10

    result = MagicMock()
    result.scalar_one_or_none.return_value = restaurant
    session.execute.return_value = result

    owner = MagicMock()
    owner.id = 10
    owner.role = Role.RESTAURANT

    payload = MagicMock()
    payload.restaurant_id = 1
    payload.name = "Pizza"
    payload.description = "Cheese Pizza"
    payload.price_paise = 19900

    item = await create_menu_item(session, payload, owner)

    assert item.name == "Pizza"
    assert item.restaurant_id == 1
    assert item.price_paise == 19900
    session.add.assert_called_once()
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(item)


@pytest.mark.asyncio
async def test_create_menu_item_restaurant_not_found():
    session = AsyncMock()

    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result

    owner = MagicMock()
    owner.id = 10
    owner.role = Role.RESTAURANT

    payload = MagicMock()
    payload.restaurant_id = 999

    with pytest.raises(AppError) as exc:
        await create_menu_item(session, payload, owner)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_create_menu_item_forbidden_owner():
    session = AsyncMock()

    restaurant = MagicMock(spec=Restaurant)
    restaurant.id = 1
    restaurant.owner_id = 20

    result = MagicMock()
    result.scalar_one_or_none.return_value = restaurant
    session.execute.return_value = result

    owner = MagicMock()
    owner.id = 10
    owner.role = Role.RESTAURANT

    payload = MagicMock()
    payload.restaurant_id = 1

    with pytest.raises(AppError) as exc:
        await create_menu_item(session, payload, owner)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_can_create_menu_item():
    session = AsyncMock()
    session.add = MagicMock()

    restaurant = MagicMock(spec=Restaurant)
    restaurant.id = 1
    restaurant.owner_id = 20

    result = MagicMock()
    result.scalar_one_or_none.return_value = restaurant
    session.execute.return_value = result

    owner = MagicMock()
    owner.id = 99
    owner.role = Role.ADMIN

    payload = MagicMock()
    payload.restaurant_id = 1
    payload.name = "Burger"
    payload.description = "Veg Burger"
    payload.price_paise = 9900

    item = await create_menu_item(session, payload, owner)

    assert item.name == "Burger"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_restaurant_menu():
    session = AsyncMock()

    items = [
        MagicMock(spec=MenuItem),
        MagicMock(spec=MenuItem),
    ]

    result = MagicMock()
    result.scalars.return_value.all.return_value = items
    session.execute.return_value = result

    menu = await get_restaurant_menu(session, 1)

    assert menu == items
    assert len(menu) == 2
    session.execute.assert_awaited_once()
