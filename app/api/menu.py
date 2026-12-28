from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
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
MAX_PHOTO_BYTES = 5 * 1024 * 1024
ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


def require_restaurant_owner(current_user: CurrentUser) -> None:
    if current_user.role not in {Role.RESTAURANT, Role.ADMIN}:
        raise AppError(403, "FORBIDDEN", "Only restaurant owners can manage menu items")


async def get_owned_menu_item(
    item_id: int,
    current_user: CurrentUser,
    session: AsyncSession,
) -> MenuItem:
    query = (
        select(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .where(MenuItem.id == item_id)
    )
    if current_user.role != Role.ADMIN:
        query = query.where(Restaurant.owner_id == current_user.id)
    result = await session.execute(query)
    item = result.scalar_one_or_none()
    if item is None:
        raise AppError(404, "MENU_ITEM_NOT_FOUND", "Menu item not found")
    return item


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
    query = (
        select(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .order_by(MenuItem.restaurant_id, MenuItem.id)
    )
    if current_user.role != Role.ADMIN:
        query = query.where(Restaurant.owner_id == current_user.id)
    result = await session.execute(query)
    return list(result.scalars().all())


@router.patch("/menu/{item_id}", response_model=MenuItemResponse)
async def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    item = await get_owned_menu_item(item_id, current_user, session)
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
    item = await get_owned_menu_item(item_id, current_user, session)
    await session.delete(item)
    await session.commit()


@router.post("/menu/{item_id}/photo", response_model=MenuItemResponse)
async def upload_menu_photo(
    item_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    photo: Annotated[UploadFile, File()],
):
    require_restaurant_owner(current_user)
    item = await get_owned_menu_item(item_id, current_user, session)
    if photo.content_type not in ALLOWED_PHOTO_TYPES:
        raise AppError(415, "INVALID_PHOTO_TYPE", "Upload a JPG, PNG, or WebP image")
    data = await photo.read(MAX_PHOTO_BYTES + 1)
    if not data:
        raise AppError(400, "EMPTY_PHOTO", "The selected photo is empty")
    if len(data) > MAX_PHOTO_BYTES:
        raise AppError(413, "PHOTO_TOO_LARGE", "Menu photos must be 5 MB or smaller")
    item.photo_data = data
    item.photo_content_type = photo.content_type
    await session.commit()
    await session.refresh(item)
    return item


@router.delete("/menu/{item_id}/photo", response_model=MenuItemResponse)
async def delete_menu_photo(
    item_id: int,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    require_restaurant_owner(current_user)
    item = await get_owned_menu_item(item_id, current_user, session)
    item.photo_data = None
    item.photo_content_type = None
    await session.commit()
    await session.refresh(item)
    return item


@router.get("/menu/{item_id}/photo")
async def get_menu_photo(
    item_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    result = await session.execute(select(MenuItem).where(MenuItem.id == item_id))
    item = result.scalar_one_or_none()
    if item is None or not item.photo_data or not item.photo_content_type:
        raise AppError(404, "PHOTO_NOT_FOUND", "Menu photo not found")
    return Response(
        content=item.photo_data,
        media_type=item.photo_content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=list[MenuItemResponse])
async def restaurant_menu(
    restaurant_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    return await get_restaurant_menu(session=session, restaurant_id=restaurant_id)
