
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.eval import router as eval_router
from app.api.health import router as health_router
from app.api.menu import router as menu_router
from app.api.orders import router as orders_router
from app.api.payments import router as payments_router
from app.api.restaurants import router as restaurants_router
from app.api.riders import router as riders_router
from app.api.support import router as support_router
from app.core.config import get_settings
from app.core.database import (
    check_database,
    create_engine,
    create_session_factory,
)
from app.core.errors import register_error_handlers
from app.core.log_redaction import install_token_redaction
from app.core.rate_limit import RedisRateLimitMiddleware
from app.core.redis import create_redis
from app.services.notification_service import (
    listen_for_rider_notifications,
    publish_rider_notification,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    engine = create_engine(settings.database_url)
    redis = create_redis(settings.redis_url)

    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = redis
    app.state.publish_rider_notification = publish_rider_notification

    notification_task = None

    try:
        await check_database(engine)
        await redis.ping()

        notification_task = asyncio.create_task(
            listen_for_rider_notifications(redis)
        )

        # Give the notification listener an execution opportunity.
        await asyncio.sleep(0)

        if notification_task.done():
            await notification_task

        yield

    finally:
        if notification_task is not None:
            notification_task.cancel()
            await asyncio.gather(
                notification_task,
                return_exceptions=True,
            )

        try:
            await redis.aclose()
        finally:
            await engine.dispose()



def create_app() -> FastAPI:
    install_token_redaction()

    app = FastAPI(
        title=get_settings().app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(RedisRateLimitMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://tomato-live-frontend-s1oa.onrender.com",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(eval_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(orders_router, prefix="/api")
    app.include_router(restaurants_router, prefix="/api")
    app.include_router(payments_router, prefix="/api")
    app.include_router(support_router, prefix="/api")
    app.include_router(riders_router, prefix="/api")
    app.include_router(menu_router, prefix="/api")

    return app


app = create_app()
