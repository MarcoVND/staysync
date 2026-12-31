from dataclasses import dataclass

from backend.application.platform_hotels.get_hotel_detail import HotelDetailLoader
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import HotelStatus
from backend.domain.errors import ConflictError, FieldValidationError
from backend.domain.hotels import MAX_STATUS_REASON_LENGTH, HotelDetail, can_change_hotel_status
from backend.domain.ports import PlatformAuditLog, PlatformHotelRepository

HOTEL_SUSPENDED_ACTION = "hotel_suspended"
HOTEL_REACTIVATED_ACTION = "hotel_reactivated"
HOTEL_CANCELLED_ACTION = "hotel_cancelled"
_ACTIONS = {
    HotelStatus.SUSPENDED: HOTEL_SUSPENDED_ACTION,
    HotelStatus.ACTIVE: HOTEL_REACTIVATED_ACTION,
    HotelStatus.CANCELLED: HOTEL_CANCELLED_ACTION,
}
# Reactivating needs no reason: the reason to stop the service is what has to be on record.
_REASON_REQUIRED = frozenset({HotelStatus.SUSPENDED, HotelStatus.CANCELLED})

REASON_REQUIRED_MESSAGE = "Escribe el motivo del cambio"
REASON_TOO_LONG_MESSAGE = f"El motivo no puede tener más de {MAX_STATUS_REASON_LENGTH} caracteres"
CONFIRMATION_MESSAGE = "Escribe el identificador del hotel tal como aparece para confirmar"
INVALID_TRANSITION_MESSAGES = {
    HotelStatus.SUSPENDED: "Solo se puede suspender un hotel en prueba o activo",
    HotelStatus.ACTIVE: "Solo se puede reactivar un hotel suspendido",
    HotelStatus.CANCELLED: "Este hotel ya está cancelado",
}


@dataclass(frozen=True, slots=True)
class ChangeHotelStatusCommand:
    hotel_id: int
    target: HotelStatus
    platform_user_id: int
    reason: str | None = None
    # Cancelling asks to type the hotel's slug, so it cannot be done by a slip of the mouse.
    confirmation: str | None = None
    ip_address: str | None = None


class ChangeHotelStatus:
    """A super admin suspends, reactivates or cancels a hotel (HU-40).

    The hotel is locked and the change must be allowed from its current status (409
    `invalid_hotel_transition` otherwise). Only the status changes: no data is touched. The effect
    on the hotel's users is immediate because every request checks the hotel (TEC-04), and the
    scheduled jobs and the email dispatch only go through operating hotels (TEC-10). One entry in
    `platform_audit_logs` with the previous and new status and the reason.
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

    async def execute(self, command: ChangeHotelStatusCommand) -> HotelDetail:
        if command.target not in _ACTIONS:
            raise ValueError(f"No action changes a hotel to {command.target}")
        reason = _valid_reason(command.reason, required=command.target in _REASON_REQUIRED)
        current = require_found("hotel", await self._hotels.lock(command.hotel_id))
        if not can_change_hotel_status(current.status, command.target):
            raise ConflictError(
                "invalid_hotel_transition", INVALID_TRANSITION_MESSAGES[command.target]
            )
        if command.target is HotelStatus.CANCELLED and (
            (command.confirmation or "").strip() != current.slug
        ):
            raise FieldValidationError("confirmation", CONFIRMATION_MESSAGE)

        updated = await self._hotels.set_status(current.id, command.target)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.platform_member(command.platform_user_id),
                action=_ACTIONS[command.target],
                entity_type="hotel",
                entity_id=current.id,
                old_values={"status": current.status},
                new_values={"status": command.target, "reason": reason},
                ip_address=command.ip_address,
            ),
            hotel_id=current.id,
        )
        return await self._loader.load(updated)


def _valid_reason(reason: str | None, *, required: bool) -> str | None:
    text = (reason or "").strip()
    if not text:
        if required:
            raise FieldValidationError("reason", REASON_REQUIRED_MESSAGE)
        return None
    if len(text) > MAX_STATUS_REASON_LENGTH:
        raise FieldValidationError("reason", REASON_TOO_LONG_MESSAGE)
    return text
