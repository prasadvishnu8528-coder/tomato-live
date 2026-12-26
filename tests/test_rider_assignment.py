import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI

from app.models import Order, Restaurant, Rider, User
from app.models.enums import OfferStatus, OrderStatus, RiderStatus, Role
from app.services.rider_assignment import assign_nearest_rider
from app.services.rider_location import update_rider_location


def make_user(name: str, role: Role) -> User:
    return User(
        email=f"{name}@example.com",
        full_name=name,
        password_hash="test-password",
        role=role,
    )


async def test_assigns_nearest_available_rider(app: FastAPI) -> None:
    redis = app.state.redis

    # Purani test locations remove karo.
    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("customer", Role.CUSTOMER)
            restaurant_owner = make_user("owner", Role.RESTAURANT)
            rider_user_1 = make_user("rider1", Role.RIDER)
            rider_user_2 = make_user("rider2", Role.RIDER)

            session.add_all([
                customer,
                restaurant_owner,
                rider_user_1,
                rider_user_2,
            ])
            await session.flush()

            restaurant = Restaurant(
                owner_id=restaurant_owner.id,
                name="Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            nearest_rider = Rider(
                user_id=rider_user_1.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )

            farther_rider = Rider(
                user_id=rider_user_2.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )

            session.add_all([
                restaurant,
                nearest_rider,
                farther_rider,
            ])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Test Delivery Address",
                delivery_latitude=28.6100,
                delivery_longitude=77.4100,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            nearest_rider_id = nearest_rider.id
            farther_rider_id = farther_rider.id

            # Nearest rider restaurant ke paas hai.
            await update_rider_location(
                redis,
                nearest_rider_id,
                latitude=28.6001,
                longitude=77.4001,
            )

            # Second rider comparatively door hai.
            await update_rider_location(
                redis,
                farther_rider_id,
                latitude=28.6100,
                longitude=77.4100,
            )

            assigned_rider_id = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            assert assigned_rider_id == nearest_rider_id

        # Commit ke baad database mein values verify karo.
        async with app.state.session_factory() as verify_session:
            saved_order = await verify_session.get(Order, order_id)
            saved_rider = await verify_session.get(
                Rider,
                nearest_rider_id,
            )

            assert saved_order is not None
            assert saved_rider is not None

            assert saved_order.rider_id == nearest_rider_id
            assert saved_rider.active_orders == 1

    finally:
        # Test Redis data cleanup.
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )



async def test_skips_rider_at_full_capacity(app: FastAPI) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("customer2", Role.CUSTOMER)
            owner = make_user("owner2", Role.RESTAURANT)
            rider_user_1 = make_user("fullrider", Role.RIDER)
            rider_user_2 = make_user("availablerider", Role.RIDER)

            session.add_all([
                customer, owner, rider_user_1, rider_user_2
            ])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Capacity Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            full_rider = Rider(
                user_id=rider_user_1.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=1,
            )

            available_rider = Rider(
                user_id=rider_user_2.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )

            session.add_all([restaurant, full_rider, available_rider])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Test Address",
                delivery_latitude=28.61,
                delivery_longitude=77.41,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            full_rider_id = full_rider.id
            available_rider_id = available_rider.id

            # Full capacity rider restaurant ke sabse paas hai.
            await update_rider_location(
                redis,
                full_rider_id,
                latitude=28.6001,
                longitude=77.4001,
            )

            # Ye rider thoda door hai, lekin capacity available hai.
            await update_rider_location(
                redis,
                available_rider_id,
                latitude=28.6010,
                longitude=77.4010,
            )

            assigned_rider_id = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            assert assigned_rider_id == available_rider_id

        async with app.state.session_factory() as verify_session:
            saved_order = await verify_session.get(Order, order_id)
            saved_full_rider = await verify_session.get(
                Rider, full_rider_id
            )
            saved_available_rider = await verify_session.get(
                Rider, available_rider_id
            )

            assert saved_order.rider_id == available_rider_id
            assert saved_full_rider.active_orders == 1
            assert saved_available_rider.active_orders == 1

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )




