import time

from redis.asyncio import Redis

RIDER_LOCATIONS_KEY = "riders:locations"
RIDER_LOCATION_TIMESTAMPS_KEY = "riders:location_updated_at"

LOCATION_MAX_AGE_SECONDS = 120


async def update_rider_location(
    redis: Redis,
    rider_id: int,
    latitude: float,
    longitude: float,
):
    await redis.geoadd(
        RIDER_LOCATIONS_KEY,
        (longitude, latitude, str(rider_id)),
    )

    await redis.hset(
        RIDER_LOCATION_TIMESTAMPS_KEY,
        str(rider_id),
        str(time.time()),
    )

    return {
        "rider_id": rider_id,
        "latitude": latitude,
        "longitude": longitude,
        "message": "Location updated successfully",
    }


async def get_rider_location(redis: Redis, rider_id: int):
    result = await redis.geopos(
        RIDER_LOCATIONS_KEY,
        str(rider_id),
    )

    if not result or result[0] is None:
        return None

    timestamp = await redis.hget(
        RIDER_LOCATION_TIMESTAMPS_KEY,
        str(rider_id),
    )

    if timestamp is None:
        return None

    if time.time() - float(timestamp) > LOCATION_MAX_AGE_SECONDS:
        return None

    longitude, latitude = result[0]

    return {
        "rider_id": rider_id,
        "latitude": float(latitude),
        "longitude": float(longitude),
    }


async def find_nearby_riders(
    redis: Redis,
    latitude: float,
    longitude: float,
    radius_km: float = 5,
):
    results = await redis.geosearch(
        RIDER_LOCATIONS_KEY,
        longitude=longitude,
        latitude=latitude,
        radius=radius_km,
        unit="km",
        sort="ASC",
        withdist=True,
    )

    if not results:
        return []

    rider_ids = [rider_id for rider_id, _ in results]

    timestamps = await redis.hmget(
        RIDER_LOCATION_TIMESTAMPS_KEY,
        rider_ids,
    )

    now = time.time()
    nearby_riders = []

    for (rider_id, distance), timestamp in zip(results, timestamps):
        if timestamp is None:
            continue

        try:
            updated_at = float(timestamp)
        except (TypeError, ValueError):
            continue

        if now - updated_at > LOCATION_MAX_AGE_SECONDS:
            continue

        nearby_riders.append(
            {
                "rider_id": int(rider_id),
                "distance_km": float(distance),
            }
        )

    return nearby_riders
