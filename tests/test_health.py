from fastapi import FastAPI
from httpx import AsyncClient

from app.core.redis import create_redis


async def test_health_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "status": "ok",
        "database": "up",
        "redis": "up",
    }


async def test_health_reports_redis_down(app: FastAPI, client: AsyncClient) -> None:
    await app.state.redis.aclose()
    app.state.redis = create_redis("redis://localhost:1/0")  # nothing listens here
    response = await client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["details"] == [
        {"service": "redis", "status": "down"}
    ]


async def test_not_found_uses_error_format(client: AsyncClient) -> None:
    response = await client.get("/missing")
    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "NOT_FOUND", "message": "Not Found", "details": []},
    }


async def test_docs(client: AsyncClient) -> None:
    assert (await client.get("/docs")).status_code == 200
    assert "/health" in (await client.get("/openapi.json")).json()["paths"]
