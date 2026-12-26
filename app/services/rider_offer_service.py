
import logging
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import (
    OfferStatus,
    OrderStatus,
    RiderStatus,
    Role,
)
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.models.rider_offer import RiderOffer
from app.models.user import User
from app.schemas.rider import RiderPendingOfferResponse
from app.services.notification_service import publish_rider_notification
from app.services.rider_location import find_nearby_riders

logger = logging.getLogger(__name__)

OFFER_TTL_SECONDS = 30
RIDER_ASSIGNABLE_ORDER_STATUSES = {
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
}

async def create_next_rider_offer(
    session: AsyncSession,
    redis: Redis,
    order_id: int,
) -> RiderOffer | None:
    """Create one time-limited offer for the nearest eligible rider."""

    try:
        result = await session.execute(
            select(Order, Restaurant)
            .join(Restaurant, Restaurant.id == Order.restaurant_id)
            .where(Order.id == order_id)
            .with_for_update(of=Order)
        )
        row = result.one_or_none()

        if row is None:
            await session.rollback()
            return None

        order, restaurant = row

        if order.status not in RIDER_ASSIGNABLE_ORDER_STATUSES or order.rider_id is not None:
            await session.rollback()
            return None

        now = datetime.now(UTC)

        # Expire old pending offers.
        pending_result = await session.execute(
            select(RiderOffer)
            .where(
                RiderOffer.order_id == order_id,
                RiderOffer.status == OfferStatus.PENDING,
            )
            .with_for_update()
        )

        pending_offers = pending_result.scalars().all()

        for pending_offer in pending_offers:
            expires_at = pending_offer.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)

            if expires_at > now:
                await session.rollback()
                return None

            pending_offer.status = OfferStatus.EXPIRED

        # Never offer the same order to the same rider twice.
        attempted_result = await session.execute(
            select(RiderOffer.rider_id).where(
                RiderOffer.order_id == order_id
            )
        )
        attempted_ids = set(attempted_result.scalars().all())

        nearby = await find_nearby_riders(
            redis=redis,
            latitude=restaurant.latitude,
            longitude=restaurant.longitude,
            radius_km=5,
        )

        if not nearby:
            await session.commit()
            return None

        distance_order = case(
            {
                item["rider_id"]: index
                for index, item in enumerate(nearby)
            },
            value=Rider.id,
        )

        rider_result = await session.execute(
            select(Rider)
            .where(
                Rider.id.in_([item["rider_id"] for item in nearby]),
                Rider.id.notin_(attempted_ids) if attempted_ids else True,
                Rider.status == RiderStatus.AVAILABLE,
                Rider.active_orders < Rider.capacity,
            )
            .order_by(distance_order)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        rider = rider_result.scalars().first()

        if rider is None:
            await session.commit()
            return None

        offer = RiderOffer(
            order_id=order.id,
            rider_id=rider.id,
            status=OfferStatus.PENDING,
            expires_at=now + timedelta(seconds=OFFER_TTL_SECONDS),
        )

        session.add(offer)
        await session.commit()
        await session.refresh(offer)

        # Notify rider only after the offer is committed. A failed push must
        # not undo it: the rider can still poll /offers/pending.
        try:
            await publish_rider_notification(
                redis,
                rider.id,
                {
                    "type": "new_offer",
                    "offer_id": offer.id,
                    "order_id": order.id,
                    "expires_at": offer.expires_at.isoformat(),
                    "expires_in_seconds": OFFER_TTL_SECONDS,
                    "total_amount_paise": order.total_amount_paise,
                    "delivery_address": order.delivery_address,
                    "restaurant_name": restaurant.name,
                },
            )
        except Exception:
            logger.exception("Could not publish offer %s", offer.id)

        return offer

    except Exception:
        await session.rollback()
        raise


async def accept_rider_offer(
    session: AsyncSession,
    offer_id: int,
    actor: User,
) -> RiderOffer:
    """Accept an offer and reserve rider capacity exactly once."""

    try:
        lookup = await session.execute(
            select(RiderOffer.order_id).where(
                RiderOffer.id == offer_id
            )
        )
        order_id = lookup.scalar_one_or_none()

        if order_id is None:
            raise AppError(404, "OFFER_NOT_FOUND", "Rider offer not found")

        order_result = await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = order_result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        offer_result = await session.execute(
            select(RiderOffer)
            .where(RiderOffer.id == offer_id)
            .with_for_update()
        )
        offer = offer_result.scalar_one_or_none()

        if offer is None:
            raise AppError(404, "OFFER_NOT_FOUND", "Rider offer not found")

        rider_result = await session.execute(
            select(Rider).where(Rider.id == offer.rider_id)
        )
        rider = rider_result.scalar_one_or_none()

        if rider is None or rider.user_id != actor.id or actor.role != Role.RIDER:
            raise AppError(403, "FORBIDDEN", "This offer is not assigned to you")

        if offer.status != OfferStatus.PENDING:
            raise AppError(409, "OFFER_NOT_PENDING", "This offer is no longer pending")

        now = datetime.now(UTC)
        expires_at = offer.expires_at

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)

        if expires_at <= now:
            offer.status = OfferStatus.EXPIRED
            await session.commit()
            raise AppError(409, "OFFER_EXPIRED", "This rider offer has expired")

        if order.status not in RIDER_ASSIGNABLE_ORDER_STATUSES or order.rider_id is not None:
            offer.status = OfferStatus.EXPIRED
            await session.commit()
            raise AppError(
                409,
                "ORDER_UNAVAILABLE",
                "This order is no longer available",
            )

        rider_result = await session.execute(
            select(Rider)
            .where(Rider.id == rider.id)
            .with_for_update()
            # The rider was already read above without a lock. Without this,
            # SQLAlchemy keeps those stale values and can overbook the rider.
            .execution_options(populate_existing=True)
        )
        rider = rider_result.scalar_one_or_none()

        if (
            rider is None
            or rider.status != RiderStatus.AVAILABLE
            or rider.active_orders >= rider.capacity
        ):
            offer.status = OfferStatus.EXPIRED
            await session.commit()
            raise AppError(
                409,
                "RIDER_UNAVAILABLE",
                "Rider is no longer available",
            )

        rider.active_orders += 1
        order.rider_id = rider.id
        offer.status = OfferStatus.ACCEPTED

        # Invalidate all other pending offers for this order.
        other_result = await session.execute(
            select(RiderOffer)
            .where(
                RiderOffer.order_id == order.id,
                RiderOffer.id != offer.id,
                RiderOffer.status == OfferStatus.PENDING,
            )
            .with_for_update()
        )

        for other_offer in other_result.scalars().all():
            other_offer.status = OfferStatus.EXPIRED

        await session.commit()
        await session.refresh(offer)

        return offer

    except Exception:
        await session.rollback()
        raise


