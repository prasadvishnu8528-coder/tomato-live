from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy.exc import IntegrityError

from app.models import Order, Restaurant, Rider, RiderOffer, User
from app.models.enums import OfferStatus, Role


def make_user(name: str, role: Role) -> User:
    return User(
        email=f"{name}@example.com", full_name=name, password_hash="x", role=role
    )


async def test_rider_cannot_exceed_capacity(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        user = make_user("rider", Role.RIDER)
        session.add(user)
        await session.flush()
        session.add(Rider(user_id=user.id, capacity=1, active_orders=2))
        with pytest.raises(IntegrityError, match="within_capacity"):
            await session.commit()


async def test_order_cannot_be_accepted_twice(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        users = [
            make_user(n, r)
            for n, r in (
                ("c", Role.CUSTOMER),
                ("o", Role.RESTAURANT),
                ("r1", Role.RIDER),
                ("r2", Role.RIDER),
            )
        ]
        session.add_all(users)
        await session.flush()
        shop = Restaurant(
            owner_id=users[1].id, name="A", address="B", latitude=28.6, longitude=77.4
        )
        riders = [Rider(user_id=users[2].id), Rider(user_id=users[3].id)]
        session.add_all([shop, *riders])
        await session.flush()
        order = Order(
            customer_id=users[0].id,
            restaurant_id=shop.id,
            total_amount_paise=100,
            delivery_address="C",
            delivery_latitude=28.6,
            delivery_longitude=77.4,
        )
        session.add(order)
        await session.flush()
        expires = datetime.now(UTC) + timedelta(seconds=30)
        session.add_all(
            [
                RiderOffer(
                    order_id=order.id,
                    rider_id=r.id,
                    status=OfferStatus.ACCEPTED,
                    expires_at=expires,
                )
                for r in riders
            ]
        )
        with pytest.raises(IntegrityError, match="uq_rider_offers_accepted_order"):
            await session.commit()
