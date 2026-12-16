from dataclasses import dataclass, replace
from datetime import date
from zoneinfo import ZoneInfo

from backend.application.rooms.room_errors import (
    DEACTIVATION_BLOCKED_MESSAGE,
    MOVE_BLOCKED_MESSAGE,
    room_code_taken,
    room_held_by_reservations,
)
from backend.application.rooms.room_field_rules import RoomFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateRoomCodeError
from backend.domain.hotels import DEFAULT_HOTEL_TIMEZONE
from backend.domain.ports import AuditLog, Clock, HotelProfileReader, RoomRepository
from backend.domain.rooms import Room, RoomValues
from backend.domain.unset import UNSET, Unset


@dataclass(frozen=True, slots=True)
class UpdateRoomCommand:
    """A partial update: a field left as `UNSET` keeps its value (`notes=None` clears them)."""

    room_id: int
    actor: AuditActor
    code: str | Unset = UNSET
    location_id: int | Unset = UNSET
    room_type_id: int | Unset = UNSET
    notes: str | None | Unset = UNSET
    is_active: bool | Unset = UNSET
    ip_address: str | None = None


class UpdateRoom:
    """Edits a room and closes or reopens it (HU-08). The operational status is not editable here.

    There is no delete: reservations point at rooms, so the way to retire one is `is_active = false`.

    - Nothing changes: no write, no audit entry.
    - Deactivating, or moving the room to another location or type, is refused (409
      `room_has_active_reservations`) while an alive reservation (pending deposit, confirmed or
      in the house) still holds it on or after today (hotel time zone). The answer lists them in
      `details.reservations` as `{id, folio}`.
    - An active room needs an active location and type: the same 422 as when creating, also when
      reactivating.
    - One audit entry stores only the fields that changed: `room_deactivated` or `room_reactivated`
      if the status is the only change, `room_updated` otherwise.
    """

    def __init__(
        self,
        rooms: RoomRepository,
        field_rules: RoomFieldRules,
        hotel_profiles: HotelProfileReader,
        clock: Clock,
        audit_log: AuditLog,
    ) -> None:
        self._rooms = rooms
        self._field_rules = field_rules
        self._hotel_profiles = hotel_profiles
        self._clock = clock
        self._audit_log = audit_log

    async def execute(self, command: UpdateRoomCommand) -> Room:
        current = require_found("room", await self._rooms.get_by_id(command.room_id))
        before = current.values()
        target = self._field_rules.normalized(self._requested_values(before, command))
        if target == before:
            return current

        if target.is_active:
            await self._field_rules.ensure_references_are_usable(target)
        await self._ensure_no_reservation_holds_the_room(current, before, target)
        try:
            updated = await self._rooms.update(current.id, target)
        except DuplicateRoomCodeError:
            raise room_code_taken() from None

        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action=self._audit_action(before, target),
                entity_type="room",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated

    async def _ensure_no_reservation_holds_the_room(
        self, room: Room, before: RoomValues, target: RoomValues
    ) -> None:
        deactivating = before.is_active and not target.is_active
        moving = (before.location_id, before.room_type_id) != (
            target.location_id,
            target.room_type_id,
        )
        if not (deactivating or moving):
            return
        holding = await self._rooms.list_reservations_holding(room.id, await self._today())
        if holding:
            message = DEACTIVATION_BLOCKED_MESSAGE if deactivating else MOVE_BLOCKED_MESSAGE
            raise room_held_by_reservations(message, holding)

    async def _today(self) -> date:
        profile = await self._hotel_profiles.get_current()
        timezone = profile.timezone if profile is not None else DEFAULT_HOTEL_TIMEZONE
        return self._clock.now().astimezone(ZoneInfo(timezone)).date()

    @staticmethod
    def _requested_values(before: RoomValues, command: UpdateRoomCommand) -> RoomValues:
        sent = {
            field: getattr(command, field)
            for field in ("code", "location_id", "room_type_id", "notes", "is_active")
            if not isinstance(getattr(command, field), Unset)
        }
        return replace(before, **sent)

    @staticmethod
    def _audit_action(before: RoomValues, target: RoomValues) -> str:
        only_status_changed = replace(before, is_active=target.is_active) == target
        if only_status_changed:
            return "room_reactivated" if target.is_active else "room_deactivated"
        return "room_updated"
