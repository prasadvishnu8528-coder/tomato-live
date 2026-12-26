from typing import Annotated

import jwt
from fastapi import (
    APIRouter,
    Depends,
    WebSocket,
    WebSocketDisconnect,
)
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.redis import get_redis
from app.core.security import decode_access_token
from app.models.enums import RiderStatus, Role
from app.models.rider import Rider
from app.repositories.user_repository import get_user_by_id
from app.schemas.rider import RiderPendingOfferResponse, RiderResponse
from app.schemas.rider_location import (
    RiderLocationUpdate,
    RiderLocationUpdateResponse,
)
from app.services.notification_service import rider_notification_manager
from app.services.rider_location import (
    update_rider_location,
)
from app.services.rider_offer_service import (
    accept_rider_offer,
    get_pending_rider_offers,
    reject_rider_offer,
)

router = APIRouter(prefix="/riders", tags=["riders"])

@router.websocket("/ws")
async def rider_notifications_websocket(
    websocket: WebSocket,
    token: str | None = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
):
    if not token:
        await websocket.accept()
        await websocket.close(code=4401)
        return

    try:
        user_id = decode_access_token(token, settings)
    except jwt.InvalidTokenError:
        await websocket.accept()
        await websocket.close(code=4401)
        return

    async with websocket.app.state.session_factory() as session:
        user = await get_user_by_id(session, user_id)

        if user is None or not user.is_active or user.role != Role.RIDER:
            await websocket.accept()
            await websocket.close(code=4403)
            return

        result = await session.execute(
            select(Rider).where(Rider.user_id == user.id)
        )
        rider = result.scalar_one_or_none()

        if rider is None:
            await websocket.accept()
            await websocket.close(code=4403)
            return

        rider_id = rider.id

    await rider_notification_manager.connect(rider_id, websocket)

    try:
        await websocket.send_json({
            "type": "connected",
            "rider_id": rider_id,
        })

        while True:
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        pass
    finally:
        await rider_notification_manager.disconnect(rider_id, websocket)
@router.get(
    "/offers/pending",
    response_model=list[RiderPendingOfferResponse],
)
async def list_pending_offers(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can view offers")

    result = await session.execute(
        select(Rider).where(Rider.user_id == current_user.id)
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not registered")

    return await get_pending_rider_offers(session, rider.id)
@router.post("/register", response_model=RiderResponse, status_code=201)
async def register_rider(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can register")

    result = await session.execute(
        select(Rider).where(Rider.user_id == current_user.id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        raise AppError(409, "RIDER_EXISTS", "Rider already registered")

    rider = Rider(user_id=current_user.id)
    session.add(rider)

    try:
        await session.commit()
        await session.refresh(rider)
        return rider
    except Exception:
        await session.rollback()
        raise


@router.patch("/availability")
async def update_availability(
    is_available: bool,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can update availability")

    result = await session.execute(
        select(Rider).where(Rider.user_id == current_user.id)
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not registered")

    rider.status = RiderStatus.AVAILABLE if is_available else RiderStatus.OFFLINE

    await session.commit()
    await session.refresh(rider)

    return {
        "rider_id": rider.id,
        "status": rider.status,
    }


@router.put("/location", response_model=RiderLocationUpdateResponse)
async def update_location(
    data: RiderLocationUpdate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can update location")

    result = await session.execute(
        select(Rider).where(Rider.user_id == current_user.id)
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not registered")

    if rider.status != RiderStatus.AVAILABLE:
        raise AppError(403, "RIDER_OFFLINE", "Rider must be available")

    return await update_rider_location(
        redis,
        rider.id,
        data.latitude,
        data.longitude,
    )


@router.post("/offers/{offer_id}/accept")
async def accept_offer(
    offer_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    offer = await accept_rider_offer(
        session=session,
        offer_id=offer_id,
        actor=current_user,
    )

    return {
        "offer_id": offer.id,
        "order_id": offer.order_id,
        "rider_id": offer.rider_id,
        "status": offer.status,
    }


@router.post("/offers/{offer_id}/reject")
async def reject_offer(
    offer_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    offer = await reject_rider_offer(
        session=session,
        offer_id=offer_id,
        actor=current_user,
    )

    return {
        "offer_id": offer.id,
        "order_id": offer.order_id,
        "rider_id": offer.rider_id,
        "status": offer.status,
    }
@router.get("/{rider_id}/offers")
async def evaluator_list_offers(
    rider_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can view offers")

    result = await session.execute(
        select(Rider).where(
            Rider.id == rider_id,
            Rider.user_id == current_user.id,
        )
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not found")

    offers = await get_pending_rider_offers(session, rider.id)

    return {
        "offers": [
            {
                "offer_id": offer["offer_id"],
                "order_id": offer["order_id"],
            }
            for offer in offers
        ]
    }


@router.post("/{rider_id}/offers/{offer_id}/accept")
async def evaluator_accept_offer(
    rider_id: int,
    offer_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can accept offers")

    result = await session.execute(
        select(Rider).where(
            Rider.id == rider_id,
            Rider.user_id == current_user.id,
        )
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not found")

    from app.models import RiderOffer

    offer_result = await session.execute(
        select(RiderOffer).where(
            RiderOffer.id == offer_id,
            RiderOffer.rider_id == rider.id,
        )
    )
    if offer_result.scalar_one_or_none() is None:
        raise AppError(404, "OFFER_NOT_FOUND", "Offer not found")

    offer = await accept_rider_offer(
        session=session,
        offer_id=offer_id,
        actor=current_user,
    )

    return {
        "offer_id": offer.id,
        "order_id": offer.order_id,
        "rider_id": offer.rider_id,
        "status": offer.status,
    }


@router.post("/{rider_id}/location")
async def evaluator_update_location(
    rider_id: int,
    data: RiderLocationUpdate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    if current_user.role != Role.RIDER:
        raise AppError(403, "FORBIDDEN", "Only riders can update location")

    result = await session.execute(
        select(Rider).where(
            Rider.id == rider_id,
            Rider.user_id == current_user.id,
        )
    )
    rider = result.scalar_one_or_none()

    if rider is None:
        raise AppError(404, "RIDER_NOT_FOUND", "Rider not found")

    if rider.status != RiderStatus.AVAILABLE:
        raise AppError(403, "RIDER_OFFLINE", "Rider must be available")

    return await update_rider_location(
        redis,
        rider.id,
        data.latitude,
        data.longitude,
    )