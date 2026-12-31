from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend.api.dependencies import (
    get_background_tasks,
    get_event_hub,
    get_file_storage,
    get_push_sender,
)
from backend.api.error_handlers import register_error_handlers
from backend.api.routers import (
    auth,
    availability,
    cash,
    cleaning,
    events,
    extra_charges,
    guests,
    health,
    housekeeping_tasks,
    locations,
    maintenance,
    notifications,
    panel,
    passwords,
    payments,
    platform_auth,
    platform_hotels,
    platform_mfa,
    policies,
    push,
    rates,
    reservations,
    room_board,
    room_types,
    rooms,
    seasons,
    users,
)
from backend.infrastructure.config import get_settings
from backend.infrastructure.realtime import PostgresEventListener
from backend.infrastructure.version import get_application_version

API_PREFIX = "/api"
PLATFORM_API_PREFIX = f"{API_PREFIX}/plataforma"


def create_api_router() -> APIRouter:
    """Hotels API. The one of the StaySync panel is `create_platform_router`."""
    api_router = APIRouter(prefix=API_PREFIX)
    api_router.include_router(health.router)
    api_router.include_router(auth.router)
    api_router.include_router(passwords.router)
    api_router.include_router(users.router)
    api_router.include_router(locations.router)
    api_router.include_router(room_types.router)
    api_router.include_router(rooms.router)
    api_router.include_router(room_board.router)
    api_router.include_router(cleaning.router)
    api_router.include_router(housekeeping_tasks.router)
    api_router.include_router(maintenance.router)
    api_router.include_router(maintenance.follow_up_router)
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
    api_router.include_router(events.router)
    api_router.include_router(notifications.router)
    api_router.include_router(push.router)
    return api_router


def create_platform_router() -> APIRouter:
    """API of the StaySync admin panel: its own accounts, tokens and database role."""
    platform_router = APIRouter(prefix=PLATFORM_API_PREFIX)
    platform_router.include_router(platform_auth.router)
    platform_router.include_router(platform_mfa.router)
    platform_router.include_router(platform_hotels.router)
    return platform_router


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
    # Fail at startup, not on the first login, if a token secret is missing or weak.
    settings = get_settings()
    settings.require_token_secrets()
    settings.require_totp_encryption_keys()
    settings.require_platform_database_url()
    # Same for the photo storage (a missing folder or bucket setting).
    get_file_storage()
    # Same for the VAPID keys (incomplete, or a pair that does not match).
    get_push_sender()
    # One listener per process: it feeds the hub the open event streams read from (TEC-13).
    listener = PostgresEventListener(settings.database_url, get_event_hub())
    await listener.start()
    try:
        yield
    finally:
        await listener.stop()
        await get_background_tasks().close()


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
    application.include_router(create_platform_router())
    return application


app = create_app()
