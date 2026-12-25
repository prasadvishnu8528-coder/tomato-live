import asyncio

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.redis import create_redis
from app.services.rider_assignment import assign_nearest_rider


async def main():
    settings = get_settings()

    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    redis = create_redis(settings.redis_url)

    try:
        async with session_factory() as session:
            rider_id = await assign_nearest_rider(
                session,
                redis,
                7,
            )

            print("Assigned Rider ID:", rider_id)

    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())