from dataclasses import dataclass

from backend.application.rooms.room_errors import room_code_taken
from backend.application.rooms.room_field_rules import RoomFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateRoomCodeError
from backend.domain.ports import AuditLog, RoomRepository
from backend.domain.rooms import Room, RoomValues


@dataclass(frozen=True, slots=True)
class CreateRoomCommand:
    code: str
    location_id: int
    room_type_id: int
    notes: str | None
    actor: AuditActor
    ip_address: str | None = None


class CreateRoom:
    """Registers a room of the hotel (HU-08): active and `available`, in the transaction of the request.

    The location and the type must be active and of the hotel (422 next to the field). The code is
    unique within the location without regard to letter case: the unique index decides, so two
    simultaneous requests cannot both win. The audit entry `room_created` is saved with it.
    """

    def __init__(
        self, rooms: RoomRepository, field_rules: RoomFieldRules, audit_log: AuditLog
    ) -> None:
        self._rooms = rooms
        self._field_rules = field_rules
        self._audit_log = audit_log

    async def execute(self, command: CreateRoomCommand) -> Room:
        values = self._field_rules.normalized(
            RoomValues(
                code=command.code,
                location_id=command.location_id,
                room_type_id=command.room_type_id,
                notes=command.notes,
            )
        )
        await self._field_rules.ensure_references_are_usable(values)
        try:
            room = await self._rooms.add(values)
        except DuplicateRoomCodeError:
            raise room_code_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="room_created",
                entity_type="room",
                entity_id=room.id,
                new_values=values.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return room
