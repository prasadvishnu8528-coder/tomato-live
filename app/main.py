from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.menu import router as menu_router
from app.api.orders import router as orders_router
from app.api.payments import router as payments_router
from app.api.restaurants import router as restaurants_router
from app.api.riders import router as riders_router
from app.core.config import get_settings
from app.core.database import (
    check_database,
    create_engine,
    create_session_factory,
)
from app.core.errors import register_error_handlers
from app.core.rate_limit import RedisRateLimitMiddleware
from app.core.redis import create_redis


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    engine = create_engine(settings.database_url)
    redis = create_redis(settings.redis_url)

    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = redis

    try:
        await check_database(engine)
        await redis.ping()

        yield
    finally:
        try:
            await redis.aclose()
        finally:
            await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=get_settings().app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(RedisRateLimitMiddleware)

    register_error_handlers(app)

    app.include_router(health_router)
    app.include_router(auth_router, prefix="/api")
    app.include_router(orders_router, prefix="/api")
    app.include_router(restaurants_router, prefix="/api")
    app.include_router(payments_router, prefix="/api")
    app.include_router(riders_router, prefix="/api")
    app.include_router(menu_router, prefix="/api")

    return app


app = create_app()
