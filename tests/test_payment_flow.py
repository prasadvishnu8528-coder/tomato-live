import pytest
import asyncio
from sqlalchemy import select
from unittest.mock import AsyncMock, MagicMock
from app.core.errors import AppError
from fastapi import FastAPI
from unittest.mock import AsyncMock, MagicMock
from app.models import Order, Payment, Restaurant, User
from app.models.enums import OrderStatus, PaymentStatus, Role
from app.services.payment_service import (
    initiate_mock_payment,
    simulate_mock_payment,
)


def make_user(name: str, role: Role) -> User:
    return User(
        email=f"{name}@example.com",
        full_name=name,
        password_hash="test-password",
        role=role,
    )


async def test_payment_success_places_order(app: FastAPI) -> None:
    redis = app.state.redis

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )

    async with app.state.session_factory() as session:
        customer = make_user("payment_customer", Role.CUSTOMER)
        owner = make_user("payment_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Payment Test Restaurant",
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
            delivery_address="Test Delivery Address",
            delivery_latitude=28.6100,
            delivery_longitude=77.4100,
            status=OrderStatus.PENDING_PAYMENT,
        )

        session.add(order)
        await session.flush()

        order_id = order.id

        payment = await initiate_mock_payment(
            session=session,
            order_id=order_id,
            customer=customer,
        )

        payment_id = payment.id

        assert payment.status == PaymentStatus.PENDING
        assert payment.amount_paise == 50000

        result = await simulate_mock_payment(
            session=session,
            redis=redis,
            payment_id=payment_id,
            outcome="succeeded",
            customer=customer,
        )

        assert result.status == PaymentStatus.SUCCEEDED

    async with app.state.session_factory() as verify_session:
        saved_order = await verify_session.get(Order, order_id)

        assert saved_order is not None
        assert saved_order.status == OrderStatus.PLACED

    await redis.delete(
        "riders:locations",
        "riders:location_updated_at",
    )


