
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models import MenuItem, Restaurant, User
from app.models.enums import Role, OrderStatus

async def create_order_test_data(
    app: FastAPI,
    is_open: bool = True,
) -> tuple[int, int, int]:
    async with app.state.session_factory() as session:
        customer = User(
            email="order_customer@example.com",
            full_name="Order Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )

        owner = User(
            email="order_owner@example.com",
            full_name="Order Owner",
            password_hash=hash_password("password123"),
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Order Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )
        restaurant.is_open = is_open
        session.add(restaurant)

        await session.flush()

        menu_item = MenuItem(
            restaurant_id=restaurant.id,
            name="Paneer Tikka",
            description="Grilled paneer",
            price_paise=25000,
            is_available=True,
        )
        session.add(menu_item)
        await session.commit()
        await session.refresh(menu_item)
        return customer.id, restaurant.id, menu_item.id


async def test_customer_can_place_order(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
    {
        "menu_item_id": menu_item_id,
        "quantity": 2,
    }
],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 201
    assert response.json()["customer_id"] == customer_id
    assert response.json()["restaurant_id"] == restaurant_id
    assert response.json()["status"] == OrderStatus.PENDING_PAYMENT.value

async def test_customer_cannot_order_from_closed_restaurant(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(
        app,
        is_open=False,
    )

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409

async def test_restaurant_owner_cannot_place_order(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    _, restaurant_id, menu_item_id = await create_order_test_data(app)

    async with app.state.session_factory() as session:
        from sqlalchemy import select

        owner = await session.scalar(
            select(User).where(User.email == "order_owner@example.com")
        )
        owner_id = owner.id

    token = create_access_token(owner_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403

async def test_order_fails_for_nonexistent_restaurant(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, _, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": 999999,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"

async def test_order_rejects_zero_amount(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 0,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422

async def test_order_rejects_invalid_delivery_latitude(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 95,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422

async def test_order_rejects_invalid_delivery_longitude(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 200,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422

async def test_tracking_fails_when_rider_not_assigned(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    order_response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    order_id = order_response.json()["id"]

    response = await client.get(
        f"/api/orders/{order_id}/tracking",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RIDER_NOT_ASSIGNED"

async def test_customer_cannot_track_another_customers_order(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    order_response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    order_id = order_response.json()["id"]

    async with app.state.session_factory() as session:
        other_customer = User(
            email="other_customer@example.com",
            full_name="Other Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(other_customer)
        await session.commit()
        await session.refresh(other_customer)

        other_customer_id = other_customer.id

    other_token = create_access_token(other_customer_id, get_settings())

    response = await client.get(
        f"/api/orders/{order_id}/tracking",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"

async def test_customer_cannot_track_another_customers_order(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, restaurant_id, menu_item_id = await create_order_test_data(app)

    token = create_access_token(customer_id, get_settings())

    order_response = await client.post(
        "/api/orders",
        json={
            "restaurant_id": restaurant_id,
            "items": [
                {
                    "menu_item_id": menu_item_id,
                    "quantity": 2,
                }
            ],
            "delivery_address": "Ghaziabad, Uttar Pradesh",
            "delivery_latitude": 28.6000,
            "delivery_longitude": 77.4000,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    order_id = order_response.json()["id"]

    async with app.state.session_factory() as session:
        other_customer = User(
            email="other_customer@example.com",
            full_name="Other Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(other_customer)
        await session.commit()
        await session.refresh(other_customer)

        other_customer_id = other_customer.id

    other_token = create_access_token(other_customer_id, get_settings())

    response = await client.get(
        f"/api/orders/{order_id}/tracking",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"