from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.models.enums import Role
from app.models.restaurant import Restaurant
from app.schemas.restaurant import RestaurantCreate, RestaurantResponse
from app.services.restaurant_service import create_restaurant

router = APIRouter(tags=["restaurants"])


@router.get(
    "/restaurants",
    response_model=list[RestaurantResponse],
)
async def get_restaurants(
    session: Annotated[AsyncSession, Depends(get_session)],
):
    result = await session.execute(
        select(Restaurant)
        .where(Restaurant.is_open.is_(True))
        .order_by(Restaurant.id)
    )
    return list(result.scalars().all())


@router.post(
    "/restaurants",
    response_model=RestaurantResponse,
    status_code=201,
)
async def register_restaurant(
    payload: RestaurantCreate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role not in {Role.RESTAURANT, Role.ADMIN}:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only restaurant owners can create restaurants",
        )

    return await create_restaurant(
        session=session,
        payload=payload,
        owner=current_user,
    )