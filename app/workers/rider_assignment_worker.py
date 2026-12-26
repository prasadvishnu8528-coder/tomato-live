import asyncio
import logging
import signal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.redis import create_redis
from app.models.enums import OrderStatus
from app.models.order import Order
from app.services.rider_offer_service import create_next_rider_offer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5
BATCH_SIZE = 100

HEARTBEAT_KEY = "health:rider_assignment_worker"
HEARTBEAT_INTERVAL_SECONDS = 15
HEARTBEAT_TTL_SECONDS = 45


async def heartbeat_loop(redis, stop_event):
    while not stop_event.is_set():
        try:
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

    heartbeat_task = asyncio.create_task(heartbeat_loop(redis, stop_event))

    try:
        while not stop_event.is_set():
            try:
                async with session_factory() as session:
                    result = await session.execute(
                        select(Order.id)
                        .where(
                            Order.status == OrderStatus.PLACED,
                            Order.rider_id.is_(None),
                        )
                        .order_by(Order.created_at.asc())
                        .limit(BATCH_SIZE)
                    )

                    order_ids = list(result.scalars().all())

                for order_id in order_ids:
                    if stop_event.is_set():
                        break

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
