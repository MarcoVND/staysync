from datetime import datetime

from pydantic import BaseModel, Field

from backend.api.schemas.locations import LocationResponse
from backend.domain.pagination import Page
from backend.domain.users import MAX_EMAIL_LENGTH, MAX_FULL_NAME_LENGTH, User, UserRole


class CreateUserRequest(BaseModel):
    """Shape only; the business rules (valid email, location by role) live in the `CreateUser` use case."""

    full_name: str = Field(min_length=1, max_length=MAX_FULL_NAME_LENGTH + 40)
    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH + 40)
    role: UserRole
    location_id: int | None = None


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    location: LocationResponse | None
    is_active: bool
    last_login_at: datetime | None
    pending_activation: bool

    @classmethod
    def from_user(cls, user: User) -> UserResponse:
        location = (
            LocationResponse(id=user.location_id, name=user.location_name)
            if user.location_id is not None and user.location_name is not None
            else None
        )
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            location=location,
            is_active=user.is_active,
            last_login_at=user.last_login_at,
            pending_activation=user.pending_activation,
        )


class UserPageResponse(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int

    @classmethod
    def from_page(cls, page: Page[User]) -> UserPageResponse:
        return cls(
            items=[UserResponse.from_user(user) for user in page.items],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
        )
