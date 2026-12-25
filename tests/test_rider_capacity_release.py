
from fastapi import FastAPI

from app.models import Order, Restaurant, Rider, User
from app.models.enums import OrderStatus, Role, RiderStatus
from app.services.order_service import change_order_status


def make_user(name: str, role: Role) -> User:
    return User(
        email=f"{name}@example.com",
        full_name=name,
        password_hash="test-password",
        role=role,
    )


async def create_test_order(app: FastAPI, status: OrderStatus):
    async with app.state.session_factory() as session:
        customer = make_user("customer", Role.CUSTOMER)
        owner = make_user("owner", Role.RESTAURANT)
        rider_user = make_user("rider", Role.RIDER)

        session.add_all([customer, owner, rider_user])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Test Restaurant",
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
            delivery_latitude=28.6100,
            delivery_longitude=77.4100,
            status=status,
        )

        session.add(order)
        await session.commit()

        return order.id, rider.id, customer.id, rider_user.id


async def test_releases_capacity_when_order_delivered(app: FastAPI) -> None:
    order_id, rider_id, _, rider_user_id = await create_test_order(
        app, OrderStatus.PICKED_UP
    )

    async with app.state.session_factory() as session:
        rider_user = await session.get(User, rider_user_id)

        await change_order_status(
            session=session,
            order_id=order_id,
            new_status=OrderStatus.DELIVERED,
            actor=rider_user,
        )

    async with app.state.session_factory() as session:
        rider = await session.get(Rider, rider_id)
        order = await session.get(Order, order_id)

        assert order.status == OrderStatus.DELIVERED
        assert rider.active_orders == 0


async def test_releases_capacity_when_order_cancelled(app: FastAPI) -> None:
    order_id, rider_id, customer_id, _ = await create_test_order(
        app, OrderStatus.PLACED
    )

    async with app.state.session_factory() as session:
        customer = await session.get(User, customer_id)

        await change_order_status(
            session=session,
            order_id=order_id,
            new_status=OrderStatus.CANCELLED,
            actor=customer,
        )

    async with app.state.session_factory() as session:
        rider = await session.get(Rider, rider_id)
        order = await session.get(Order, order_id)

        assert order.status == OrderStatus.CANCELLED
        assert rider.active_orders == 0


async def test_unassigned_order_cancellation_does_not_change_capacity(
    app: FastAPI,
) -> None:
    async with app.state.session_factory() as session:
        customer = make_user("unassigned_customer", Role.CUSTOMER)
        owner = make_user("unassigned_owner", Role.RESTAURANT)

        session.add_all([customer, owner])
        await session.flush()

        restaurant = Restaurant(
            owner_id=owner.id,
            name="Unassigned Test Restaurant",
            address="Ghaziabad",
            latitude=28.6000,
            longitude=77.4000,
        )

        order = Order(
            customer_id=customer.id,
            restaurant_id=restaurant.id,
            rider_id=None,
            total_amount_paise=50000,
            delivery_address="Test Address",
            delivery_latitude=28.6100,
            delivery_longitude=77.4100,
            status=OrderStatus.PLACED,
        )

        session.add(restaurant)
        await session.flush()

        order.restaurant_id = restaurant.id

        session.add(order)
        await session.commit()

        order_id = order.id
        customer_id = customer.id

    async with app.state.session_factory() as session:
        customer = await session.get(User, customer_id)

        await change_order_status(
            session=session,
            order_id=order_id,
            new_status=OrderStatus.CANCELLED,
            actor=customer,
        )

    async with app.state.session_factory() as session:
        order = await session.get(Order, order_id)

        assert order.status == OrderStatus.CANCELLED
        assert order.rider_id is None