async def test_skips_offline_rider(app: FastAPI) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("customer3", Role.CUSTOMER)
            owner = make_user("owner3", Role.RESTAURANT)
            offline_user = make_user("offlinerider", Role.RIDER)
            available_user = make_user("availablerider3", Role.RIDER)

            session.add_all([
                customer,
                owner,
                offline_user,
                available_user,
            ])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Offline Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            offline_rider = Rider(
                user_id=offline_user.id,
                status=RiderStatus.OFFLINE,
                capacity=1,
                active_orders=0,
            )

            available_rider = Rider(
                user_id=available_user.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )

            session.add_all([
                restaurant,
                offline_rider,
                available_rider,
            ])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Test Address",
                delivery_latitude=28.61,
                delivery_longitude=77.41,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            offline_rider_id = offline_rider.id
            available_rider_id = available_rider.id

            # Offline rider sabse paas hai.
            await update_rider_location(
                redis,
                offline_rider_id,
                latitude=28.6001,
                longitude=77.4001,
            )

            # Available rider thoda door hai.
            await update_rider_location(
                redis,
                available_rider_id,
                latitude=28.6010,
                longitude=77.4010,
            )

            assigned_rider_id = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            assert assigned_rider_id == available_rider_id

        async with app.state.session_factory() as verify_session:
            saved_order = await verify_session.get(Order, order_id)

            saved_offline_rider = await verify_session.get(
                Rider,
                offline_rider_id,
            )

            saved_available_rider = await verify_session.get(
                Rider,
                available_rider_id,
            )

            assert saved_order.rider_id == available_rider_id
            assert saved_offline_rider.active_orders == 0
            assert saved_available_rider.active_orders == 1

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )


async def test_assignment_does_not_increment_capacity_twice(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("customer4", Role.CUSTOMER)
            owner = make_user("owner4", Role.RESTAURANT)
            rider_user = make_user("idempotent_rider", Role.RIDER)

            session.add_all([customer, owner, rider_user])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Idempotency Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            rider = Rider(
                user_id=rider_user.id,
                status=RiderStatus.AVAILABLE,
                capacity=2,
                active_orders=0,
            )

            session.add_all([restaurant, rider])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Test Address",
                delivery_latitude=28.61,
                delivery_longitude=77.41,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            rider_id = rider.id

            await update_rider_location(
                redis,
                rider_id,
                latitude=28.6001,
                longitude=77.4001,
            )

            # First assignment.
            first_assignment = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            # Same order par second assignment.
            second_assignment = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            assert first_assignment == rider_id
            assert second_assignment == rider_id

        # Database mein final values verify karo.
        async with app.state.session_factory() as verify_session:
            saved_order = await verify_session.get(Order, order_id)
            saved_rider = await verify_session.get(Rider, rider_id)

            assert saved_order is not None
            assert saved_rider is not None

            assert saved_order.rider_id == rider_id
            assert saved_rider.active_orders == 1

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )


async def test_returns_none_when_order_not_found(app: FastAPI) -> None:
    redis = app.state.redis

    async with app.state.session_factory() as session:
        result = await assign_nearest_rider(
            session=session,
            redis=redis,
            order_id=999999,
        )

    assert result is None


async def test_returns_existing_rider_without_incrementing_capacity(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    async with app.state.session_factory() as session:
        customer = make_user("existing_customer", Role.CUSTOMER)
        owner = make_user("existing_owner", Role.RESTAURANT)
        rider_user = make_user("existing_rider", Role.RIDER)

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Existing Assignment Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )

        rider = Rider(
            user_id=rider_user.id,
            status=RiderStatus.AVAILABLE,
            capacity=2,
            active_orders=1,
        )

        session.add_all([restaurant, rider])
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=rider.id,
            total_amount_paise=50000,
            delivery_address="Test Address",
            delivery_latitude=28.61,
            delivery_longitude=77.41,
            status=OrderStatus.PLACED,
        )

        session.add(order)
        await session.flush()

        order_id = order.id
        rider_id = rider.id

        await session.commit()

        result = await assign_nearest_rider(
            session=session,
            redis=redis,
            order_id=order_id,
        )

        assert result == rider_id

    async with app.state.session_factory() as verify_session:
        saved_rider = await verify_session.get(Rider, rider_id)

        assert saved_rider.active_orders == 1



