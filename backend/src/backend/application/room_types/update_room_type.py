from dataclasses import dataclass, replace
from decimal import Decimal

from backend.application.room_types.duplicate_room_type_name import room_type_name_taken
from backend.application.room_types.room_type_field_rules import RoomTypeFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import RoomCategory
from backend.domain.errors import ConflictError, DuplicateNameError
from backend.domain.ports import AuditLog, RoomTypeRepository
from backend.domain.room_types import RoomType, RoomTypeValues
from backend.domain.unset import UNSET, Unset

ROOM_TYPE_HAS_ACTIVE_ROOMS = "room_type_has_active_rooms"
ROOM_TYPE_HAS_ACTIVE_ROOMS_MESSAGE = "Desactiva primero sus habitaciones"


@dataclass(frozen=True, slots=True)
class UpdateRoomTypeCommand:
    """A partial update: a field left as `UNSET` keeps its value (`description=None` clears it)."""

    room_type_id: int
    actor: AuditActor
    name: str | Unset = UNSET
    category: RoomCategory | Unset = UNSET
    description: str | None | Unset = UNSET
    included_capacity: int | Unset = UNSET
    max_capacity: int | Unset = UNSET
    base_price: Decimal | Unset = UNSET
    extra_person_price: Decimal | Unset = UNSET
    is_active: bool | Unset = UNSET
    ip_address: str | None = None


class UpdateRoomType:
    """Edits a room type and closes or reopens it (HU-07).

    There is no delete: rooms point at their type, so the way to retire one is `is_active = false`.

    - Nothing changes: no write, no audit entry.
    - Deactivating is refused (409) while the type still has active rooms; the answer carries
      their count in `details`. Reactivating is always possible.
    - One audit entry stores only the fields that changed: `room_type_deactivated` or
      `room_type_reactivated` if the status is the only change, `room_type_updated` otherwise.
    """

    def __init__(self, room_types: RoomTypeRepository, audit_log: AuditLog) -> None:
        self._room_types = room_types
        self._audit_log = audit_log

    async def execute(self, command: UpdateRoomTypeCommand) -> RoomType:
        current = require_found("room_type", await self._room_types.get_by_id(command.room_type_id))
        before = current.values()
        target = RoomTypeFieldRules.validated(self._requested_values(before, command))
        if target == before:
            return current

        if before.is_active and not target.is_active and current.active_rooms_count > 0:
            raise ConflictError(
                ROOM_TYPE_HAS_ACTIVE_ROOMS,
                ROOM_TYPE_HAS_ACTIVE_ROOMS_MESSAGE,
                {"active_rooms": current.active_rooms_count},
            )
        try:
            updated = await self._room_types.update(current.id, target)
        except DuplicateNameError:
            raise room_type_name_taken() from None

        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action=self._audit_action(before, target),
                entity_type="room_type",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated

    @staticmethod
    def _requested_values(before: RoomTypeValues, command: UpdateRoomTypeCommand) -> RoomTypeValues:
        sent = {
            field: getattr(command, field)
            for field in (
                "name",
                "category",
                "description",
                "included_capacity",
                "max_capacity",
                "base_price",
                "extra_person_price",
                "is_active",
            )
            if not isinstance(getattr(command, field), Unset)
        }
        return replace(before, **sent)

    @staticmethod
    def _audit_action(before: RoomTypeValues, target: RoomTypeValues) -> str:
        only_status_changed = replace(before, is_active=target.is_active) == target
        if only_status_changed:
            return "room_type_reactivated" if target.is_active else "room_type_deactivated"
        return "room_type_updated"
