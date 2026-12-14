from typing import Literal

from pydantic import BaseModel, Field

from backend.application.auth import CurrentUserData
from backend.domain.access import Module
from backend.domain.users import UserRole


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class CurrentUserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    location_id: int | None
    home_module: Module
    modules: list[Module]

    @classmethod
    def from_current_user(cls, data: CurrentUserData) -> "CurrentUserResponse":
        return cls(
            id=data.user.id,
            full_name=data.user.full_name,
            email=data.user.email,
            role=data.user.role,
            location_id=data.user.location_id,
            home_module=data.home_module,
            modules=list(data.modules),
        )


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: CurrentUserResponse
