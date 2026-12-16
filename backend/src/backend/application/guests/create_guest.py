from dataclasses import dataclass

from backend.application.guests.guest_field_rules import GuestFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.guests import Guest, GuestValues
from backend.domain.ports import AuditLog, GuestRepository


@dataclass(frozen=True, slots=True)
class CreateGuestCommand:
    values: GuestValues
    actor: AuditActor
    ip_address: str | None = None


class CreateGuest:
    """Registers a guest of the hotel (RF-14). The audit entry `guest_created` is saved with it."""

    def __init__(self, guests: GuestRepository, audit_log: AuditLog) -> None:
        self._guests = guests
        self._audit_log = audit_log

    async def execute(self, command: CreateGuestCommand) -> Guest:
        return await register_guest(
            self._guests,
            self._audit_log,
            GuestFieldRules.normalized(command.values),
            command.actor,
            command.ip_address,
        )


async def register_guest(
    guests: GuestRepository,
    audit_log: AuditLog,
    values: GuestValues,
    actor: AuditActor,
    ip_address: str | None,
) -> Guest:
    """Saves already validated values and audits them: shared with the creation of a reservation."""
    guest = await guests.add(values)
    await audit_log.record(
        AuditEntry.of_change(
            actor=actor,
            action="guest_created",
            entity_type="guest",
            entity_id=guest.id,
            new_values=values.as_audited_fields(),
            ip_address=ip_address,
        )
    )
    return guest
