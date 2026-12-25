
import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.redis import create_redis

from app.models.enums import OrderStatus, RiderStatus
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.services.rider_location import find_nearby_riders


async def main():
    settings = get_settings()

    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    redis = create_redis(settings.redis_url)

    try:
        async with session_factory() as session:

            order_result = await session.execute(
                select(Order, Restaurant)
                .join(Restaurant, Restaurant.id == Order.restaurant_id)
                .where(Order.id == 7)
            )

            row = order_result.one_or_none()

            if row is None:
                print("ERROR: Order #7 not found")
                return

            order, restaurant = row

            print("\n--- ORDER ---")
            print("Order ID:", order.id)
            print("Status:", order.status)
            print("Current rider ID:", order.rider_id)
            print("Restaurant:", restaurant.name)
            print("Restaurant latitude:", restaurant.latitude)
            print("Restaurant longitude:", restaurant.longitude)

            print("\n--- REDIS NEARBY RIDERS ---")

            nearby = await find_nearby_riders(
                redis=redis,
                latitude=restaurant.latitude,
                longitude=restaurant.longitude,
                radius_km=5,
            )

            print("Nearby riders:", nearby)

            rider_result = await session.execute(
                select(Rider).order_by(Rider.id)
            )

            riders = rider_result.scalars().all()

            print("\n--- DATABASE RIDERS ---")

            for rider in riders:
                print({
                    "id": rider.id,
                    "user_id": rider.user_id,
                    "status": rider.status,
                    "capacity": rider.capacity,
                    "active_orders": rider.active_orders,
                })

            print("\n--- ELIGIBLE RIDERS ---")

            nearby_ids = [item["rider_id"] for item in nearby]

            if nearby_ids:
                eligible_result = await session.execute(
                    select(Rider).where(
                        Rider.id.in_(nearby_ids),
                        Rider.status == RiderStatus.AVAILABLE,
                        Rider.active_orders < Rider.capacity,
                    )
                )

                eligible = eligible_result.scalars().all()

                print("Eligible riders:", [r.id for r in eligible])
            else:
                print("Eligible riders: None")

            print("\n--- FINAL CHECK ---")
            print("Order status is PLACED:", order.status == OrderStatus.PLACED)

    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

import asyncio

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.redis import create_redis
from app.services.rider_assignment import assign_nearest_rider


async def main():
    settings = get_settings()

    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    redis = create_redis(settings.redis_url)

    try:
        async with session_factory() as session:
            rider_id = await assign_nearest_rider(
                session,
                redis,
                7,
            )

            print("Assigned Rider ID:", rider_id)

    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())