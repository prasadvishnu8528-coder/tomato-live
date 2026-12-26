
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.models.enums import Role
from app.models.order import Order

router = APIRouter(tags=["support"])


class SupportRequest(BaseModel):
    order_id: int = Field(gt=0)
    question: str = Field(min_length=3, max_length=500)


@router.post("/support/ask")
async def ask_support(
    payload: SupportRequest,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(403, "FORBIDDEN", "Only customers can use order support")

    result = await session.execute(
        select(Order).where(
            Order.id == payload.order_id,
            Order.customer_id == current_user.id,
        )
    )
    order = result.scalar_one_or_none()

    if order is None:
        raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

    status = order.status.value
    age_minutes = max(
        0,
        int((datetime.now(UTC) - order.created_at).total_seconds() // 60),
    )

    if status == "delivered":
        answer = "Your order has been delivered."
        delay_reason = None
    elif status == "cancelled":
        answer = "Your order has been cancelled."
        delay_reason = "order_cancelled"
    elif order.rider_id is None:
        answer = (
            f"Your order is currently {status}. "
            "A delivery rider has not been assigned yet."
        )
        delay_reason = "rider_not_assigned"
    elif status in {"pending_payment", "placed"}:
        answer = (
            f"Your order is {status}. "
            "The restaurant or payment process is still being handled."
        )
        delay_reason = "order_processing"
    elif status in {"accepted", "preparing"}:
        answer = (
            f"Your order is {status}. "
            "The restaurant is preparing your order."
        )
        delay_reason = "restaurant_preparation"
    elif status == "ready":
        answer = "Your order is ready and waiting for pickup."
        delay_reason = "awaiting_pickup"
    elif status == "picked_up":
        answer = (
            "Your order has been picked up by the rider "
            "and is on its way."
        )
        delay_reason = None
    else:
        answer = f"Your order status is {status}."
        delay_reason = None

    return {
        "order_id": order.id,
        "status": status,
        "order_age_minutes": age_minutes,
        "answer": answer,
        "delay_reason": delay_reason,
        "eta_minutes": None,
        "eta_note": "A reliable ETA is not currently available.",
    }

