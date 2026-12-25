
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