async def test_failed_payment_keeps_order_pending(
    app: FastAPI,
) -> None:
    redis = app.state.redis

    async with app.state.session_factory() as session:
        customer = make_user("failed_customer", Role.CUSTOMER)
        owner = make_user("failed_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Failed Payment Restaurant",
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
        await session.flush()

        order_id = order.id

        payment = await initiate_mock_payment(
            session=session,
            order_id=order_id,
            customer=customer,
        )

        payment_id = payment.id

        result = await simulate_mock_payment(
            session=session,
            redis=redis,
            payment_id=payment_id,
            outcome="failed",
            customer=customer,
        )

        assert result.status == PaymentStatus.FAILED

    async with app.state.session_factory() as verify_session:
        saved_order = await verify_session.get(Order, order_id)

        assert saved_order is not None
        assert saved_order.status == OrderStatus.PENDING_PAYMENT

    
async def test_initiate_payment_returns_existing_pending_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("duplicate_customer", Role.CUSTOMER)
        owner = make_user("duplicate_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Duplicate Payment Restaurant",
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
        await session.flush()

        first_payment = await initiate_mock_payment(
            session=session,
            order_id=order.id,
            customer=customer,
        )

        second_payment = await initiate_mock_payment(
            session=session,
            order_id=order.id,
            customer=customer,
        )

        assert first_payment.id == second_payment.id
        assert first_payment.status == PaymentStatus.PENDING

    
async def test_initiate_payment_fails_when_order_not_found(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("missing_order_customer", Role.CUSTOMER)
        session.add(customer)
        await session.flush()

        with pytest.raises(AppError) as exc_info:
            await initiate_mock_payment(
                session=session,
                order_id=999999,
                customer=customer,
            )

        assert exc_info.value.status_code == 404
        assert exc_info.value.code == "ORDER_NOT_FOUND"


    
async def test_initiate_payment_rejects_another_customers_order(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("order_owner_customer", Role.CUSTOMER)
        another_customer = make_user("different_customer", Role.CUSTOMER)
        owner = make_user("order_restaurant_owner", Role.RESTAURANT)

        session.add_all([customer, another_customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Ownership Test Restaurant",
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
        await session.flush()

        with pytest.raises(AppError) as exc_info:
            await initiate_mock_payment(
                session=session,
                order_id=order.id,
                customer=another_customer,
            )

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "FORBIDDEN"
    
async def test_initiate_payment_rejects_order_not_awaiting_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("placed_order_customer", Role.CUSTOMER)
        owner = make_user("placed_order_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Placed Order Restaurant",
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
            status=OrderStatus.PLACED,
        )
        session.add(order)
        await session.flush()

        with pytest.raises(AppError) as exc_info:
            await initiate_mock_payment(
                session=session,
                order_id=order.id,
                customer=customer,
            )

        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "INVALID_ORDER_STATUS"

    
async def test_simulate_payment_fails_when_payment_not_found(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("missing_payment_customer", Role.CUSTOMER)
        session.add(customer)
        await session.flush()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=999999,
                outcome="succeeded",
                customer=customer,
            )

        assert exc_info.value.status_code == 404
        assert exc_info.value.code == "PAYMENT_NOT_FOUND"

    
async def test_simulate_payment_rejects_invalid_outcome(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("invalid_outcome_customer", Role.CUSTOMER)
        session.add(customer)
        await session.flush()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=1,
                outcome="unknown",
                customer=customer,
            )

        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "INVALID_PAYMENT_OUTCOME"


    
async def test_simulate_payment_fails_when_order_not_found(
    app: FastAPI,
) -> None:
    customer = make_user("orphan_payment_customer", Role.CUSTOMER)

    payment = Payment(
        order_id=999999,
        provider="mock",
        provider_payment_id="mock_orphan_payment",
        amount_paise=50000,
        status=PaymentStatus.PENDING,
    )

    payment_result = MagicMock()
    payment_result.scalar_one_or_none.return_value = payment

    order_result = MagicMock()
    order_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[payment_result, order_result]
    )

    with pytest.raises(AppError) as exc_info:
        await simulate_mock_payment(
            session=session,
            redis=app.state.redis,
            payment_id=123,
            outcome="succeeded",
            customer=customer,
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "ORDER_NOT_FOUND"
    session.rollback.assert_awaited_once()


    
async def test_simulate_payment_rejects_already_processed_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("processed_payment_customer", Role.CUSTOMER)
        owner = make_user("processed_payment_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Processed Payment Restaurant",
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
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="mock_already_processed",
            amount_paise=50000,
            status=PaymentStatus.SUCCEEDED,
        )
        session.add(payment)
        await session.commit()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=payment.id,
                outcome="succeeded",
                customer=customer,
            )

        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "PAYMENT_ALREADY_PROCESSED"


    
async def test_simulate_payment_rejects_non_mock_provider(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("non_mock_customer", Role.CUSTOMER)
        owner = make_user("non_mock_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Non Mock Payment Restaurant",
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
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="stripe",
            provider_payment_id="stripe_test_payment",
            amount_paise=50000,
            status=PaymentStatus.PENDING,
        )
        session.add(payment)
        await session.commit()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=payment.id,
                outcome="succeeded",
                customer=customer,
            )

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "INVALID_PAYMENT_PROVIDER"

    
async def test_simulate_payment_rejects_order_not_awaiting_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("invalid_status_customer", Role.CUSTOMER)
        owner = make_user("invalid_status_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Invalid Status Restaurant",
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
            status=OrderStatus.PLACED,
        )
        session.add(order)
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="mock_invalid_order_status",
            amount_paise=50000,
            status=PaymentStatus.PENDING,
        )
        session.add(payment)
        await session.commit()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=payment.id,
                outcome="succeeded",
                customer=customer,
            )

        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "INVALID_ORDER_STATUS"

    
async def test_payment_succeeds_when_rider_assignment_fails(
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging
    import app.services.payment_service as payment_service

    async with app.state.session_factory() as session:
        customer = make_user("assignment_failure_customer", Role.CUSTOMER)
        owner = make_user("assignment_failure_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Assignment Failure Restaurant",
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
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="mock_assignment_failure",
            amount_paise=50000,
            status=PaymentStatus.PENDING,
        )
        session.add(payment)
        await session.commit()

        async def fail_assignment(**kwargs):
            raise RuntimeError("Simulated rider assignment failure")

        monkeypatch.setattr(
            payment_service,
            "assign_nearest_rider",
            fail_assignment,
        )

        with caplog.at_level(logging.ERROR):
            result = await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=payment.id,
                outcome="succeeded",
                customer=customer,
            )

        assert result.status == PaymentStatus.SUCCEEDED
        assert "Rider assignment failed" in caplog.text

        saved_order = await session.get(Order, order.id)
        assert saved_order is not None
        assert saved_order.status == OrderStatus.PLACED

    
async def test_failed_payment_updates_payment_status_without_placing_order(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("failed_outcome_customer", Role.CUSTOMER)
        owner = make_user("failed_outcome_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Failed Outcome Restaurant",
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
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="mock_failed_outcome",
            amount_paise=50000,
            status=PaymentStatus.PENDING,
        )
        session.add(payment)
        await session.commit()

        result = await simulate_mock_payment(
            session=session,
            redis=app.state.redis,
            payment_id=payment.id,
            outcome="failed",
            customer=customer,
        )

        assert result.status == PaymentStatus.FAILED

        saved_order = await session.get(Order, order.id)
        assert saved_order is not None
        assert saved_order.status == OrderStatus.PENDING_PAYMENT

    
async def test_simulate_payment_rejects_another_customers_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("payment_owner_customer", Role.CUSTOMER)
        another_customer = make_user("another_payment_customer", Role.CUSTOMER)
        owner = make_user("payment_owner_restaurant", Role.RESTAURANT)

        session.add_all([customer, another_customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Payment Ownership Restaurant",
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
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="mock_wrong_customer",
            amount_paise=50000,
            status=PaymentStatus.PENDING,
        )
        session.add(payment)
        await session.commit()

        with pytest.raises(AppError) as exc_info:
            await simulate_mock_payment(
                session=session,
                redis=app.state.redis,
                payment_id=payment.id,
                outcome="succeeded",
                customer=another_customer,
            )

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "FORBIDDEN"

async def test_concurrent_payment_initiation_creates_only_one_pending_payment(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as setup_session:
        customer = make_user("concurrent_payment_customer", Role.CUSTOMER)
        owner = make_user("concurrent_payment_owner", Role.RESTAURANT)

        setup_session.add_all([customer, owner])
        await setup_session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Concurrent Payment Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )
        setup_session.add(restaurant)
        await setup_session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=50000,
            delivery_address="Test Delivery Address",
            delivery_latitude=28.6100,
            delivery_longitude=77.4100,
            status=OrderStatus.PENDING_PAYMENT,
        )
        setup_session.add(order)
        await setup_session.commit()

        customer_id = customer.id
        order_id = order.id

    async def initiate_in_new_session():
        async with app.state.session_factory() as session:
            db_customer = await session.get(User, customer_id)
            assert db_customer is not None
            return await initiate_mock_payment(
                session=session,
                order_id=order_id,
                customer=db_customer,
            )

    first, second = await asyncio.gather(
        initiate_in_new_session(),
        initiate_in_new_session(),
    )

    assert first.id == second.id

    async with app.state.session_factory() as verify_session:
        result = await verify_session.execute(
            select(Payment).where(
                Payment.order_id == order_id,
                Payment.provider == "mock",
                Payment.status == PaymentStatus.PENDING,
            )
        )
        payments = result.scalars().all()
        assert len(payments) == 1