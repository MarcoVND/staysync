from fastapi import APIRouter, FastAPI

from backend.api.error_handlers import register_error_handlers
from backend.api.routers import auth, health
from backend.infrastructure.version import get_application_version

API_PREFIX = "/api"


def create_api_router() -> APIRouter:
    """Hotels API. The platform API will live under `/api/plataforma`."""
    api_router = APIRouter(prefix=API_PREFIX)
    api_router.include_router(health.router)
    api_router.include_router(auth.router)
    return api_router


def create_app() -> FastAPI:
    application = FastAPI(
        title="StaySync API",
        version=get_application_version(),
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    register_error_handlers(application)
    application.include_router(create_api_router())
    return application


app = create_app()