async def reject_rider_offer(
    session: AsyncSession,
    offer_id: int,
    actor: User,
) -> RiderOffer:
    """Reject a pending offer belonging to the authenticated rider."""

    try:
        lookup = await session.execute(
            select(RiderOffer.order_id).where(
                RiderOffer.id == offer_id
            )
        )
        order_id = lookup.scalar_one_or_none()

        if order_id is None:
            raise AppError(404, "OFFER_NOT_FOUND", "Rider offer not found")

        order_result = await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = order_result.scalar_one_or_none()

        if order is None:
            raise AppError(404, "ORDER_NOT_FOUND", "Order not found")

        offer_result = await session.execute(
            select(RiderOffer)
            .where(RiderOffer.id == offer_id)
            .with_for_update()
        )
        offer = offer_result.scalar_one_or_none()

        if offer is None:
            raise AppError(404, "OFFER_NOT_FOUND", "Rider offer not found")

        rider_result = await session.execute(
            select(Rider).where(Rider.id == offer.rider_id)
        )
        rider = rider_result.scalar_one_or_none()

        if rider is None or rider.user_id != actor.id or actor.role != Role.RIDER:
            raise AppError(403, "FORBIDDEN", "This offer is not assigned to you")

        if offer.status != OfferStatus.PENDING:
            raise AppError(409, "OFFER_NOT_PENDING", "This offer is no longer pending")

        offer.status = OfferStatus.REJECTED

        await session.commit()
        await session.refresh(offer)

        return offer

    except Exception:
        await session.rollback()
        raise


async def get_pending_rider_offers(
    session: AsyncSession,
    rider_id: int,
) -> list[RiderPendingOfferResponse]:
    """Return unexpired pending offers assigned to this rider."""

    now = datetime.now(UTC)

    result = await session.execute(
        select(RiderOffer, Order, Restaurant)
        .join(Order, Order.id == RiderOffer.order_id)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(
            RiderOffer.rider_id == rider_id,
            RiderOffer.status == OfferStatus.PENDING,
            RiderOffer.expires_at > now,
            Order.status.in_(RIDER_ASSIGNABLE_ORDER_STATUSES),
            Order.rider_id.is_(None),
        )
        .order_by(RiderOffer.expires_at.asc())
    )

    rows = result.all()

    return [
        {
            "offer_id": offer.id,
            "order_id": order.id,
            "expires_at": offer.expires_at,
            "total_amount_paise": order.total_amount_paise,
            "delivery_address": order.delivery_address,
            "delivery_latitude": order.delivery_latitude,
            "delivery_longitude": order.delivery_longitude,
            "restaurant_name": restaurant.name,
            "restaurant_address": restaurant.address,
        }
        for offer, order, restaurant in rows
    ]
