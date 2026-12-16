from dataclasses import dataclass

from backend.application.locations.duplicate_location_name import location_name_taken
from backend.application.locations.location_field_rules import LocationFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateNameError
from backend.domain.locations import Location, LocationValues
from backend.domain.ports import AuditLog, LocationRepository


@dataclass(frozen=True, slots=True)
class CreateLocationCommand:
    name: str
    address: str
    actor: AuditActor
    ip_address: str | None = None


class CreateLocation:
    """Registers a location of the hotel (HU-06), active, in the transaction of the request.

    The name is unique within the hotel without regard to letter case: the unique index decides,
    so two simultaneous requests cannot both win. The audit entry `location_created` is saved with it.
    """

    def __init__(self, locations: LocationRepository, audit_log: AuditLog) -> None:
        self._locations = locations
        self._audit_log = audit_log

    async def execute(self, command: CreateLocationCommand) -> Location:
        values = LocationValues(name=command.name.strip(), address=command.address.strip())
        LocationFieldRules.validate(values)
        try:
            location = await self._locations.add(values)
        except DuplicateNameError:
            raise location_name_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="location_created",
                entity_type="location",
                entity_id=location.id,
                new_values=values.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return location
