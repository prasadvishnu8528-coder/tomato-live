
import asyncio
from asyncio import events, timeout
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.workers.rider_assignment_worker as worker


class FakeResult:
    def __init__(self, order_ids):
        self.order_ids = order_ids

    def scalars(self):
        return self

    def all(self):
        return self.order_ids


class FakeSession:
    def __init__(self, order_ids=None, execute_error=None):
        self.order_ids = order_ids or []
        self.execute_error = execute_error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def execute(self, query):
        if self.execute_error:
            raise self.execute_error
        return FakeResult(self.order_ids)


@pytest.mark.asyncio
async def test_heartbeat_loop_updates_and_stops(monkeypatch):
    redis = AsyncMock()
    stop_event = asyncio.Event()
    original_wait_for = asyncio.wait_for

    async def fake_wait_for(awaitable, timeout):
        stop_event.set()
        return await original_wait_for(awaitable, timeout=1)

    monkeypatch.setattr(worker.asyncio, "wait_for", fake_wait_for)

    await worker.heartbeat_loop(redis, stop_event)

    redis.set.assert_awaited_once_with(
        worker.HEARTBEAT_KEY,
        "ok",
        ex=worker.HEARTBEAT_TTL_SECONDS,
    )


@pytest.mark.asyncio
async def test_heartbeat_loop_handles_redis_error(monkeypatch):
    redis = AsyncMock()
    redis.set.side_effect = RuntimeError("Redis unavailable")
    stop_event = asyncio.Event()
    original_wait_for = asyncio.wait_for

    async def fake_wait_for(awaitable, timeout):
        stop_event.set()
        return await original_wait_for(awaitable, timeout=1)

    monkeypatch.setattr(worker.asyncio, "wait_for", fake_wait_for)

    await worker.heartbeat_loop(redis, stop_event)

    redis.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_worker_assigns_orders_and_shuts_down(monkeypatch):
    engine = SimpleNamespace(dispose=AsyncMock())
    redis = AsyncMock()
    session = FakeSession(order_ids=[101, 102])

    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: SimpleNamespace(
            database_url="postgresql://test",
            redis_url="redis://test",
        ),
    )
    monkeypatch.setattr(worker, "create_engine", lambda url: engine)
    monkeypatch.setattr(
        worker,
        "create_session_factory",
        lambda engine: lambda: session,
    )
    monkeypatch.setattr(worker, "create_redis", lambda url: redis)

    assign = AsyncMock(side_effect=[7, None])
    monkeypatch.setattr(worker, "assign_nearest_rider", assign)

    original_wait_for = asyncio.wait_for

    async def fake_wait_for(awaitable, timeout):
        if timeout == worker.POLL_INTERVAL_SECONDS:
            # Stop after the first polling cycle.
            raise asyncio.TimeoutError

        return await original_wait_for(awaitable, timeout=timeout)

    monkeypatch.setattr(worker.asyncio, "wait_for", fake_wait_for)

    # Stop the worker after its first cycle.
    original_execute = session.execute

    async def execute_and_stop(query):
        result = await original_execute(query)
        # The worker will finish assigning both orders,
        # then the polling wait will stop it.
        return result

    monkeypatch.setattr(session, "execute", execute_and_stop)

    # The polling timeout sets the stop event through this wrapper.
    original_event = worker.asyncio.Event

    class TestEvent(original_event):
        def __init__(self):
            super().__init__()

        def is_set(self):
            return super().is_set()

    monkeypatch.setattr(worker.asyncio, "Event", TestEvent)

    # Stop on the first polling wait.
    async def stopping_wait_for(awaitable, timeout):
        if timeout == worker.POLL_INTERVAL_SECONDS:
            # Find the worker's stop event and signal it.
            # Raising TimeoutError lets the loop continue to its condition.
            raise asyncio.TimeoutError
        return await original_wait_for(awaitable, timeout=timeout)

    monkeypatch.setattr(worker.asyncio, "wait_for", stopping_wait_for)

    # Ensure the worker stops after processing the batch.
    original_assign = worker.assign_nearest_rider

    async def assign_and_stop(*args, **kwargs):
        result = await original_assign(*args, **kwargs)
        return result

    monkeypatch.setattr(worker, "assign_nearest_rider", assign_and_stop)

    # Use a controlled stop event.
    events = []

    class ControlledEvent(asyncio.Event):
        def __init__(self):
            super().__init__()
            events.append(self)

    monkeypatch.setattr(worker.asyncio, "Event", ControlledEvent)

    
    
    async def controlled_wait_for(awaitable, timeout):
        if timeout == worker.POLL_INTERVAL_SECONDS:
            events[0].set()
            return await original_wait_for(awaitable, timeout=timeout)

        return await original_wait_for(awaitable, timeout=timeout)



    monkeypatch.setattr(worker.asyncio, "wait_for", controlled_wait_for)

    await worker.run_worker()

    assert assign.await_count == 2
    redis.delete.assert_awaited_once_with(worker.HEARTBEAT_KEY)
    redis.aclose.assert_awaited_once()
    engine.dispose.assert_awaited_once()
