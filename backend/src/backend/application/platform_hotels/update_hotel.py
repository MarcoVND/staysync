from dataclasses import dataclass

from backend.application.platform_hotels.get_hotel_detail import HotelDetailLoader
from backend.application.platform_hotels.hotel_field_rules import normalized_contact
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.hotels import HotelDetail, HotelRecord
from backend.domain.ports import PlatformAuditLog, PlatformHotelRepository
from backend.domain.unset import Unset

HOTEL_UPDATED_ACTION = "hotel_updated"


@dataclass(frozen=True, slots=True)
class UpdateHotelCommand:
    """A partial update: a field left as `UNSET` keeps its value; `None` clears a contact field."""

    hotel_id: int
    platform_user_id: int
    name: str | Unset
    contact_email: str | None | Unset
    contact_phone: str | None | Unset
    ip_address: str | None = None


class UpdateHotel:
    """A super admin edits the name and the contact of a hotel (HU-39). The slug never changes.

    The hotel is locked first, so two edits at the same time are applied one after the other.
    Nothing changes: no write and no log entry. Otherwise, one `hotel_updated` entry in
    `platform_audit_logs` with only the fields that changed.
    """

    def __init__(
        self,
        hotels: PlatformHotelRepository,
        audit_log: PlatformAuditLog,
        loader: HotelDetailLoader,
    ) -> None:
        self._hotels = hotels
        self._audit_log = audit_log
        self._loader = loader

    async def execute(self, command: UpdateHotelCommand) -> HotelDetail:
        current = require_found("hotel", await self._hotels.lock(command.hotel_id))
        before = current.contact
        target = normalized_contact(
            before.name if isinstance(command.name, Unset) else command.name,
            _keep_if_unset(command.contact_email, before.contact_email),
            _keep_if_unset(command.contact_phone, before.contact_phone),
        )
        if target == before:
            return await self._loader.load(current)

        updated: HotelRecord = await self._hotels.update_contact(current.id, target)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.platform_member(command.platform_user_id),
                action=HOTEL_UPDATED_ACTION,
                entity_type="hotel",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            ),
            hotel_id=current.id,
        )
        return await self._loader.load(updated)


def _keep_if_unset(value: str | None | Unset, current: str | None) -> str | None:
    return current if isinstance(value, Unset) else value
