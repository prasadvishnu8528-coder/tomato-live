from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.models.enums import Role
from app.models.restaurant import Restaurant
from app.models.order import Order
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


@router.get("/restaurants/owner", response_model=list[RestaurantResponse])
async def get_owner_restaurants(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role not in {Role.RESTAURANT, Role.ADMIN}:
        raise AppError(403, "FORBIDDEN", "Only restaurant owners can view these restaurants")
    query = select(Restaurant).order_by(Restaurant.id)
    if current_user.role != Role.ADMIN:
        query = query.where(Restaurant.owner_id == current_user.id)
    result = await session.execute(query)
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


@router.get("/restaurants/owner/orders")
async def get_owner_orders(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RESTAURANT:
        raise AppError(403, "FORBIDDEN", "Only restaurant owners can view restaurant orders")

    result = await session.execute(
        select(Order, Restaurant.name)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(Restaurant.owner_id == current_user.id)
        .order_by(Order.id.desc())
    )
    return [
        {
            "id": order.id,
            "restaurant_id": order.restaurant_id,
            "restaurant_name": restaurant_name,
            "status": order.status,
            "total_amount_paise": order.total_amount_paise,
            "delivery_address": order.delivery_address,
        }
        for order, restaurant_name in result.all()
    ]
