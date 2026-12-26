from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError, ErrorResponse
from app.core.redis import get_redis
from app.models.enums import OrderStatus, Role
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.order import (
    OrderCreate,
    OrderCreateResponse,
    OrderDetailResponse,
    OrderStatusResponse,
    OrderStatusUpdate,
)
from app.schemas.rider_location import RiderLocationResponse
from app.services.order_service import change_order_status, create_order
from app.services.rider_location import get_rider_location

router = APIRouter(tags=["orders"])

@router.post(
    "/orders/{order_id}/status",
    response_model=OrderStatusResponse,
    responses={
        401: {"model": ErrorResponse},
    },
)
@router.patch(
    "/orders/{order_id}/status",
    response_model=OrderStatusResponse,
    responses={
        401: {"model": ErrorResponse},
    },
)
async def update_order_status(
    order_id: Annotated[int, Path(gt=0)],
    payload: OrderStatusUpdate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict:
    order: Order = await change_order_status(
        session=session,
        order_id=order_id,
        new_status=payload.status,
        actor=current_user,
    )

    return {
        "id": order.id,
        "status": order.status,
        "total": order.total_amount_paise,
    }


@router.post(
    "/orders",
    response_model=OrderCreateResponse,
    status_code=201,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def place_order(
    payload: OrderCreate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    idempotency_key: Annotated[
        str | None,
        Header(
            alias="Idempotency-Key",
            min_length=8,
            max_length=128,
        ),
    ] = None,
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only customers can place orders",
        )

    return await create_order(
        session=session,
        payload=payload,
        customer=current_user,
        idempotency_key=idempotency_key,
    )


@router.get(
    "/orders/{order_id}",
    response_model=OrderDetailResponse,
)
async def get_order_details(
    order_id: Annotated[int, Path(gt=0)],
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only customers can view order details",
        )

    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.customer_id == current_user.id,
        )
    )
    order = result.scalar_one_or_none()

    if order is None:
        raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

    items_result = await session.execute(
        select(OrderItem).where(OrderItem.order_id == order.id)
    )
    items = items_result.scalars().all()

    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "status": order.status,
        "total_amount_paise": order.total_amount_paise,
        "delivery_address": order.delivery_address,
        "items": [
            {
                "id": item.id,
                "menu_item_id": item.menu_item_id,
                "item_name": item.item_name,
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
            }
            for item in items
        ],
    }

@router.get(
    "/orders/{order_id}/track",
    response_model=RiderLocationResponse,
)
@router.get(
    "/orders/{order_id}/tracking",
    response_model=RiderLocationResponse,
)
async def track_order_rider(
    order_id: Annotated[int, Path(gt=0)],
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only customers can track orders",
        )

    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.customer_id == current_user.id,
        )
    )
    order = result.scalar_one_or_none()

    if order is None:
        raise AppError(
            404,
            "ORDER_NOT_FOUND",
            "Order not found",
        )

    if order.status in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}:
        # The rider may now be on someone else's delivery.
        raise AppError(409, "TRACKING_ENDED", "Tracking has ended for this order")

    if order.rider_id is None:
        raise AppError(
            404,
            "RIDER_NOT_ASSIGNED",
            "No rider assigned to this order yet",
        )

    location = await get_rider_location(redis, order.rider_id)

    if location is None:
        raise AppError(
            404,
            "LOCATION_NOT_FOUND",
            "Rider location not available",
        )

    return location
