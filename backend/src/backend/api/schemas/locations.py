from pydantic import BaseModel, Field

from backend.domain.locations import (
    MAX_LOCATION_ADDRESS_LENGTH,
    MAX_LOCATION_NAME_LENGTH,
    Location,
)


class LocationResponse(BaseModel):
    """A location as other records show it (the user's location): just what identifies it."""

    id: int
    name: str

    @classmethod
    def from_location(cls, location: Location) -> LocationResponse:
        return cls(id=location.id, name=location.name)


class LocationDetailResponse(LocationResponse):
    """A location of the catalog (HU-06): the address, its status and how many active rooms it has."""

    address: str
    is_active: bool
    active_rooms_count: int

    @classmethod
    def from_location(cls, location: Location) -> LocationDetailResponse:
        return cls(
            id=location.id,
            name=location.name,
            address=location.address,
            is_active=location.is_active,
            active_rooms_count=location.active_rooms_count,
        )


class CreateLocationRequest(BaseModel):
    """Shape only; the business rules (required, length) live in the use case, so the messages are one."""

    name: str = Field(min_length=1, max_length=MAX_LOCATION_NAME_LENGTH + 40)
    address: str = Field(min_length=1, max_length=MAX_LOCATION_ADDRESS_LENGTH + 40)


class UpdateLocationRequest(BaseModel):
    """A partial update: only the fields sent change; `is_active` closes or reopens the location."""

    name: str | None = Field(default=None, min_length=1, max_length=MAX_LOCATION_NAME_LENGTH + 40)
    address: str | None = Field(
        default=None, min_length=1, max_length=MAX_LOCATION_ADDRESS_LENGTH + 40
    )
    is_active: bool | None = None

    def sent_changes(self) -> dict[str, object]:
        """The fields the client sent; a `null` counts as not sent (none of them can be empty)."""
        return {
            field: getattr(self, field)
            for field in self.model_fields_set
            if getattr(self, field) is not None
        }
