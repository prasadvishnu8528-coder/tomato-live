
import logging
import secrets

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.enums import OrderStatus, PaymentStatus
from app.models.order import Order
from app.models.payment import Payment
from app.models.user import User
from app.services.rider_assignment import assign_nearest_rider


logger = logging.getLogger(__name__)


def check_mock_payment_allowed() -> None:
    settings = get_settings()

    if not settings.mock_payment_enabled:
        raise AppError(
            403,
            "MOCK_PAYMENT_DISABLED",
            "Mock payments are disabled",
        )

    if settings.environment == "production":
        raise AppError(
            403,
            "MOCK_PAYMENT_NOT_ALLOWED",
            "Mock payments are not allowed in production",
        )


async def initiate_mock_payment(
    session: AsyncSession,
    order_id: int,
    customer: User,
) -> Payment:
    try:
        check_mock_payment_allowed()

        result = await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        if order.customer_id != customer.id:
            raise AppError(403, "FORBIDDEN", "This is not your order")

        if order.status != OrderStatus.PENDING_PAYMENT:
            raise AppError(
                409,
                "INVALID_ORDER_STATUS",
                "Order is not awaiting payment",
            )

        existing_result = await session.execute(
            select(Payment).where(
                Payment.order_id == order.id,
                Payment.status == PaymentStatus.PENDING,
                Payment.provider == "mock",
            )
        )
        existing_payment = existing_result.scalar_one_or_none()

        if existing_payment is not None:
            return existing_payment

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id=f"mock_{secrets.token_urlsafe(24)}",
            amount_paise=order.total_amount_paise,
            status=PaymentStatus.PENDING,
        )

        session.add(payment)
        await session.commit()
        await session.refresh(payment)

        return payment

    except Exception:
        await session.rollback()
        raise


async def simulate_mock_payment(
    session: AsyncSession,
    redis: Redis,
    payment_id: int,
    outcome: str,
    customer: User,
) -> Payment:
    try:
        check_mock_payment_allowed()

        if outcome not in ("succeeded", "failed"):
            raise AppError(
                422,
                "INVALID_PAYMENT_OUTCOME",
                "Payment outcome must be succeeded or failed",
            )

        result = await session.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update()
        )
        payment = result.scalar_one_or_none()

        if payment is None:
            raise AppError(404, "PAYMENT_NOT_FOUND", "Payment not found")

        order_result = await session.execute(
            select(Order)
            .where(Order.id == payment.order_id)
            .with_for_update()
        )
        order = order_result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        if order.customer_id != customer.id:
            raise AppError(403, "FORBIDDEN", "This is not your order")

        if payment.provider != "mock":
            raise AppError(
                403,
                "INVALID_PAYMENT_PROVIDER",
                "Only mock payments can be simulated",
            )

        if payment.status != PaymentStatus.PENDING:
            raise AppError(
                409,
                "PAYMENT_ALREADY_PROCESSED",
                "This payment has already been processed",
            )

        if order.status != OrderStatus.PENDING_PAYMENT:
            raise AppError(
                409,
                "INVALID_ORDER_STATUS",
                "Order is not awaiting payment",
            )

        if outcome == "succeeded":
            payment.status = PaymentStatus.SUCCEEDED
            order.status = OrderStatus.PLACED
        else:
            payment.status = PaymentStatus.FAILED

        await session.commit()
        await session.refresh(payment)

    except Exception:
        await session.rollback()
        raise

    if outcome == "succeeded":
        order_id = payment.order_id

        try:
            await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )
        except Exception:
            logger.exception(
                "Rider assignment failed for order_id=%s",
                order_id,
            )

    # Rider assignment ke commit/rollback ke baad
    # payment object ko dobara database se refresh karo.
    await session.refresh(payment)

    return payment