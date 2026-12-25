import asyncio
import logging

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import check_database
from app.core.errors import AppError
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)


async def check_health(engine: AsyncEngine, redis: Redis) -> HealthResponse:
    results = await asyncio.gather(
        asyncio.wait_for(check_database(engine), timeout=6),
        asyncio.wait_for(redis.ping(), timeout=3),
        return_exceptions=True,
    )
    down: list[dict[str, str]] = []
    for name, result in zip(("database", "redis"), results):
        if isinstance(result, BaseException):
            logger.error("%s health check failed: %r", name, result)
            down.append({"service": name, "status": "down"})
    if down:
        raise AppError(503, "SERVICE_UNAVAILABLE", "A dependency is unavailable", down)
    return HealthResponse()
