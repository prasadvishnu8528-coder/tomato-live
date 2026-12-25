
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.restaurant_service import create_restaurant


@pytest.mark.asyncio
async def test_create_restaurant_success():
    # Mock database session
    session = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    # Fake restaurant data
    payload = SimpleNamespace(
        name="Test Restaurant",
        address="Ghaziabad, Uttar Pradesh",
        latitude=28.6692,
        longitude=77.4538,
    )

    # Fake restaurant owner
    owner = SimpleNamespace(id=5)

    # Call service function
    restaurant = await create_restaurant(
        session=session,
        payload=payload,
        owner=owner,
    )

    # Verify restaurant fields
    assert restaurant.owner_id == 5
    assert restaurant.name == "Test Restaurant"
    assert restaurant.address == "Ghaziabad, Uttar Pradesh"
    assert restaurant.latitude == 28.6692
    assert restaurant.longitude == 77.4538

    # Verify database operations
    session.add.assert_called_once_with(restaurant)
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(restaurant)
