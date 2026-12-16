from dataclasses import dataclass

from backend.application.guests.guest_field_rules import GuestFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.guests import Guest, GuestValues
from backend.domain.ports import AuditLog, GuestRepository
from backend.domain.unset import UNSET, Unset


@dataclass(frozen=True, slots=True)
class UpdateGuestCommand:
    """A partial update: a field left as `UNSET` keeps its value; `None` clears an optional one."""

    guest_id: int
    actor: AuditActor
    full_name: str | Unset = UNSET
    phone: str | Unset = UNSET
    email: str | None | Unset = UNSET
    origin: str | None | Unset = UNSET
    notes: str | None | Unset = UNSET
    ip_address: str | None = None


def _keep_if_unset[Value](sent: Value | Unset, current: Value) -> Value:
    return current if isinstance(sent, Unset) else sent


class UpdateGuest:
    """Corrects the data of a guest. Nothing changes: no write and no audit entry (`guest_updated` otherwise)."""

    def __init__(self, guests: GuestRepository, audit_log: AuditLog) -> None:
        self._guests = guests
        self._audit_log = audit_log

    async def execute(self, command: UpdateGuestCommand) -> Guest:
        current = require_found("guest", await self._guests.get_by_id(command.guest_id))
        before = current.values()
        target = GuestFieldRules.normalized(
            GuestValues(
                full_name=_keep_if_unset(command.full_name, before.full_name),
                phone=_keep_if_unset(command.phone, before.phone),
                email=_keep_if_unset(command.email, before.email),
                origin=_keep_if_unset(command.origin, before.origin),
                notes=_keep_if_unset(command.notes, before.notes),
            )
        )
        if target == before:
            return current
        updated = await self._guests.update(current.id, target)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="guest_updated",
                entity_type="guest",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated
