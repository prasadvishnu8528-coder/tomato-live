import asyncio
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select

import app.services.notification_service as notifications
import app.services.rider_offer_service as offers
import app.workers.rider_assignment_worker as worker
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_access_token, verify_password
from app.models import MenuItem, Order, Restaurant, Rider, RiderOffer, User
from app.models.enums import OfferStatus, OrderStatus, RiderStatus, Role
from app.services.order_service import create_order
from app.services.rider_location import update_rider_location


async def seed(app: FastAPI, orders: int = 1, capacity: int = 1) -> SimpleNamespace:
    async with app.state.session_factory() as session:
        people = [
            User(email=f"{name}@example.com", full_name=name, password_hash="x", role=role)
            for name, role in (
                ("customer", Role.CUSTOMER),
                ("owner", Role.RESTAURANT),
                ("rider", Role.RIDER),
            )
        ]
        session.add_all(people)
        await session.flush()
        customer, owner, rider_user = people
        shop = Restaurant(
            owner_id=owner.id, name="Shop", address="Street", latitude=28.6, longitude=77.4
        )
        rider = Rider(user_id=rider_user.id, status=RiderStatus.AVAILABLE, capacity=capacity)
        session.add_all([shop, rider])
        await session.flush()
        rows = [
            Order(
                customer_id=customer.id,
                restaurant_id=shop.id,
                status=OrderStatus.ACCEPTED,
                total_amount_paise=100,
                delivery_address="Address",
                delivery_latitude=28.6,
                delivery_longitude=77.4,
            )
            for _ in range(orders)
        ]
        session.add_all(rows)
        item = MenuItem(restaurant_id=shop.id, name="Dosa", price_paise=100)
        session.add(item)
        await session.commit()
        return SimpleNamespace(
            customer=customer,
            rider_user=rider_user,
            rider=rider,
            shop=shop,
            item=item,
            order_ids=[row.id for row in rows],
        )


async def add_offers(app: FastAPI, data: SimpleNamespace) -> list[int]:
    async with app.state.session_factory() as session:
        rows = [
            RiderOffer(
                order_id=order_id,
                rider_id=data.rider.id,
                expires_at=datetime.now(UTC) + timedelta(seconds=30),
            )
            for order_id in data.order_ids
        ]
        session.add_all(rows)
        await session.commit()
        return [row.id for row in rows]


@pytest.mark.parametrize("capacity", [1, 2])
async def test_concurrent_accepts_count_every_order(app: FastAPI, capacity: int) -> None:
    data = await seed(app, orders=2, capacity=capacity)
    offer_ids = await add_offers(app, data)

    async def accept(offer_id: int) -> str:
        async with app.state.session_factory() as session:
            try:
                await offers.accept_rider_offer(session, offer_id, data.rider_user)
            except AppError as exc:
                return exc.code
            return "OK"

    # Hold the rider row so that both requests are in flight at the same time.
    async with app.state.session_factory() as blocker:
        await blocker.execute(
            select(Rider).where(Rider.id == data.rider.id).with_for_update()
        )
        tasks = [asyncio.create_task(accept(offer_id)) for offer_id in offer_ids]
        await asyncio.sleep(0.5)
        await blocker.rollback()
    results = await asyncio.gather(*tasks)

    async with app.state.session_factory() as session:
        rider = await session.get(Rider, data.rider.id)
        assigned = await session.scalar(
            select(func.count()).select_from(Order).where(Order.rider_id == rider.id)
        )
    assert results.count("OK") == capacity
    assert assigned == capacity
    assert rider.active_orders == assigned


async def test_concurrent_same_key_returns_one_order(app: FastAPI) -> None:
    data = await seed(app, orders=0)
    token = create_access_token(data.customer.id, get_settings())
    body = {
        "restaurant_id": data.shop.id,
        "items": [{"menu_item_id": data.item.id, "quantity": 1}],
        "delivery_address": "Some address",
        "delivery_latitude": 28.6,
        "delivery_longitude": 77.4,
    }
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "same-key-123"}
    both_checked = asyncio.Barrier(2)
    factory = app.state.session_factory

    async def place() -> int:
        async with factory() as session:
            customer = await session.get(User, data.customer.id)
            original = session.flush

            async def flush_after_both_checked() -> None:
                await both_checked.wait()
                await original()

            session.flush = flush_after_both_checked
            order = await create_order(
                session,
                SimpleNamespace(
                    **{**body, "items": [SimpleNamespace(**body["items"][0])]}
                ),
                customer,
                headers["Idempotency-Key"],
            )
            return order.id

    first, second = await asyncio.wait_for(asyncio.gather(place(), place()), 10)
    assert first == second


