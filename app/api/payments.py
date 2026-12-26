import hashlib
import hmac
import json
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.redis import get_redis
from app.models.enums import OrderStatus, PaymentStatus, Role
from app.models.order import Order
from app.models.payment import Payment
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
@router.post("/payments/webhook")
async def payment_webhook(
    request: Request,
    signature: Annotated[str | None, Header(alias="X-Signature")] = None,
    session: Annotated[AsyncSession, Depends(get_session)] = None,
    redis: Annotated[Redis, Depends(get_redis)] = None,
):
    if not signature:
        raise AppError(401, "INVALID_SIGNATURE", "Missing webhook signature")

    raw_body = await request.body()

    try:
        parts = dict(
            item.split("=", 1) for item in signature.split(",")
        )
        timestamp = int(parts["t"])
        supplied_signature = parts["v1"]
    except (ValueError, KeyError):
        raise AppError(401, "INVALID_SIGNATURE", "Malformed webhook signature")

    if abs(int(time.time()) - timestamp) > 300:
        raise AppError(401, "EXPIRED_SIGNATURE", "Webhook timestamp expired")

    secret = get_settings().payment_webhook_secret.get_secret_value()
    signed_payload = str(timestamp).encode() + b"." + raw_body
    expected_signature = hmac.new(
        secret.encode(),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, supplied_signature):
        raise AppError(401, "INVALID_SIGNATURE", "Webhook signature verification failed")

    try:
        event = json.loads(raw_body)
        event_id = str(event["id"])
        event_type = event["type"]
        order_id = int(event["data"]["order_id"])
        amount = int(event["data"]["amount"])
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        raise AppError(422, "INVALID_WEBHOOK", "Invalid webhook payload")

    if not event_id or len(event_id) > 128 or amount <= 0:
        raise AppError(422, "INVALID_WEBHOOK", "Invalid event ID or amount")

    if event_type != "payment.succeeded":
        raise AppError(422, "UNSUPPORTED_EVENT", "Unsupported webhook event")

    event_key = f"payment:webhook:{event_id}"

    acquired = await redis.set(event_key, "processing", nx=True, ex=60)

    if not acquired:
        return {"received": True, "duplicate": True}

    try:
        order_result = await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = order_result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        payment_result = await session.execute(
            select(Payment)
            .where(
                Payment.order_id == order_id,
                Payment.provider == "mock",
            )
            .with_for_update()
        )
        payment = payment_result.scalar_one_or_none()

        if payment is None:
            raise AppError(404, "PAYMENT_NOT_FOUND", "Payment not found")

        if payment.amount_paise != amount:
            raise AppError(422, "AMOUNT_MISMATCH", "Payment amount does not match")

        if payment.status == PaymentStatus.SUCCEEDED:
            await redis.set(event_key, "done", ex=86400)
            return {"received": True, "duplicate": True}

        if payment.status != PaymentStatus.PENDING:
            raise AppError(409, "PAYMENT_ALREADY_PROCESSED", "Payment already processed")

        if order.status != OrderStatus.PENDING_PAYMENT:
            raise AppError(409, "INVALID_ORDER_STATUS", "Order is not awaiting payment")

        payment.status = PaymentStatus.SUCCEEDED
        order.status = OrderStatus.PLACED

        await session.commit()
        await redis.set(event_key, "done", ex=86400)

        return {"received": True, "duplicate": False}

    except Exception:
        await session.rollback()
        await redis.delete(event_key)
        raise