from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.models.enums import Role
from app.schemas.restaurant import RestaurantCreate, RestaurantResponse
from app.services.restaurant_service import create_restaurant

router = APIRouter(tags=["restaurants"])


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
        from app.core.errors import AppError

        raise AppError(
            403, "FORBIDDEN", "Only restaurant owners can create restaurants"
        )

    return await create_restaurant(
        session=session,
        payload=payload,
        owner=current_user,
    )
