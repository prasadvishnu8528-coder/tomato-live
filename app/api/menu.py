from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser
from app.core.database import get_session
from app.core.errors import AppError
from app.models.enums import Role
from app.models.menu_item import MenuItem
from app.models.restaurant import Restaurant
from app.schemas.menu import MenuItemCreate, MenuItemResponse, MenuItemUpdate
from app.services.menu_service import create_menu_item, get_restaurant_menu

router = APIRouter(tags=["menu"])


def require_restaurant_owner(current_user: CurrentUser) -> None:
    if current_user.role not in {Role.RESTAURANT, Role.ADMIN}:
        raise AppError(403, "FORBIDDEN", "Only restaurant owners can manage menu items")


@router.post("/menu", response_model=MenuItemResponse, status_code=201)
async def add_menu_item(
    payload: MenuItemCreate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    return await create_menu_item(session=session, payload=payload, owner=current_user)


@router.get("/restaurants/owner/menu", response_model=list[MenuItemResponse])
async def get_owner_menu(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    result = await session.execute(
        select(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .where(Restaurant.owner_id == current_user.id)
        .order_by(MenuItem.restaurant_id, MenuItem.id)
    )
    return list(result.scalars().all())


@router.patch("/menu/{item_id}", response_model=MenuItemResponse)
async def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    result = await session.execute(
        select(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .where(MenuItem.id == item_id, Restaurant.owner_id == current_user.id)
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise AppError(404, "MENU_ITEM_NOT_FOUND", "Menu item not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await session.commit()
    await session.refresh(item)
    return item


@router.delete("/menu/{item_id}", status_code=204)
async def delete_menu_item(
    item_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    result = await session.execute(
        select(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .where(MenuItem.id == item_id, Restaurant.owner_id == current_user.id)
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise AppError(404, "MENU_ITEM_NOT_FOUND", "Menu item not found")
    await session.delete(item)
    await session.commit()


@router.get("/restaurants/{restaurant_id}/menu", response_model=list[MenuItemResponse])
async def restaurant_menu(
    restaurant_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    return await get_restaurant_menu(session=session, restaurant_id=restaurant_id)
