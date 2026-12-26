import asyncio
import logging
import signal
import time

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.redis import create_redis
from app.models.order import Order
from app.services.rider_offer_service import (
    RIDER_ASSIGNABLE_ORDER_STATUSES,
    create_next_rider_offer,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5
BATCH_SIZE = 100

HEARTBEAT_KEY = "health:rider_assignment_worker"
HEARTBEAT_INTERVAL_SECONDS = 15
HEARTBEAT_TTL_SECONDS = 45
STALL_LIMIT_SECONDS = 60


async def heartbeat_loop(redis, stop_event, last_progress=None):
    while not stop_event.is_set():
        stalled = (
            last_progress is not None
            and time.monotonic() - last_progress() > STALL_LIMIT_SECONDS
        )

        try:
            if stalled:
                logger.error("Worker is stalled; withholding heartbeat")
            else:
                await redis.set(
                    HEARTBEAT_KEY,
                    "ok",
                    ex=HEARTBEAT_TTL_SECONDS,
                )
        except Exception:
            logger.exception("Worker heartbeat update failed")

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=HEARTBEAT_INTERVAL_SECONDS,
            )
        except TimeoutError:
            pass


async def run_worker():
    settings = get_settings()

    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    redis = create_redis(settings.redis_url)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            logger.warning("Signal handlers are unavailable on this platform")

    logger.info("Rider offer worker started")

    progress = time.monotonic()
    last_order_id = 0  # paging cursor, so old stuck orders cannot hide new ones

    heartbeat_task = asyncio.create_task(
        heartbeat_loop(redis, stop_event, lambda: progress)
    )

    try:
        while not stop_event.is_set():
            progress = time.monotonic()

            try:
                async with session_factory() as session:
                    result = await session.execute(
                        select(Order.id)
                        .where(
                            Order.status.in_(RIDER_ASSIGNABLE_ORDER_STATUSES),
                            Order.rider_id.is_(None),
                            Order.id > last_order_id,
                        )
                        .order_by(Order.id.asc())
                        .limit(BATCH_SIZE)
                    )

                    order_ids = list(result.scalars().all())

                last_order_id = (
                    order_ids[-1] if len(order_ids) == BATCH_SIZE else 0
                )

                for order_id in order_ids:
                    if stop_event.is_set():
                        break

                    progress = time.monotonic()

                    try:
                        async with session_factory() as session:
                            offer = await create_next_rider_offer(
                                session=session,
                                redis=redis,
                                order_id=order_id,
                            )

                        if offer is not None:
                            logger.info(
                                "Offer %s created for order %s and rider %s",
                                offer.id,
                                order_id,
                                offer.rider_id,
                            )

                    except Exception:
                        logger.exception(
                            "Rider offer creation failed for order %s",
                            order_id,
                        )

            except Exception:
                logger.exception("Worker polling cycle failed")

            if not stop_event.is_set():
                try:
                    await asyncio.wait_for(
                        stop_event.wait(),
                        timeout=POLL_INTERVAL_SECONDS,
                    )
                except TimeoutError:
                    pass

    finally:
        logger.info("Rider offer worker shutting down")

        stop_event.set()
        heartbeat_task.cancel()

        await asyncio.gather(
            heartbeat_task,
            return_exceptions=True,
        )

        try:
            await redis.delete(HEARTBEAT_KEY)
        except Exception:
            logger.exception("Could not delete worker heartbeat")

        await redis.aclose()
        await engine.dispose()

        logger.info("Rider offer worker stopped")


if __name__ == "__main__":
    asyncio.run(run_worker())
