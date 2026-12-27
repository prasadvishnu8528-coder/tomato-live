from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.models import MenuItem, Order, Payment, Restaurant, Rider, User
from app.models.enums import OrderStatus, PaymentStatus, Role
from app.schemas.order import OrderCreate
from app.services.order_service import change_order_status, create_order


@pytest.mark.asyncio
async def test_create_order_success(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="service_customer@example.com",
            full_name="Service Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="service_owner@example.com",
            full_name="Service Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Service Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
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

        payload = OrderCreate(
            restaurant_id=restaurant.id,
            items=[{"menu_item_id": menu_item.id, "quantity": 2}],
            delivery_address="Ghaziabad, Uttar Pradesh",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        order = await create_order(session, payload, customer)

        assert order.id is not None
        assert order.customer_id == customer.id
        assert order.restaurant_id == restaurant.id
        assert order.total_amount_paise == 50000
        assert order.status == OrderStatus.PENDING_PAYMENT


@pytest.mark.asyncio
async def test_create_order_fails_when_restaurant_closed(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="closed_customer@example.com",
            full_name="Closed Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="closed_owner@example.com",
            full_name="Closed Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Closed Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=False,
        )
        session.add(restaurant)
        await session.commit()

        payload = OrderCreate(
            restaurant_id=restaurant.id,
            items=[{"menu_item_id": 1, "quantity": 1}],
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        with pytest.raises(AppError) as exc:
            await create_order(session, payload, customer)

        assert exc.value.status_code == 409
        assert exc.value.code == "RESTAURANT_CLOSED"


@pytest.mark.asyncio
async def test_create_order_rejects_duplicate_menu_items(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="duplicate_customer@example.com",
            full_name="Duplicate Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="duplicate_owner@example.com",
            full_name="Duplicate Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Duplicate Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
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

        payload = OrderCreate(
            restaurant_id=restaurant.id,
            items=[
                {"menu_item_id": menu_item.id, "quantity": 1},
                {"menu_item_id": menu_item.id, "quantity": 2},
            ],
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        with pytest.raises(AppError) as exc:
            await create_order(session, payload, customer)

        assert exc.value.status_code == 422
        assert exc.value.code == "DUPLICATE_MENU_ITEMS"


@pytest.mark.asyncio
async def test_create_order_rejects_unavailable_menu_item(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="unavailable_customer@example.com",
            full_name="Unavailable Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="unavailable_owner@example.com",
            full_name="Unavailable Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Unavailable Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        menu_item = MenuItem(
            restaurant_id=restaurant.id,
            name="Unavailable Pizza",
            description="Currently unavailable",
            price_paise=20000,
            is_available=False,
        )
        session.add(menu_item)
        await session.commit()

        payload = OrderCreate(
            restaurant_id=restaurant.id,
            items=[{"menu_item_id": menu_item.id, "quantity": 1}],
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        with pytest.raises(AppError) as exc:
            await create_order(session, payload, customer)

        assert exc.value.status_code == 422
        assert exc.value.code == "INVALID_MENU_ITEM"


@pytest.mark.asyncio
async def test_create_order_rejects_item_from_another_restaurant(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="wrong_restaurant_customer@example.com",
            full_name="Wrong Restaurant Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="wrong_restaurant_owner@example.com",
            full_name="Wrong Restaurant Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant_one = Restaurant(
            owner_id=owner.id,
            name="Restaurant One",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        restaurant_two = Restaurant(
            owner_id=owner.id,
            name="Restaurant Two",
            address="Ghaziabad",
            latitude=28.6100,
            longitude=77.4100,
            is_open=True,
        )

        session.add_all([restaurant_one, restaurant_two])
        await session.flush()

        menu_item = MenuItem(
            restaurant_id=restaurant_two.id,
            name="Special Burger",
            description="Burger from another restaurant",
            price_paise=15000,
            is_available=True,
        )
        session.add(menu_item)
        await session.commit()

        payload = OrderCreate(
            restaurant_id=restaurant_one.id,
            items=[{"menu_item_id": menu_item.id, "quantity": 1}],
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        with pytest.raises(AppError) as exc:
            await create_order(session, payload, customer)

        assert exc.value.status_code == 422
        assert exc.value.code == "INVALID_MENU_ITEM"


@pytest.mark.asyncio
async def test_change_order_status_fails_when_order_not_found(app):
    async with app.state.session_factory() as session:
        admin = User(
            email="status_admin@example.com",
            full_name="Status Admin",
            password_hash="hashed_password",
            role=Role.ADMIN,
        )
        session.add(admin)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=999999,
                new_status=OrderStatus.PLACED,
                actor=admin,
            )

        assert exc.value.status_code == 404
        assert exc.value.code == "ORDER_NOT_FOUND"


@pytest.mark.asyncio
async def test_customer_cannot_change_another_customers_order(app):
    async with app.state.session_factory() as session:
        customer_one = User(
            email="owner_customer@example.com",
            full_name="Order Owner",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        customer_two = User(
            email="other_customer@example.com",
            full_name="Other Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        restaurant_owner = User(
            email="status_restaurant@example.com",
            full_name="Status Restaurant Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer_one, customer_two, restaurant_owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=restaurant_owner.id,
            name="Status Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer_one.id,
            restaurant_id=restaurant.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.CANCELLED,
                actor=customer_two,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_customer_cannot_change_order_to_accepted(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="status_customer2@example.com",
            full_name="Status Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="status_owner2@example.com",
            full_name="Status Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Customer Status Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.ACCEPTED,
                actor=customer,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_customer_cannot_cancel_accepted_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="accepted_customer@example.com",
            full_name="Accepted Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="accepted_owner@example.com",
            full_name="Accepted Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Accepted Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.ACCEPTED,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.CANCELLED,
                actor=customer,
            )

        assert exc.value.status_code == 409
        assert exc.value.code == "CANCELLATION_NOT_ALLOWED"


@pytest.mark.asyncio
async def test_restaurant_owner_cannot_update_another_restaurants_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="restaurant_test_customer@example.com",
            full_name="Restaurant Test Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        actual_owner = User(
            email="actual_restaurant_owner@example.com",
            full_name="Actual Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )
        other_owner = User(
            email="other_restaurant_owner@example.com",
            full_name="Other Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, actual_owner, other_owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=actual_owner.id,
            name="Actual Owner Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.ACCEPTED,
                actor=other_owner,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_restaurant_cannot_mark_order_as_picked_up(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="restaurant_pickup_customer@example.com",
            full_name="Pickup Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="restaurant_pickup_owner@example.com",
            full_name="Pickup Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Pickup Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.PICKED_UP,
                actor=owner,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_rider_cannot_update_another_riders_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="rider_test_customer@example.com",
            full_name="Rider Test Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        restaurant_owner = User(
            email="rider_test_owner@example.com",
            full_name="Rider Test Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )
        assigned_rider_user = User(
            email="assigned_rider@example.com",
            full_name="Assigned Rider",
            password_hash="hashed_password",
            role=Role.RIDER,
        )
        other_rider_user = User(
            email="other_rider@example.com",
            full_name="Other Rider",
            password_hash="hashed_password",
            role=Role.RIDER,
        )

        session.add_all(
            [
                customer,
                restaurant_owner,
                assigned_rider_user,
                other_rider_user,
            ]
        )
        await session.flush()

        restaurant = Restaurant(
            owner_id=restaurant_owner.id,
            name="Rider Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        assigned_rider = Rider(user_id=assigned_rider_user.id)
        other_rider = Rider(user_id=other_rider_user.id)

        session.add_all([assigned_rider, other_rider])
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=assigned_rider.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.PICKED_UP,
                actor=other_rider_user,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_rider_cannot_accept_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="rider_accept_customer@example.com",
            full_name="Rider Accept Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="rider_accept_owner@example.com",
            full_name="Rider Accept Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )
        rider_user = User(
            email="rider_accept_user@example.com",
            full_name="Rider Accept User",
            password_hash="hashed_password",
            role=Role.RIDER,
        )

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Rider Accept Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        rider = Rider(user_id=rider_user.id)
        session.add(rider)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=rider.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.ACCEPTED,
                actor=rider_user,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_unsupported_role_cannot_change_order_status(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="unsupported_customer@example.com",
            full_name="Unsupported Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="unsupported_owner@example.com",
            full_name="Unsupported Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Unsupported Role Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        unsupported_actor = SimpleNamespace(
            id=999,
            role="unsupported",
        )

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.PLACED,
                actor=unsupported_actor,
            )

        assert exc.value.status_code == 403
        assert exc.value.code == "FORBIDDEN"


@pytest.mark.asyncio
async def test_change_order_status_rejects_invalid_transition(app):
    async with app.state.session_factory() as session:
        admin = User(
            email="invalid_transition_admin@example.com",
            full_name="Invalid Transition Admin",
            password_hash="hashed_password",
            role=Role.ADMIN,
        )
        customer = User(
            email="invalid_transition_customer@example.com",
            full_name="Invalid Transition Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="invalid_transition_owner@example.com",
            full_name="Invalid Transition Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([admin, customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Invalid Transition Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.DELIVERED,
                actor=admin,
            )

        assert exc.value.status_code == 409
        assert exc.value.code == "INVALID_ORDER_TRANSITION"


@pytest.mark.asyncio
async def test_customer_can_cancel_pending_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="cancel_customer@example.com",
            full_name="Cancel Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="cancel_owner@example.com",
            full_name="Cancel Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Cancel Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        updated_order = await change_order_status(
            session=session,
            order_id=order.id,
            new_status=OrderStatus.CANCELLED,
            actor=customer,
        )

        assert updated_order.status == OrderStatus.CANCELLED
        assert updated_order.id == order.id




@pytest.mark.asyncio
async def test_admin_cannot_place_unpaid_order(app):
    async with app.state.session_factory() as session:
        admin = User(
            email="admin.test@example.com",
            full_name="Admin",
            password_hash="hashed_password",
            role=Role.ADMIN,
        )
        customer = User(
            email="customer.test@example.com",
            full_name="Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="owner.test@example.com",
            full_name="Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([admin, customer, owner])
        await session.flush()

        restaurant = Restaurant(
            name="Test Restaurant",
            owner_id=owner.id,
            address="Test Address, Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.flush()

        order_id = order.id
        await session.commit()

        with pytest.raises(AppError) as exc:
            await change_order_status(
                session=session,
                order_id=order_id,
                new_status=OrderStatus.PLACED,
                actor=admin,
            )

        assert exc.value.status_code == 409
        assert exc.value.code == "PAYMENT_REQUIRED"

        result = await session.execute(
            select(Order).where(Order.id == order_id)
        )
        saved_order = result.scalar_one()
        assert saved_order.status == OrderStatus.PENDING_PAYMENT

    assert order.status == OrderStatus.PENDING_PAYMENT


@pytest.mark.asyncio
async def test_restaurant_owner_can_accept_order(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="restaurant_test_customer@example.com",
            full_name="Test Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )

        owner = User(
            email="restaurant_test_owner@example.com",
            full_name="Test Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Owner Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PLACED,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        updated_order = await change_order_status(
            session=session,
            order_id=order.id,
            new_status=OrderStatus.ACCEPTED,
            actor=owner,
        )

        assert updated_order.status == OrderStatus.ACCEPTED


@pytest.mark.asyncio
async def test_rider_can_deliver_order_and_release_capacity(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="delivery_customer@example.com",
            full_name="Delivery Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="delivery_owner@example.com",
            full_name="Delivery Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )
        rider_user = User(
            email="delivery_rider@example.com",
            full_name="Delivery Rider",
            password_hash="hashed_password",
            role=Role.RIDER,
        )

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Delivery Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        rider = Rider(
            user_id=rider_user.id,
            capacity=1,
            active_orders=1,
        )
        session.add(rider)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=rider.id,
            status=OrderStatus.PICKED_UP,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        updated_order = await change_order_status(
            session=session,
            order_id=order.id,
            new_status=OrderStatus.DELIVERED,
            actor=rider_user,
        )

        await session.refresh(rider)

        assert updated_order.status == OrderStatus.DELIVERED
        assert rider.active_orders == 0


@pytest.mark.asyncio
async def test_customer_cancellation_releases_rider_capacity(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="cancel_capacity_customer@example.com",
            full_name="Cancel Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="cancel_capacity_owner@example.com",
            full_name="Cancel Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )
        rider_user = User(
            email="cancel_capacity_rider@example.com",
            full_name="Cancel Rider",
            password_hash="hashed_password",
            role=Role.RIDER,
        )

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Cancel Capacity Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
            is_open=True,
        )
        session.add(restaurant)
        await session.flush()

        rider = Rider(
            user_id=rider_user.id,
            capacity=1,
            active_orders=1,
        )
        session.add(rider)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=rider.id,
            status=OrderStatus.PLACED,
            total_amount_paise=20000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.commit()

        updated_order = await change_order_status(
            session=session,
            order_id=order.id,
            new_status=OrderStatus.CANCELLED,
            actor=customer,
        )

        await session.refresh(rider)

        assert updated_order.status == OrderStatus.CANCELLED
        assert rider.active_orders == 0


@pytest.mark.asyncio
async def test_change_order_status_fails_when_assigned_rider_missing():
    order = SimpleNamespace(
        id=1,
        customer_id=2,
        restaurant_id=3,
        rider_id=4,
        status=OrderStatus.PICKED_UP,
    )
    actor = SimpleNamespace(id=5, role=Role.RIDER)

    order_result = MagicMock()
    order_result.scalar_one_or_none.return_value = order

    rider_permission_result = MagicMock()
    rider_permission_result.scalar_one_or_none.return_value = 4

    missing_rider_result = MagicMock()
    missing_rider_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            order_result,
            rider_permission_result,
            missing_rider_result,
        ]
    )

    with pytest.raises(AppError) as exc:
        await change_order_status(
            session=session,
            order_id=1,
            new_status=OrderStatus.DELIVERED,
            actor=actor,
        )

    assert exc.value.status_code == 409
    assert exc.value.code == "RIDER_NOT_FOUND"
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_change_order_status_fails_when_rider_capacity_is_inconsistent():
    order = SimpleNamespace(
        id=1,
        customer_id=2,
        restaurant_id=3,
        rider_id=4,
        status=OrderStatus.PICKED_UP,
    )
    actor = SimpleNamespace(id=5, role=Role.RIDER)
    rider = SimpleNamespace(active_orders=0)

    order_result = MagicMock()
    order_result.scalar_one_or_none.return_value = order

    rider_permission_result = MagicMock()
    rider_permission_result.scalar_one_or_none.return_value = 4

    rider_result = MagicMock()
    rider_result.scalar_one_or_none.return_value = rider

    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            order_result,
            rider_permission_result,
            rider_result,
        ]
    )

    with pytest.raises(AppError) as exc:
        await change_order_status(
            session=session,
            order_id=1,
            new_status=OrderStatus.DELIVERED,
            actor=actor,
        )

    assert exc.value.status_code == 409
    assert exc.value.code == "RIDER_CAPACITY_INCONSISTENT"
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_order_rolls_back_when_flush_fails():
    restaurant = SimpleNamespace(
        id=1,
        is_open=True,
    )

    restaurant_result = MagicMock()
    restaurant_result.scalar_one_or_none.return_value = restaurant

    menu_item = SimpleNamespace(
        id=10,
        name="Test Pizza",
        price_paise=20000,
    )

    menu_result = MagicMock()
    menu_result.scalars.return_value.all.return_value = [menu_item]

    session = AsyncMock()
    session.add = MagicMock()
    session.execute = AsyncMock(side_effect=[restaurant_result, menu_result])
    session.flush.side_effect = RuntimeError("Database flush failed")

    payload = SimpleNamespace(
        restaurant_id=1,
        items=[SimpleNamespace(menu_item_id=10, quantity=1)],
        delivery_address="Ghaziabad",
        delivery_latitude=28.6000,
        delivery_longitude=77.4000,
    )

    customer = SimpleNamespace(id=2)

    with pytest.raises(RuntimeError, match="Database flush failed"):
        await create_order(
            session=session,
            payload=payload,
            customer=customer,
        )

    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_order_fails_when_restaurant_not_found(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="missing_restaurant_customer@example.com",
            full_name="Missing Restaurant Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        session.add(customer)
        await session.commit()

        payload = OrderCreate(
            restaurant_id=999999,
            items=[{"menu_item_id": 1, "quantity": 1}],
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )

        with pytest.raises(AppError) as exc:
            await create_order(session, payload, customer)

        assert exc.value.status_code == 404
        assert exc.value.code == "RESTAURANT_NOT_FOUND"

@pytest.mark.asyncio
async def test_paid_order_cannot_be_cancelled_without_refund(app):
    async with app.state.session_factory() as session:
        customer = User(
            email="paid_cancel_customer@example.com",
            full_name="Paid Cancel Customer",
            password_hash="hashed_password",
            role=Role.CUSTOMER,
        )
        owner = User(
            email="paid_cancel_owner@example.com",
            full_name="Paid Cancel Owner",
            password_hash="hashed_password",
            role=Role.RESTAURANT,
        )

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Paid Cancel Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )
        session.add(restaurant)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PLACED,
            total_amount_paise=50000,
            delivery_address="Ghaziabad",
            delivery_latitude=28.6000,
            delivery_longitude=77.4000,
        )
        session.add(order)
        await session.flush()

        payment = Payment(
            order_id=order.id,
            provider="mock",
            provider_payment_id="paid_cancel_test_001",
            amount_paise=50000,
            status=PaymentStatus.SUCCEEDED,
        )
        session.add(payment)
        await session.commit()

        with pytest.raises(AppError) as exc_info:
            await change_order_status(
                session=session,
                order_id=order.id,
                new_status=OrderStatus.CANCELLED,
                actor=customer,
            )

        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "REFUND_REQUIRED"

        await session.refresh(order)
        assert order.status == OrderStatus.PLACED