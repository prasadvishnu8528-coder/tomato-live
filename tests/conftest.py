
import os
import secrets
from collections.abc import AsyncIterator

from dotenv import load_dotenv

load_dotenv(".env", override=True)

_db = os.environ.get("TEST_DATABASE_URL", "")

from sqlalchemy.engine import make_url

if not _db or not (make_url(_db).database or "").endswith("_test"):
    raise RuntimeError(
        "Set TEST_DATABASE_URL to a database whose name ends in _test"
    )

os.environ["DATABASE_URL"] = _db
os.environ["REDIS_URL"] = os.environ.get(
    "TEST_REDIS_URL",
    "redis://localhost:6379/15",
)
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)

from app.core.config import get_settings

get_settings.cache_clear()

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.api.dependencies import require_roles
from app.main import create_app
from app.models import User
from app.models.enums import Role
from app.schemas.user import UserRead


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
async def app() -> AsyncIterator[FastAPI]:
    application = create_app()

    @application.get("/_test/rider", response_model=UserRead)
    async def rider_only(user: User = Depends(require_roles(Role.RIDER))) -> User:
        return user

    async with application.router.lifespan_context(application):
        async with application.state.engine.begin() as connection:
            await connection.execute(
                text("TRUNCATE users RESTART IDENTITY CASCADE")
            )
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as http:
        yield http

