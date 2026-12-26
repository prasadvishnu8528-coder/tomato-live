import secrets
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.redis import get_redis
from app.core.security import create_access_token, hash_password
from app.models.enums import RiderStatus, Role
from app.models.restaurant import Restaurant
from app.models.rider import Rider
from app.models.user import User
from app.services.rider_location import update_rider_location

router = APIRouter(prefix="/eval", tags=["evaluation"])


class NearLocation(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class EvalActorsRequest(BaseModel):
    riders: int = Field(ge=0, le=100)
    restaurants: int = Field(ge=0, le=100)
    customers: int = Field(ge=0, le=100)
    near: NearLocation
    rider_capacity: int = Field(default=2, ge=1, le=20)


@router.post("/actors")
async def create_eval_actors(
    data: EvalActorsRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_redis)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    if not settings.eval_hook_enabled:
        raise HTTPException(status_code=404, detail="Not found")

    created_riders = []
    created_restaurants = []
    created_customers = []

    try:
        for index in range(data.riders):
            user = User(
                email=f"eval.rider.{uuid4().hex}@tomato.local",
                full_name=f"Evaluation Rider {index + 1}",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role=Role.RIDER,
            )
            session.add(user)
            await session.flush()

            rider = Rider(
                user_id=user.id,
                status=RiderStatus.AVAILABLE,
                capacity=data.rider_capacity,
                active_orders=0,
            )
            session.add(rider)
            await session.flush()

            created_riders.append({
                "id": rider.id,
                "token": create_access_token(user.id, settings),
                "capacity": rider.capacity,
            })

        for index in range(data.restaurants):
            user = User(
                email=f"eval.restaurant.{uuid4().hex}@tomato.local",
                full_name=f"Evaluation Restaurant Owner {index + 1}",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role=Role.RESTAURANT,
            )
            session.add(user)
            await session.flush()

            restaurant = Restaurant(
                owner_id=user.id,
                name=f"Evaluation Restaurant {index + 1}",
                address="Evaluation Test Location",
                latitude=data.near.lat,
                longitude=data.near.lng,
            )
            session.add(restaurant)
            await session.flush()

            created_restaurants.append({
                "id": restaurant.id,
                "token": create_access_token(user.id, settings),
            })

        for index in range(data.customers):
            user = User(
                email=f"eval.customer.{uuid4().hex}@tomato.local",
                full_name=f"Evaluation Customer {index + 1}",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role=Role.CUSTOMER,
            )
            session.add(user)
            await session.flush()

            created_customers.append({
                "id": user.id,
                "token": create_access_token(user.id, settings),
            })

        await session.commit()

        for rider in created_riders:
            await update_rider_location(
                redis,
                rider["id"],
                data.near.lat,
                data.near.lng,
            )

        return {
            "riders": created_riders,
            "restaurants": created_restaurants,
            "customers": created_customers,
        }

    except Exception:
        await session.rollback()
        raise