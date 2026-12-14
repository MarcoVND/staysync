from fastapi import FastAPI

from backend.api.error_handlers import register_error_handlers
from backend.api.routers import auth


def create_app() -> FastAPI:
    application = FastAPI(title="StaySync API")
    register_error_handlers(application)
    application.include_router(auth.router)

    @application.get("/health", tags=["health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
