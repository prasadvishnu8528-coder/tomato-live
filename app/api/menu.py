from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.models.enums import Role
from app.schemas.menu import MenuItemCreate, MenuItemResponse
from app.services.menu_service import (
    create_menu_item,
    get_restaurant_menu,
)

router = APIRouter(tags=["menu"])


@router.post(
    "/menu",
    response_model=MenuItemResponse,
    status_code=201,
)
async def add_menu_item(
    payload: MenuItemCreate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if current_user.role not in {Role.RESTAURANT, Role.ADMIN}:
        raise AppError(
            403,
            "FORBIDDEN",
            "Only restaurant owners can add menu items",
        )

    return await create_menu_item(
        session=session,
        payload=payload,
        owner=current_user,
    )


@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=list[MenuItemResponse],
)
async def restaurant_menu(
    restaurant_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    return await get_restaurant_menu(
        session=session,
        restaurant_id=restaurant_id,
    )
