from unittest.mock import AsyncMock

import pytest

from app.core.rate_limit import RATE_LIMIT_SCRIPT


@pytest.mark.parametrize(
    ("path", "method", "limit"),
    [
        ("/api/auth/login", "post", 10),
        ("/api/auth/register", "post", 5),
        ("/api/nonexistent", "get", 120),
    ],
)
async def test_rate_limit_exceeded(
    app,
    client,
    monkeypatch,
    path,
    method,
    limit,
):
    monkeypatch.setattr(
        app.state.redis,
        "eval",
        AsyncMock(return_value=[limit + 1, 60]),
    )

    response = (
        await getattr(client, method)(path, json={})
        if method == "post"
        else await client.get(path)
    )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert response.headers["X-RateLimit-Limit"] == str(limit)
    assert response.headers["Retry-After"] == "60"


async def test_rate_limit_allows_request(
    app,
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        app.state.redis,
        "eval",
        AsyncMock(return_value=[1, 60]),
    )

    response = await client.get("/api/nonexistent")

    # Request passes the limiter and reaches routing.
    assert response.status_code == 404
    assert response.headers["X-RateLimit-Limit"] == "120"
    assert response.headers["X-RateLimit-Remaining"] == "119"


async def test_rate_limit_returns_503_when_redis_fails(
    app,
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        app.state.redis,
        "eval",
        AsyncMock(side_effect=ConnectionError("Redis unavailable")),
    )

    response = await client.get("/api/nonexistent")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "RATE_LIMIT_UNAVAILABLE"


async def test_real_redis_rate_limit_counter(app):
    redis = app.state.redis

    key = "rate_limit_test:integration"

    await redis.delete(key)

    try:
        first = await redis.eval(
            RATE_LIMIT_SCRIPT,
            1,
            key,
            60,
        )

        second = await redis.eval(
            RATE_LIMIT_SCRIPT,
            1,
            key,
            60,
        )

        assert int(first[0]) == 1
        assert int(second[0]) == 2

        ttl = await redis.ttl(key)
        assert 0 < ttl <= 60

    finally:
        await redis.delete(key)
