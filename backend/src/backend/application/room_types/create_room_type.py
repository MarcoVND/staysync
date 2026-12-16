from dataclasses import dataclass
from decimal import Decimal

from backend.application.room_types.duplicate_room_type_name import room_type_name_taken
from backend.application.room_types.room_type_field_rules import RoomTypeFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import RoomCategory
from backend.domain.errors import DuplicateNameError
from backend.domain.ports import AuditLog, RoomTypeRepository
from backend.domain.room_types import RoomType, RoomTypeValues


@dataclass(frozen=True, slots=True)
class CreateRoomTypeCommand:
    name: str
    category: RoomCategory
    description: str | None
    included_capacity: int
    max_capacity: int
    base_price: Decimal
    extra_person_price: Decimal
    actor: AuditActor
    ip_address: str | None = None


class CreateRoomType:
    """Registers a room type of the hotel (HU-07), active, in the transaction of the request.

    The name is unique within the hotel without regard to letter case: the unique index decides,
    so two simultaneous requests cannot both win. The audit entry `room_type_created` is saved with it.
    """

    def __init__(self, room_types: RoomTypeRepository, audit_log: AuditLog) -> None:
        self._room_types = room_types
        self._audit_log = audit_log

    async def execute(self, command: CreateRoomTypeCommand) -> RoomType:
        values = RoomTypeFieldRules.validated(
            RoomTypeValues(
                name=command.name,
                category=command.category,
                description=command.description,
                included_capacity=command.included_capacity,
                max_capacity=command.max_capacity,
                base_price=command.base_price,
                extra_person_price=command.extra_person_price,
            )
        )
        try:
            room_type = await self._room_types.add(values)
        except DuplicateNameError:
            raise room_type_name_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="room_type_created",
                entity_type="room_type",
                entity_id=room_type.id,
                new_values=values.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return room_type
