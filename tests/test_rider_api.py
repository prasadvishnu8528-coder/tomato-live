
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models import User, Rider
from app.models.enums import Role, RiderStatus


async def create_rider_test_data(
    app: FastAPI,
    status: RiderStatus = RiderStatus.OFFLINE,
) -> tuple[int, int]:
    async with app.state.session_factory() as session:
        user = User(
            email="rider_api_test@example.com",
            full_name="Rider API Test",
            password_hash=hash_password("password123"),
            role=Role.RIDER,
        )

        session.add(user)
        await session.flush()

        rider = Rider(
            user_id=user.id,
            status=status,
        )

        session.add(rider)
        await session.commit()
        await session.refresh(rider)

        return user.id, rider.id

    
async def test_rider_can_register(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="new_rider@example.com",
            full_name="New Rider",
            password_hash=hash_password("password123"),
            role=Role.RIDER,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        user_id = user.id

    token = create_access_token(user_id, get_settings())

    response = await client.post(
        "/api/riders/register",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 201
    assert response.json()["user_id"] == user_id
    assert response.json()["status"] == RiderStatus.OFFLINE.value


async def test_rider_cannot_register_twice(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    user_id, _ = await create_rider_test_data(app)

    token = create_access_token(user_id, get_settings())

    response = await client.post(
        "/api/riders/register",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RIDER_EXISTS"

    
async def test_rider_can_update_availability(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    user_id, rider_id = await create_rider_test_data(app)

    token = create_access_token(user_id, get_settings())

    response = await client.patch(
        "/api/riders/availability",
        params={"is_available": True},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["rider_id"] == rider_id
    assert response.json()["status"] == RiderStatus.AVAILABLE.value

    
async def test_rider_can_go_offline(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    user_id, rider_id = await create_rider_test_data(
        app,
        status=RiderStatus.AVAILABLE,
    )

    token = create_access_token(user_id, get_settings())

    response = await client.patch(
        "/api/riders/availability",
        params={"is_available": False},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["rider_id"] == rider_id
    assert response.json()["status"] == RiderStatus.OFFLINE.value


    
async def test_customer_cannot_update_rider_availability(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        customer = User(
            email="availability_customer@example.com",
            full_name="Test Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(customer)
        await session.commit()
        await session.refresh(customer)

        customer_id = customer.id

    token = create_access_token(customer_id, get_settings())

    response = await client.patch(
        "/api/riders/availability",
        params={"is_available": True},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


   
async def test_available_rider_can_update_location(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    user_id, rider_id = await create_rider_test_data(
        app,
        status=RiderStatus.AVAILABLE,
    )

    token = create_access_token(user_id, get_settings())

    response = await client.put(
        "/api/riders/location",
        json={
            "latitude": 28.6692,
            "longitude": 77.4538,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["rider_id"] == rider_id
    assert response.json()["latitude"] == 28.6692
    assert response.json()["longitude"] == 77.4538
    assert response.json()["message"] == "Location updated successfully"


    
async def test_offline_rider_cannot_update_location(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    user_id, _ = await create_rider_test_data(
        app,
        status=RiderStatus.OFFLINE,
    )

    token = create_access_token(user_id, get_settings())

    response = await client.put(
        "/api/riders/location",
        json={
            "latitude": 28.6692,
            "longitude": 77.4538,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "RIDER_OFFLINE"

    
async def test_customer_cannot_update_rider_location(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        customer = User(
            email="location_customer@example.com",
            full_name="Location Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(customer)
        await session.commit()
        await session.refresh(customer)

        customer_id = customer.id

    token = create_access_token(customer_id, get_settings())

    response = await client.put(
        "/api/riders/location",
        json={
            "latitude": 28.6692,
            "longitude": 77.4538,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


    
async def test_unregistered_rider_cannot_update_availability(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="unregistered_rider@example.com",
            full_name="Unregistered Rider",
            password_hash=hash_password("password123"),
            role=Role.RIDER,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        user_id = user.id

    token = create_access_token(user_id, get_settings())

    response = await client.patch(
        "/api/riders/availability",
        params={"is_available": True},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RIDER_NOT_FOUND"


    
async def test_unregistered_rider_cannot_update_location(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        user = User(
            email="unregistered_location_rider@example.com",
            full_name="Unregistered Location Rider",
            password_hash=hash_password("password123"),
            role=Role.RIDER,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        user_id = user.id

    token = create_access_token(user_id, get_settings())

    response = await client.put(
        "/api/riders/location",
        json={
            "latitude": 28.6692,
            "longitude": 77.4538,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RIDER_NOT_FOUND"


    
async def test_customer_cannot_register_as_rider(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    async with app.state.session_factory() as session:
        customer = User(
            email="register_customer@example.com",
            full_name="Registration Customer",
            password_hash=hash_password("password123"),
            role=Role.CUSTOMER,
        )
        session.add(customer)
        await session.commit()
        await session.refresh(customer)

        customer_id = customer.id

    token = create_access_token(customer_id, get_settings())

    response = await client.post(
        "/api/riders/register",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


    