async def test_does_not_assign_rider_when_order_not_placed(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    async with app.state.session_factory() as session:
        customer = make_user("status_customer", Role.CUSTOMER)
        owner = make_user("status_owner", Role.RESTAURANT)
        rider_user = make_user("status_rider", Role.RIDER)

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Status Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )

        rider = Rider(
            user_id=rider_user.id,
            status=RiderStatus.AVAILABLE,
            capacity=1,
            active_orders=0,
        )

        session.add_all([restaurant, rider])
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=50000,
            delivery_address="Test Address",
            delivery_latitude=28.61,
            delivery_longitude=77.41,
            status=OrderStatus.PENDING_PAYMENT,
        )

        session.add(order)
        await session.flush()

        order_id = order.id
        rider_id = rider.id
        await session.commit()

        result = await assign_nearest_rider(
            session=session,
            redis=redis,
            order_id=order_id,
        )

        assert result is None

    async with app.state.session_factory() as verify_session:
        saved_rider = await verify_session.get(Rider, rider_id)
        assert saved_rider is not None
        assert saved_rider.active_orders == 0


    
async def test_returns_none_when_no_eligible_rider_exists(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("no_rider_customer", Role.CUSTOMER)
            owner = make_user("no_rider_owner", Role.RESTAURANT)
            rider_user = make_user("no_eligible_rider", Role.RIDER)

            session.add_all([customer, owner, rider_user])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="No Eligible Rider Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            rider = Rider(
                user_id=rider_user.id,
                status=RiderStatus.OFFLINE,
                capacity=1,
                active_orders=0,
            )

            session.add_all([restaurant, rider])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Test Address",
                delivery_latitude=28.61,
                delivery_longitude=77.41,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            rider_id = rider.id

            await session.commit()

            await update_rider_location(
                redis,
                rider_id,
                latitude=28.6001,
                longitude=77.4001,
            )

            result = await assign_nearest_rider(
                session=session,
                redis=redis,
                order_id=order_id,
            )

            assert result is None

        async with app.state.session_factory() as verify_session:
            saved_rider = await verify_session.get(Rider, rider_id)
            saved_order = await verify_session.get(Order, order_id)

            assert saved_rider.active_orders == 0
            assert saved_order.rider_id is None

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )


    
async def test_rolls_back_when_database_error_occurs(
    app: FastAPI,
) -> None:
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=RuntimeError("Database failure")
    )
    session.rollback = AsyncMock()

    with pytest.raises(RuntimeError, match="Database failure"):
        await assign_nearest_rider(
            session=session,
            redis=app.state.redis,
            order_id=999,
        )

async def test_concurrent_assignment_does_not_increment_capacity_twice(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("concurrent_customer", Role.CUSTOMER)
            owner = make_user("concurrent_owner", Role.RESTAURANT)
            rider_user = make_user("concurrent_rider", Role.RIDER)

            session.add_all([customer, owner, rider_user])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Concurrent Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )

            rider = Rider(
                user_id=rider_user.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )

            session.add_all([restaurant, rider])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Concurrent Test Address",
                delivery_latitude=28.6100,
                delivery_longitude=77.4100,
                status=OrderStatus.PLACED,
            )

            session.add(order)
            await session.flush()

            order_id = order.id
            rider_id = rider.id
            await session.commit()

        await update_rider_location(
            redis,
            rider_id,
            latitude=28.6001,
            longitude=77.4001,
        )

        async def assign_once() -> int | None:
            async with app.state.session_factory() as session:
                return await assign_nearest_rider(
                    session=session,
                    redis=redis,
                    order_id=order_id,
                )

        results = await asyncio.gather(
            assign_once(),
            assign_once(),
        )

        assert results == [rider_id, rider_id]

        async with app.state.session_factory() as session:
            saved_order = await session.get(Order, order_id)
            saved_rider = await session.get(Rider, rider_id)

            assert saved_order is not None
            assert saved_rider is not None
            assert saved_order.rider_id == rider_id
            assert saved_rider.active_orders == 1

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )


from app.services.rider_offer_service import (
    create_next_rider_offer,
    reject_rider_offer,
)


