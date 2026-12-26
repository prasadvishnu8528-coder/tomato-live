from fastapi import APIRouter, Request

from app.schemas.error import ErrorResponse
from app.schemas.health import HealthResponse
from app.services.health_service import check_health

router = APIRouter(tags=["health"])


@router.get(
    "/health", response_model=HealthResponse, responses={503: {"model": ErrorResponse}}
)
async def health(request: Request) -> HealthResponse:
    return await check_health(request.app.state.engine, request.app.state.redis)
