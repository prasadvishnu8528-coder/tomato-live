from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models import Order, Restaurant, User
from app.models.enums import OrderStatus, Role


async def create_payment_test_data(app: FastAPI) -> tuple[int, int, int]:
    async with app.state.session_factory() as session:
        customer = User(
            email="payment_customer@example.com",
            full_name="Payment Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )

        owner = User(
            email="payment_owner@example.com",
            full_name="Payment Owner",
            password_hash=hash_password("password123"),
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Payment API Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )

        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=50000,
            delivery_address="Test Address",
            delivery_latitude=28.6100,
            delivery_longitude=77.4100,
            status=OrderStatus.PENDING_PAYMENT,
        )

        session.add(order)
        await session.commit()

        return customer.id, owner.id, order.id


async def test_customer_can_initiate_payment(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, owner_id, order_id = await create_payment_test_data(app)

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/payments/initiate",
        json={"order_id": order_id},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["order_id"] == order_id
    assert response.json()["status"] == "pending"


async def test_customer_can_simulate_payment_success(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, owner_id, order_id = await create_payment_test_data(app)

    token = create_access_token(customer_id, get_settings())
    headers = {"Authorization": f"Bearer {token}"}

    initiate_response = await client.post(
        "/api/payments/initiate",
        json={"order_id": order_id},
        headers=headers,
    )

    assert initiate_response.status_code == 200

    payment_id = initiate_response.json()["id"]

    response = await client.post(
        f"/api/payments/{payment_id}/simulate",
        json={"outcome": "succeeded"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"


async def test_payment_initiation_requires_authentication(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/payments/initiate",
        json={"order_id": 1},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_restaurant_owner_cannot_initiate_payment(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, owner_id, order_id = await create_payment_test_data(app)

    token = create_access_token(owner_id, get_settings())

    response = await client.post(
        "/api/payments/initiate",
        json={"order_id": order_id},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403

async def test_customer_cannot_simulate_another_customers_payment(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    customer_id, owner_id, order_id = await create_payment_test_data(app)

    token = create_access_token(customer_id, get_settings())
    headers = {"Authorization": f"Bearer {token}"}

    initiate_response = await client.post(
        "/api/payments/initiate",
        json={"order_id": order_id},
        headers=headers,
    )

    assert initiate_response.status_code == 200

    payment_id = initiate_response.json()["id"]

    async with app.state.session_factory() as session:
        another_customer = User(
            email="another_customer@example.com",
            full_name="Another Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(another_customer)
        await session.commit()
        another_customer_id = another_customer.id

    another_token = create_access_token(
        another_customer_id,
        get_settings(),
    )

    response = await client.post(
        f"/api/payments/{payment_id}/simulate",
        json={"outcome": "succeeded"},
        headers={"Authorization": f"Bearer {another_token}"},
    )

    assert response.status_code == 403