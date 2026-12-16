from pydantic import BaseModel, Field

from backend.domain.enums import RoomCategory, RoomStatus
from backend.domain.rooms import Room


class RoomLocationResponse(BaseModel):
    id: int
    name: str


class RoomTypeSummaryResponse(BaseModel):
    """The type of a room. `category` (room or apartment) only labels: screens show «Departamento» from it."""

    id: int
    name: str
    category: RoomCategory


class RoomResponse(BaseModel):
    id: int
    code: str
    location: RoomLocationResponse
    room_type: RoomTypeSummaryResponse
    status: RoomStatus
    is_active: bool
    notes: str | None

    @classmethod
    def from_room(cls, room: Room) -> RoomResponse:
        return cls(
            id=room.id,
            code=room.code,
            location=RoomLocationResponse(id=room.location.id, name=room.location.name),
            room_type=RoomTypeSummaryResponse(
                id=room.room_type.id, name=room.room_type.name, category=room.room_type.category
            ),
            status=room.status,
            is_active=room.is_active,
            notes=room.notes,
        )


class CreateRoomRequest(BaseModel):
    """Shape only; the business rules (lengths, active location and type) live in `RoomFieldRules`."""

    code: str = Field(min_length=1)
    location_id: int
    room_type_id: int
    notes: str | None = None


class UpdateRoomRequest(BaseModel):
    """A partial update: only the fields sent change. `notes: null` clears the notes.

    There is no `status`: the operational status changes through check-in/out, housekeeping and maintenance.
    """

    code: str | None = Field(default=None, min_length=1)
    location_id: int | None = None
    room_type_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None

    def sent_changes(self) -> dict[str, object]:
        """The fields the client sent. A `null` counts as not sent, except for the notes."""
        return {
            field: getattr(self, field)
            for field in self.model_fields_set
            if field == "notes" or getattr(self, field) is not None
        }
