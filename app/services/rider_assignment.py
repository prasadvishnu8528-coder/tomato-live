
from redis.asyncio import Redis
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import OrderStatus, RiderStatus
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.services.rider_location import find_nearby_riders


async def assign_nearest_rider(
    session: AsyncSession,
    redis: Redis,
    order_id: int,
) -> int | None:
    try:
        result = await session.execute(
            select(Order, Restaurant)
            .join(Restaurant, Restaurant.id == Order.restaurant_id)
            .where(Order.id == order_id)
            .with_for_update(of=Order)
        )

        row = result.one_or_none()

        if row is None:
            await session.rollback()
            return None

        order, restaurant = row

        if order.rider_id is not None:
            rider_id = order.rider_id
            await session.rollback()
            return rider_id

        if order.status != OrderStatus.PLACED:
            await session.rollback()
            return None

        nearby = await find_nearby_riders(
            redis=redis,
            latitude=restaurant.latitude,
            longitude=restaurant.longitude,
            radius_km=5,
        )

        if not nearby:
            await session.rollback()
            return None

        rider_ids = [item["rider_id"] for item in nearby]

        distance_order = case(
            {rider_id: index for index, rider_id in enumerate(rider_ids)},
            value=Rider.id,
        )

        rider_result = await session.execute(
            select(Rider)
            .where(
                Rider.id.in_(rider_ids),
                Rider.status == RiderStatus.AVAILABLE,
                Rider.active_orders < Rider.capacity,
            )
            .order_by(distance_order)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        rider = rider_result.scalars().first()

        if rider is None:
            await session.rollback()
            return None

        rider.active_orders += 1
        order.rider_id = rider.id

        await session.commit()

        return rider.id

    except Exception:
        await session.rollback()
        raise
