"""Offer and worker behaviour against real PostgreSQL and Redis."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

import app.services.rider_offer_service as offers
import app.workers.rider_assignment_worker as worker
from app.core.errors import AppError
from app.models import Order, Rider, RiderOffer
from app.models.enums import OfferStatus, OrderStatus, RiderStatus
from app.services.rider_location import update_rider_location
from tests.test_audit_fixes import add_offers, seed


@pytest.fixture(autouse=True)
async def clean_redis(app: FastAPI) -> None:
    await app.state.redis.flushdb()


async def fetch(app: FastAPI, model, key):
    async with app.state.session_factory() as session:
        return await session.get(model, key)


async def change(app: FastAPI, model, key, **values) -> None:
    async with app.state.session_factory() as session:
        row = await session.get(model, key)
        for name, value in values.items():
            setattr(row, name, value)
        await session.commit()


async def act(app: FastAPI, action, offer_id: int, user):
    async with app.state.session_factory() as session:
        return await action(session, offer_id, user)


async def create(app: FastAPI, order_id: int):
    async with app.state.session_factory() as session:
        return await offers.create_next_rider_offer(session, app.state.redis, order_id)


async def nearby(app: FastAPI, rider_id: int) -> None:
    await update_rider_location(app.state.redis, rider_id, 28.6, 77.4)


async def test_accept_assigns_order_and_reserves_capacity(app: FastAPI) -> None:
    data = await seed(app)
    [offer_id] = await add_offers(app, data)
    offer = await act(app, offers.accept_rider_offer, offer_id, data.rider_user)
    assert offer.status == OfferStatus.ACCEPTED
    assert (await fetch(app, Order, data.order_ids[0])).rider_id == data.rider.id
    assert (await fetch(app, Rider, data.rider.id)).active_orders == 1


async def test_double_accept_reserves_capacity_once(app: FastAPI) -> None:
    data = await seed(app, capacity=2)
    [offer_id] = await add_offers(app, data)
    results = await asyncio.gather(
        act(app, offers.accept_rider_offer, offer_id, data.rider_user),
        act(app, offers.accept_rider_offer, offer_id, data.rider_user),
        return_exceptions=True,
    )
    codes = [r.code for r in results if isinstance(r, AppError)]
    assert codes == ["OFFER_NOT_PENDING"]
    assert (await fetch(app, Rider, data.rider.id)).active_orders == 1


@pytest.mark.parametrize("action", [offers.accept_rider_offer, offers.reject_rider_offer])
async def test_only_the_owning_rider_can_act(app: FastAPI, action) -> None:
    data = await seed(app)
    [offer_id] = await add_offers(app, data)
    with pytest.raises(AppError) as caught:
        await act(app, action, offer_id, data.customer)
    assert caught.value.status_code == 403
    assert (await fetch(app, RiderOffer, offer_id)).status == OfferStatus.PENDING


@pytest.mark.parametrize("action", [offers.accept_rider_offer, offers.reject_rider_offer])
async def test_unknown_offer_is_not_found(app: FastAPI, action) -> None:
    data = await seed(app)
    with pytest.raises(AppError) as caught:
        await act(app, action, 999_999, data.rider_user)
    assert caught.value.code == "OFFER_NOT_FOUND"


async def test_reject_is_final(app: FastAPI) -> None:
    data = await seed(app)
    [offer_id] = await add_offers(app, data)
    offer = await act(app, offers.reject_rider_offer, offer_id, data.rider_user)
    assert offer.status == OfferStatus.REJECTED
    for action in (offers.accept_rider_offer, offers.reject_rider_offer):
        with pytest.raises(AppError) as caught:
            await act(app, action, offer_id, data.rider_user)
        assert caught.value.code == "OFFER_NOT_PENDING"


@pytest.mark.parametrize(
    ("model", "values", "code"),
    [
        (RiderOffer, {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}, "OFFER_EXPIRED"),
        (Order, {"status": OrderStatus.CANCELLED}, "ORDER_UNAVAILABLE"),
        (Rider, {"status": RiderStatus.OFFLINE}, "RIDER_UNAVAILABLE"),
    ],
)
async def test_unusable_offer_is_expired(app: FastAPI, model, values, code) -> None:
    data = await seed(app)
    [offer_id] = await add_offers(app, data)
    keys = {RiderOffer: offer_id, Order: data.order_ids[0], Rider: data.rider.id}
    await change(app, model, keys[model], **values)
    with pytest.raises(AppError) as caught:
        await act(app, offers.accept_rider_offer, offer_id, data.rider_user)
    assert caught.value.code == code
    assert (await fetch(app, RiderOffer, offer_id)).status == OfferStatus.EXPIRED


async def test_create_offers_nearest_rider_once(app: FastAPI) -> None:
    data = await seed(app)
    await nearby(app, data.rider.id)
    offer = await create(app, data.order_ids[0])
    assert offer.rider_id == data.rider.id
    assert await create(app, data.order_ids[0]) is None  # still pending
    await change(app, RiderOffer, offer.id, expires_at=datetime.now(UTC))
    assert await create(app, data.order_ids[0]) is None  # rider already tried
    assert (await fetch(app, RiderOffer, offer.id)).status == OfferStatus.EXPIRED


async def test_parallel_workers_create_one_offer(app: FastAPI) -> None:
    data = await seed(app)
    await nearby(app, data.rider.id)
    results = await asyncio.gather(*(create(app, data.order_ids[0]) for _ in range(4)))
    assert sum(result is not None for result in results) == 1


@pytest.mark.parametrize("situation", ["missing", "cancelled", "nobody", "offline"])
async def test_create_returns_none_when_not_possible(
    app: FastAPI, situation: str
) -> None:
    data = await seed(app)
    order_id = data.order_ids[0]
    if situation != "nobody":
        await nearby(app, data.rider.id)
    if situation == "missing":
        order_id = 999_999
    if situation == "cancelled":
        await change(app, Order, order_id, status=OrderStatus.CANCELLED)
    if situation == "offline":
        await change(app, Rider, data.rider.id, status=RiderStatus.OFFLINE)
    assert await create(app, order_id) is None


async def test_create_propagates_redis_failure(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = await seed(app)
    monkeypatch.setattr(
        offers, "find_nearby_riders", AsyncMock(side_effect=ConnectionError)
    )
    with pytest.raises(ConnectionError):
        await create(app, data.order_ids[0])


@pytest.mark.parametrize("failing", ["poll", "order"])
async def test_worker_survives_failures(
    failing: str, monkeypatch: pytest.MonkeyPatch, app: FastAPI
) -> None:
    await seed(app, orders=2)
    calls: list[int] = []
    events: list[asyncio.Event] = []
    original_wait_for = asyncio.wait_for
    original_factory = worker.create_session_factory
    polls = 0

    class Event(asyncio.Event):
        def __init__(self) -> None:
            super().__init__()
            events.append(self)

    async def fast_wait_for(awaitable, timeout):
        nonlocal polls
        if timeout == worker.POLL_INTERVAL_SECONDS:
            awaitable.close()
            polls += 1
            if polls == 2:
                events[0].set()
            raise TimeoutError
        return await original_wait_for(awaitable, timeout)

    async def assign(session, redis, order_id):
        calls.append(order_id)
        if failing == "order" and len(calls) == 1:
            raise RuntimeError("boom")

    def flaky_factory(engine):
        real = original_factory(engine)
        used = 0

        def make():
            nonlocal used
            used += 1
            if failing == "poll" and used == 1:
                raise ConnectionError("database down")
            return real()

        return make

    monkeypatch.setattr(worker.asyncio, "Event", Event)
    monkeypatch.setattr(worker.asyncio, "wait_for", fast_wait_for)
    monkeypatch.setattr(worker, "create_next_rider_offer", assign)
    monkeypatch.setattr(worker, "create_session_factory", flaky_factory)
    await worker.run_worker()

    assert polls == 2
    assert len(calls) == (2 if failing == "poll" else 4)
