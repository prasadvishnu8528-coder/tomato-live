
from unittest.mock import AsyncMock

import pytest

from app.services import rider_location


@pytest.mark.asyncio
async def test_update_rider_location():
    redis = AsyncMock()

    result = await rider_location.update_rider_location(
        redis=redis,
        rider_id=2,
        latitude=28.6692,
        longitude=77.4538,
    )

    redis.geoadd.assert_awaited_once()
    redis.hset.assert_awaited_once()

    assert result["rider_id"] == 2
    assert result["latitude"] == 28.6692
    assert result["longitude"] == 77.4538
    assert result["message"] == "Location updated successfully"


@pytest.mark.asyncio
async def test_get_rider_location_not_found():
    redis = AsyncMock()
    redis.geopos.return_value = [None]

    result = await rider_location.get_rider_location(redis, 2)

    assert result is None


@pytest.mark.asyncio
async def test_get_rider_location_timestamp_missing():
    redis = AsyncMock()
    redis.geopos.return_value = [("77.4538", "28.6692")]
    redis.hget.return_value = None

    result = await rider_location.get_rider_location(redis, 2)

    assert result is None


@pytest.mark.asyncio
async def test_get_rider_location_expired(monkeypatch):
    redis = AsyncMock()
    redis.geopos.return_value = [("77.4538", "28.6692")]
    redis.hget.return_value = "800"

    monkeypatch.setattr(rider_location.time, "time", lambda: 1000)

    result = await rider_location.get_rider_location(redis, 2)

    assert result is None


@pytest.mark.asyncio
async def test_get_rider_location_success(monkeypatch):
    redis = AsyncMock()
    redis.geopos.return_value = [("77.4538", "28.6692")]
    redis.hget.return_value = "990"

    monkeypatch.setattr(rider_location.time, "time", lambda: 1000)

    result = await rider_location.get_rider_location(redis, 2)

    assert result == {
        "rider_id": 2,
        "latitude": 28.6692,
        "longitude": 77.4538,
    }


@pytest.mark.asyncio
async def test_find_nearby_riders_empty():
    redis = AsyncMock()
    redis.geosearch.return_value = []

    result = await rider_location.find_nearby_riders(
        redis,
        latitude=28.6692,
        longitude=77.4538,
    )

    assert result == []


@pytest.mark.asyncio
async def test_find_nearby_riders_filters_missing_timestamp(monkeypatch):
    redis = AsyncMock()
    redis.geosearch.return_value = [("2", "0.5")]
    redis.hget.return_value = None

    monkeypatch.setattr(rider_location.time, "time", lambda: 1000)

    result = await rider_location.find_nearby_riders(
        redis,
        latitude=28.6692,
        longitude=77.4538,
    )

    assert result == []


@pytest.mark.asyncio
async def test_find_nearby_riders_filters_expired_location(monkeypatch):
    redis = AsyncMock()
    redis.geosearch.return_value = [("2", "0.5")]
    redis.hmget.return_value = ["800"]

    monkeypatch.setattr(rider_location.time, "time", lambda: 1000)

    result = await rider_location.find_nearby_riders(
        redis,
        latitude=28.6692,
        longitude=77.4538,
    )

    assert result == []


@pytest.mark.asyncio
async def test_find_nearby_riders_success(monkeypatch):
    redis = AsyncMock()
    redis.geosearch.return_value = [("2", "0.5")]
    redis.hmget.return_value = ["990"]

    monkeypatch.setattr(rider_location.time, "time", lambda: 1000)

    result = await rider_location.find_nearby_riders(
        redis,
        latitude=28.6692,
        longitude=77.4538,
    )

    assert result == [
        {
            "rider_id": 2,
            "distance_km": 0.5,
        }
    ]

