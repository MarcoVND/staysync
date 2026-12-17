from dataclasses import dataclass
from decimal import Decimal

from backend.application.shared.money_rules import validated_money
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cash import CashShift, CashShiftAlreadyOpenError, OpenShiftAlreadyExistsError
from backend.domain.errors import FieldValidationError, InvalidReferenceError
from backend.domain.ports import AuditLog, CashShiftRepository, Clock, LocationRepository

NEGATIVE_FLOAT_MESSAGE = "El fondo inicial no puede ser negativo"
INACTIVE_LOCATION_MESSAGE = "La locación está desactivada"


@dataclass(frozen=True, slots=True)
class OpenCashShiftCommand:
    user_id: int
    location_id: int
    opening_float: Decimal
    actor: AuditActor
    ip_address: str | None = None


class OpenCashShift:
    """Opens the shift of the user in an active location of the hotel with its opening float (HU-22).

    - The float is not negative and has at most two decimals (422 next to `opening_float`).
    - The location belongs to the hotel (row-level security hides the others) and is active.
    - A user has at most one open shift: the unique index decides, so two simultaneous requests
      cannot both win; the loser (and anyone who already has one) gets 409 carrying that shift.
    - The audit entry `cash_shift_opened` is saved with it.
    """

    def __init__(
        self,
        shifts: CashShiftRepository,
        locations: LocationRepository,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._shifts = shifts
        self._locations = locations
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: OpenCashShiftCommand) -> CashShift:
        opening_float = validated_money(
            "opening_float", command.opening_float, NEGATIVE_FLOAT_MESSAGE
        )
        await self._require_active_location(command.location_id)
        await self._refuse_if_already_open(command.user_id)
        try:
            shift = await self._shifts.open(
                command.user_id, command.location_id, opening_float, self._clock.now()
            )
        except OpenShiftAlreadyExistsError:
            await self._refuse_if_already_open(command.user_id)
            raise
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="cash_shift_opened",
                entity_type="cash_shift",
                entity_id=shift.id,
                new_values={
                    "user_id": shift.user_id,
                    "location_id": shift.location_id,
                    "opening_float": shift.opening_float,
                },
                ip_address=command.ip_address,
            )
        )
        return shift

    async def _require_active_location(self, location_id: int) -> None:
        location = await self._locations.get_by_id(location_id)
        if location is None:
            raise InvalidReferenceError("location_id")
        if not location.is_active:
            raise FieldValidationError("location_id", INACTIVE_LOCATION_MESSAGE)

    async def _refuse_if_already_open(self, user_id: int) -> None:
        existing = await self._shifts.get_open_by_user(user_id)
        if existing is not None:
            raise CashShiftAlreadyOpenError(existing)
