from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.dependencies import get_check_health
from backend.api.schemas.health import HealthResponse
from backend.application.health import CheckHealth

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def health_check(
    check_health: Annotated[CheckHealth, Depends(get_check_health)],
    response: Response,
) -> HealthResponse:
    report = await check_health.execute()
    if not report.is_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse.from_report(report)
