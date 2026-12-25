from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.menu_item import MenuItem
from app.models.restaurant import Restaurant
from app.models.user import User


async def create_menu_item(
    session: AsyncSession,
    payload,
    owner: User,
) -> MenuItem:

    result = await session.execute(
        select(Restaurant).where(
            Restaurant.id == payload.restaurant_id
        )
    )

    restaurant = result.scalar_one_or_none()

    if restaurant is None:
        raise AppError(
            404,
            "RESTAURANT_NOT_FOUND",
            "Restaurant not found",
        )

    if owner.role.value != "admin" and restaurant.owner_id != owner.id:
        raise AppError(
            403,
            "FORBIDDEN",
            "You can only manage your own restaurant menu",
        )

    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name=payload.name,
        description=payload.description,
        price_paise=payload.price_paise,
    )

    session.add(menu_item)
    await session.commit()
    await session.refresh(menu_item)

    return menu_item


async def get_restaurant_menu(
    session: AsyncSession,
    restaurant_id: int,
) -> list[MenuItem]:

    result = await session.execute(
        select(MenuItem)
        .where(
            MenuItem.restaurant_id == restaurant_id,
            MenuItem.is_available.is_(True),
        )
        .order_by(MenuItem.id)
    )

    return list(result.scalars().all())