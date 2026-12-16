from decimal import Decimal

from pydantic import BaseModel, Field

from backend.domain.enums import RoomCategory
from backend.domain.room_types import RoomType


class RoomTypeResponse(BaseModel):
    """A room type of the catalog. Prices are decimal strings with two decimals («800.00»), never floats."""

    id: int
    name: str
    category: RoomCategory
    description: str | None
    included_capacity: int
    max_capacity: int
    base_price: Decimal
    extra_person_price: Decimal
    is_active: bool
    rooms_count: int
    active_rooms_count: int

    @classmethod
    def from_room_type(cls, room_type: RoomType) -> RoomTypeResponse:
        return cls(
            id=room_type.id,
            name=room_type.name,
            category=room_type.category,
            description=room_type.description,
            included_capacity=room_type.included_capacity,
            max_capacity=room_type.max_capacity,
            base_price=room_type.base_price,
            extra_person_price=room_type.extra_person_price,
            is_active=room_type.is_active,
            rooms_count=room_type.rooms_count,
            active_rooms_count=room_type.active_rooms_count,
        )


class CreateRoomTypeRequest(BaseModel):
    """Shape only; the business rules (ranges, decimals, lengths) live in `RoomTypeFieldRules`, so the messages are one."""

    name: str = Field(min_length=1)
    category: RoomCategory = RoomCategory.ROOM
    description: str | None = None
    included_capacity: int
    max_capacity: int
    base_price: Decimal = Field(allow_inf_nan=False)
    extra_person_price: Decimal = Field(default=Decimal(0), allow_inf_nan=False)


class UpdateRoomTypeRequest(BaseModel):
    """A partial update: only the fields sent change. `description: null` clears the description."""

    name: str | None = Field(default=None, min_length=1)
    category: RoomCategory | None = None
    description: str | None = None
    included_capacity: int | None = None
    max_capacity: int | None = None
    base_price: Decimal | None = Field(default=None, allow_inf_nan=False)
    extra_person_price: Decimal | None = Field(default=None, allow_inf_nan=False)
    is_active: bool | None = None

    def sent_changes(self) -> dict[str, object]:
        """The fields the client sent. A `null` counts as not sent, except for the description."""
        return {
            field: getattr(self, field)
            for field in self.model_fields_set
            if field == "description" or getattr(self, field) is not None
        }
