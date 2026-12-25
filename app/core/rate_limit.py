
import logging
import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.errors import error_response

logger = logging.getLogger(__name__)

RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""

GENERAL_LIMIT = 120
LOGIN_LIMIT = 10
REGISTER_LIMIT = 5
WINDOW_SECONDS = 60


class RedisRateLimitMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):

        path = request.url.path

        if path in ("/health", "/api/health"):
            return await call_next(request)

        if not path.startswith("/api/"):
            return await call_next(request)

        client_ip = (
            request.client.host
            if request.client
            else "unknown"
        )

        limit = GENERAL_LIMIT
        bucket = "api"

        if path == "/api/auth/login":
            limit = LOGIN_LIMIT
            bucket = "login"

        elif path == "/api/auth/register":
            limit = REGISTER_LIMIT
            bucket = "register"

        current_window = int(time.time() // WINDOW_SECONDS)

        key = (
            f"rate_limit:{bucket}:{client_ip}:"
            f"{current_window}"
        )

        try:
            result = await request.app.state.redis.eval(
                RATE_LIMIT_SCRIPT,
                1,
                key,
                WINDOW_SECONDS,
            )

            count = int(result[0])
            ttl = max(int(result[1]), 1)

        except Exception:
            logger.exception("Rate limiter Redis operation failed")

            return error_response(
                503,
                "RATE_LIMIT_UNAVAILABLE",
                "Request service is temporarily unavailable",
                headers={"Retry-After": "5"},
            )

        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(max(limit - count, 0)),
        }

        if count > limit:
            headers["Retry-After"] = str(ttl)

            return error_response(
                429,
                "RATE_LIMIT_EXCEEDED",
                "Too many requests. Please try again later.",
                headers=headers,
            )

        response = await call_next(request)

        response.headers.update(headers)

        return response
