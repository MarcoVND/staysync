from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend.api.error_handlers import register_error_handlers
from backend.api.routers import (
    auth,
    availability,
    cash,
    extra_charges,
    guests,
    health,
    locations,
    panel,
    passwords,
    payments,
    policies,
    rates,
    reservations,
    room_types,
    rooms,
    seasons,
    users,
)
from backend.infrastructure.config import get_settings
from backend.infrastructure.version import get_application_version

API_PREFIX = "/api"


def create_api_router() -> APIRouter:
    """Hotels API. The platform API will live under `/api/plataforma`."""
    api_router = APIRouter(prefix=API_PREFIX)
    api_router.include_router(health.router)
    api_router.include_router(auth.router)
    api_router.include_router(passwords.router)
    api_router.include_router(users.router)
    api_router.include_router(locations.router)
    api_router.include_router(room_types.router)
    api_router.include_router(rooms.router)
    api_router.include_router(seasons.router)
    api_router.include_router(rates.router)
    api_router.include_router(policies.router)
    api_router.include_router(extra_charges.router)
    api_router.include_router(availability.router)
    api_router.include_router(guests.router)
    api_router.include_router(reservations.router)
    api_router.include_router(cash.router)
    api_router.include_router(payments.router)
    api_router.include_router(panel.router)
    return api_router


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
    # Fail at startup, not on the first login, if a token secret is missing or weak.
    get_settings().require_token_secrets()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        lifespan=lifespan,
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
