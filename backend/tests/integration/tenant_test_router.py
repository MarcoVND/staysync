"""Test-only endpoints that stand in for the future CRUD of hotel data.

They are registered only by the `app` fixture (never by `create_app`) under `/api/_test`. They use a
real repository through the hotel-scoped session, exactly as a real feature will.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.dependencies import HotelScopedSession
from backend.api.schemas.auth import CurrentUserResponse
from backend.application.auth import GetCurrentUser
from backend.application.shared.require_found import require_found
from backend.domain.users import NewUser, UserRole
from backend.infrastructure.database.hotel_profile import SqlAlchemyHotelProfileReader
from backend.infrastructure.database.models import LocationModel
from backend.infrastructure.database.repositories import SqlAlchemyUserRepository


class LocationResponse(BaseModel):
    id: int
    name: str


class RenameLocationRequest(BaseModel):
    name: str


class CreateUserRequest(BaseModel):
    email: str
    location_id: int | None = None


class LocationRepository:
    """Minimal `locations` repository: no hotel filter, row-level security does it."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[LocationModel]:
        result = await self._session.execute(select(LocationModel).order_by(LocationModel.id))
        return list(result.scalars())

    async def get_by_id(self, location_id: int) -> LocationModel | None:
        return await self._session.get(LocationModel, location_id)

    async def rename(self, location_id: int, name: str) -> LocationModel | None:
        location = await self.get_by_id(location_id)
        if location is not None:
            location.name = name
            await self._session.flush()
        return location


def get_location_repository(session: HotelScopedSession) -> LocationRepository:
    return LocationRepository(session)


Locations = Annotated[LocationRepository, Depends(get_location_repository)]


def build_tenant_test_router() -> APIRouter:
    router = APIRouter(prefix="/api/_test")

    @router.get("/locations", response_model=list[LocationResponse])
    async def list_locations(locations: Locations) -> list[LocationModel]:
        return await locations.list_all()

    @router.get("/locations/{location_id}", response_model=LocationResponse)
    async def read_location(location_id: int, locations: Locations) -> LocationModel:
        return require_found("location", await locations.get_by_id(location_id))

    @router.patch("/locations/{location_id}", response_model=LocationResponse)
    async def rename_location(
        location_id: int, body: RenameLocationRequest, locations: Locations
    ) -> LocationModel:
        return require_found("location", await locations.rename(location_id, body.name))

    @router.post("/users", response_model=CurrentUserResponse, status_code=201)
    async def create_user(
        body: CreateUserRequest, session: HotelScopedSession
    ) -> CurrentUserResponse:
        user = await SqlAlchemyUserRepository(session).add(
            NewUser(
                full_name="Usuario de prueba",
                email=body.email,
                password_hash=None,
                role=UserRole.MANAGER,
                location_id=body.location_id,
            )
        )
        hotel = require_found("hotel", await SqlAlchemyHotelProfileReader(session).get_current())
        return CurrentUserResponse.from_current_user(GetCurrentUser().execute(user, hotel))

    return router