@pytest.mark.asyncio
async def test_rejected_offer_goes_to_next_available_rider(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("retry_customer", Role.CUSTOMER)
            owner = make_user("retry_owner", Role.RESTAURANT)
            rider_user_1 = make_user("retry_rider1", Role.RIDER)
            rider_user_2 = make_user("retry_rider2", Role.RIDER)

            session.add_all([
                customer,
                owner,
                rider_user_1,
                rider_user_2,
            ])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Retry Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )
            session.add(restaurant)
            await session.flush()

            rider_1 = Rider(
                user_id=rider_user_1.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )
            rider_2 = Rider(
                user_id=rider_user_2.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )
            session.add_all([rider_1, rider_2])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Retry Test Address",
                delivery_latitude=28.6100,
                delivery_longitude=77.4100,
                status=OrderStatus.ACCEPTED,
            )
            session.add(order)
            await session.flush()

            order_id = order.id
            rider_1_id = rider_1.id
            rider_2_id = rider_2.id

            await update_rider_location(
                redis,
                rider_1_id,
                latitude=28.6001,
                longitude=77.4001,
            )
            await update_rider_location(
                redis,
                rider_2_id,
                latitude=28.6010,
                longitude=77.4010,
            )

            first_offer = await create_next_rider_offer(
                session,
                redis,
                order_id,
            )

            assert first_offer is not None
            assert first_offer.rider_id == rider_1_id

            rejected_offer = await reject_rider_offer(
                session,
                first_offer.id,
                rider_user_1,
            )

            assert rejected_offer.status == OfferStatus.REJECTED

            second_offer = await create_next_rider_offer(
                session,
                redis,
                order_id,
            )

            assert second_offer is not None
            assert second_offer.rider_id == rider_2_id
            assert second_offer.rider_id != first_offer.rider_id

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )

@pytest.mark.asyncio
async def test_expired_offer_goes_to_next_available_rider(
    app: FastAPI,
) -> None:
    from datetime import UTC, datetime, timedelta

    from app.models.enums import OfferStatus
    from app.services.rider_offer_service import create_next_rider_offer

    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    try:
        async with app.state.session_factory() as session:
            customer = make_user("expiry_customer", Role.CUSTOMER)
            owner = make_user("expiry_owner", Role.RESTAURANT)
            user1 = make_user("expiry_rider1", Role.RIDER)
            user2 = make_user("expiry_rider2", Role.RIDER)

            session.add_all([customer, owner, user1, user2])
            await session.flush()

            restaurant = Restaurant(
                owner_id=owner.id,
                name="Expiry Test Restaurant",
                address="Ghaziabad",
                latitude=28.6000,
                longitude=77.4000,
            )
            session.add(restaurant)
            await session.flush()

            rider1 = Rider(
                user_id=user1.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )
            rider2 = Rider(
                user_id=user2.id,
                status=RiderStatus.AVAILABLE,
                capacity=1,
                active_orders=0,
            )
            session.add_all([rider1, rider2])
            await session.flush()

            order = Order(
                customer_id=customer.id,
                restaurant_id=restaurant.id,
                total_amount_paise=50000,
                delivery_address="Expiry Test Address",
                delivery_latitude=28.6100,
                delivery_longitude=77.4100,
                status=OrderStatus.ACCEPTED,
            )
            session.add(order)
            await session.flush()

            order_id = order.id
            rider1_id = rider1.id
            rider2_id = rider2.id

            await update_rider_location(
                redis, rider1_id, 28.6001, 77.4001
            )
            await update_rider_location(
                redis, rider2_id, 28.6010, 77.4010
            )

            first_offer = await create_next_rider_offer(
                session, redis, order_id
            )

            assert first_offer is not None
            assert first_offer.rider_id == rider1_id

            first_offer.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.commit()

            second_offer = await create_next_rider_offer(
                session, redis, order_id
            )

            assert second_offer is not None
            assert second_offer.rider_id == rider2_id

            await session.refresh(first_offer)
            assert first_offer.status == OfferStatus.EXPIRED

    finally:
        await redis.delete(
            "riders:locations",
            "riders:location_updated_at",
        )