from dataclasses import dataclass

from backend.application.locations.duplicate_location_name import location_name_taken
from backend.application.locations.location_field_rules import LocationFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import ConflictError, DuplicateNameError
from backend.domain.locations import Location, LocationValues
from backend.domain.ports import AuditLog, LocationRepository
from backend.domain.unset import UNSET, Unset

LOCATION_HAS_ACTIVE_ROOMS = "location_has_active_rooms"
LOCATION_HAS_ACTIVE_ROOMS_MESSAGE = "Desactiva primero sus habitaciones"
LOCATION_HAS_HOUSEKEEPING_USERS = "location_has_housekeeping_users"


@dataclass(frozen=True, slots=True)
class UpdateLocationCommand:
    """A partial update: a field left as `UNSET` keeps its value. `is_active=False` deactivates."""

    location_id: int
    actor: AuditActor
    name: str | Unset = UNSET
    address: str | Unset = UNSET
    is_active: bool | Unset = UNSET
    ip_address: str | None = None


class UpdateLocation:
    """Edits the name and address of a location and closes or reopens it (HU-06).

    There is no delete: a location is referenced by rooms, staff and reservations, so the way to
    retire it is `is_active = false`.

    - Nothing changes: no write, no audit entry.
    - Deactivating is refused (409) while the location still has active rooms, or active
      housekeeping staff assigned to it; the answer carries their count in `details`.
      Reactivating is always possible.
    - One audit entry stores only the fields that changed: `location_deactivated` or
      `location_reactivated` if the status is the only change, `location_updated` otherwise.
    """

    def __init__(self, locations: LocationRepository, audit_log: AuditLog) -> None:
        self._locations = locations
        self._audit_log = audit_log

    async def execute(self, command: UpdateLocationCommand) -> Location:
        current = require_found("location", await self._locations.get_by_id(command.location_id))
        before = current.values()
        target = LocationValues(
            name=before.name if isinstance(command.name, Unset) else command.name.strip(),
            address=before.address
            if isinstance(command.address, Unset)
            else command.address.strip(),
            is_active=before.is_active
            if isinstance(command.is_active, Unset)
            else command.is_active,
        )
        LocationFieldRules.validate(target)
        if target == before:
            return current

        if before.is_active and not target.is_active:
            await self._ensure_nothing_depends_on(current)
        try:
            updated = await self._locations.update(current.id, target)
        except DuplicateNameError:
            raise location_name_taken() from None

        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action=self._audit_action(before, target),
                entity_type="location",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated

    async def _ensure_nothing_depends_on(self, location: Location) -> None:
        if location.active_rooms_count > 0:
            raise ConflictError(
                LOCATION_HAS_ACTIVE_ROOMS,
                LOCATION_HAS_ACTIVE_ROOMS_MESSAGE,
                {"active_rooms": location.active_rooms_count},
            )
        staff = await self._locations.count_active_housekeeping_users(location.id)
        if staff > 0:
            noun = (
                "persona de limpieza activa asignada"
                if staff == 1
                else "personas de limpieza activas asignadas"
            )
            raise ConflictError(
                LOCATION_HAS_HOUSEKEEPING_USERS,
                f"No se puede desactivar: tiene {staff} {noun}. Reasígnalas o desactívalas primero.",
                {"housekeeping_users": staff},
            )

    @staticmethod
    def _audit_action(before: LocationValues, target: LocationValues) -> str:
        only_status_changed = (before.name, before.address) == (target.name, target.address)
        if only_status_changed:
            return "location_reactivated" if target.is_active else "location_deactivated"
        return "location_updated"
