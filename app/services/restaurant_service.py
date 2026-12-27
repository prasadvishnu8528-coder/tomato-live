from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.restaurant import Restaurant
from app.models.user import User


async def create_restaurant(
    session: AsyncSession,
    payload,
    owner: User,
) -> Restaurant:
    restaurant = Restaurant(
        owner_id=owner.id,
        name=payload.name,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )

    session.add(restaurant)
    await session.commit()
    await session.refresh(restaurant)

    return restaurant


async def list_restaurants(
    session: AsyncSession,
) -> list[Restaurant]:
    result = await session.execute(
        select(Restaurant)
        .where(Restaurant.is_open.is_(True))
        .order_by(Restaurant.id)
    )
    return list(result.scalars().all())