from typing import Literal

from pydantic import BaseModel, Field

from backend.application.auth import CurrentUserData, SessionResult
from backend.domain.access import Module
from backend.domain.users import UserRole


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class LocationResponse(BaseModel):
    id: int
    name: str


class CurrentUserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    location_id: int | None
    location: LocationResponse | None
    hotel_name: str
    hotel_timezone: str
    home_module: Module
    modules: list[Module]

    @classmethod
    def from_current_user(cls, data: CurrentUserData) -> CurrentUserResponse:
        user = data.user
        location = (
            LocationResponse(id=user.location_id, name=user.location_name)
            if user.location_id is not None and user.location_name is not None
            else None
        )
        return cls(
            id=data.user.id,
            full_name=data.user.full_name,
            email=data.user.email,
            role=data.user.role,
            location_id=user.location_id,
            location=location,
            hotel_name=data.hotel.name,
            hotel_timezone=data.hotel.timezone,
            home_module=data.home_module,
            modules=list(data.modules),
        )


class SessionResponse(BaseModel):
    """Body of login and refresh. The refresh token is NOT here: it travels in an httpOnly cookie."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: CurrentUserResponse

    @classmethod
    def from_result(cls, result: SessionResult) -> SessionResponse:
        return cls(
            access_token=result.tokens.access_token,
            expires_in=result.tokens.access_expires_in_seconds,
            user=CurrentUserResponse.from_current_user(result.current_user),
        )
