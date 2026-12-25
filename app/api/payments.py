
from typing import Annotated

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.core.redis import get_redis
from app.models.enums import Role
from app.schemas.payment import (
    PaymentInitiateRequest,
    PaymentResponse,
    PaymentSimulationRequest,
)
from app.services.payment_service import (
    initiate_mock_payment,
    simulate_mock_payment,
)

router = APIRouter(tags=["payments"])


@router.post("/payments/initiate", response_model=PaymentResponse)
async def payment_initiation(
    payload: PaymentInitiateRequest,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only customers can initiate payment",
        )

    return await initiate_mock_payment(
        session=session,
        order_id=payload.order_id,
        customer=current_user,
    )


@router.post(
    "/payments/{payment_id}/simulate",
    response_model=PaymentResponse,
)
async def payment_simulation(
    payment_id: int,
    payload: PaymentSimulationRequest,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    if current_user.role != Role.CUSTOMER:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only customers can simulate payment",
        )

    return await simulate_mock_payment(
        session=session,
        redis=redis,
        payment_id=payment_id,
        outcome=payload.outcome,
        customer=current_user,
    )