async def test_publish_failure_keeps_committed_offer(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = await seed(app)
    redis = app.state.redis
    await redis.flushdb()
    await update_rider_location(redis, data.rider.id, 28.6, 77.4)
    monkeypatch.setattr(
        offers,
        "publish_rider_notification",
        AsyncMock(side_effect=ConnectionError("redis down")),
    )
    async with app.state.session_factory() as session:
        offer = await offers.create_next_rider_offer(session, redis, data.order_ids[0])
    assert offer is not None and offer.status == OfferStatus.PENDING


async def test_unassignable_orders_do_not_starve_newer_ones(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = await seed(app, orders=3)
    seen: list[int] = []

    async def never_assign(session, redis, order_id):
        seen.append(order_id)

    original_wait_for = asyncio.wait_for
    cycles = 0
    events: list[asyncio.Event] = []

    class Event(asyncio.Event):
        def __init__(self) -> None:
            super().__init__()
            events.append(self)

    async def fast_wait_for(awaitable, timeout):
        nonlocal cycles
        if timeout == worker.POLL_INTERVAL_SECONDS:
            awaitable.close()
            cycles += 1
            if cycles == 3:
                events[0].set()
            raise TimeoutError
        return await original_wait_for(awaitable, timeout)

    monkeypatch.setattr(worker, "BATCH_SIZE", 2)
    monkeypatch.setattr(worker, "create_next_rider_offer", never_assign)
    monkeypatch.setattr(worker.asyncio, "Event", Event)
    monkeypatch.setattr(worker.asyncio, "wait_for", fast_wait_for)
    await worker.run_worker()

    assert set(seen) == set(data.order_ids)


async def test_stalled_worker_stops_heartbeating(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = AsyncMock()
    stop = asyncio.Event()
    monkeypatch.setattr(worker, "HEARTBEAT_INTERVAL_SECONDS", 0.01)
    task = asyncio.create_task(
        worker.heartbeat_loop(redis, stop, last_progress=lambda: float("-inf"))
    )
    await asyncio.sleep(0.05)
    stop.set()
    await task
    redis.set.assert_not_awaited()


class SlowSocket:
    async def accept(self) -> None: ...

    async def close(self, code: int = 1000) -> None: ...

    async def send_json(self, message: dict) -> None:
        await asyncio.sleep(60)


class BrokenSocket(SlowSocket):
    async def send_json(self, message: dict) -> None:
        raise OSError("connection reset")


@pytest.mark.parametrize("socket_type", [SlowSocket, BrokenSocket])
async def test_bad_socket_cannot_stall_notifications(
    socket_type: type[SlowSocket], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(notifications, "SEND_TIMEOUT_SECONDS", 0.05, raising=False)
    manager = notifications.RiderNotificationManager()
    await manager.connect(1, socket_type())
    assert await asyncio.wait_for(manager.send_to_rider(1, {}), 1) is False
    assert 1 not in manager.connections


@pytest.mark.parametrize("status", [OrderStatus.DELIVERED, OrderStatus.CANCELLED])
async def test_tracking_ends_with_the_order(
    app: FastAPI, client: AsyncClient, status: OrderStatus
) -> None:
    data = await seed(app)
    async with app.state.session_factory() as session:
        order = await session.get(Order, data.order_ids[0])
        order.status, order.rider_id = status, data.rider.id
        await session.commit()
    await update_rider_location(app.state.redis, data.rider.id, 28.6, 77.4)
    token = create_access_token(data.customer.id, get_settings())
    response = await client.get(
        f"/api/orders/{data.order_ids[0]}/tracking",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TRACKING_ENDED"


def test_websocket_token_is_redacted_from_logs(caplog: pytest.LogCaptureFixture) -> None:
    secret = "header.payload.signature"
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        logging.getLogger("uvicorn.error").info(
            '%s - "WebSocket %s" [accepted]', "client", f"/api/riders/ws?token={secret}"
        )
    assert secret not in caplog.text
    assert "token=[redacted]" in caplog.text


def test_unreadable_password_hash_is_a_failed_login() -> None:
    assert verify_password("password1", "not-a-hash") is False


async def test_database_errors_hide_bound_values(app: FastAPI) -> None:
    assert app.state.engine.sync_engine.hide_parameters is True
