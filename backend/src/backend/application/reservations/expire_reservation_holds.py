import logging

from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import CancellationType, ReservationStatus
from backend.domain.ports import (
    ActiveHotelDirectory,
    AuditLog,
    Clock,
    HotelReservationScopeFactory,
    ReservationRepository,
)

logger = logging.getLogger(__name__)


class ExpireReservationHolds:
    """Cancels the reservations of the hotel in the tenant context whose hold ended without the deposit (HU-14, RF-19).

    Meant for the scheduled task (TEC-10, every 5 minutes, one hotel at a time). In one transaction:
    1. claim the `pending_deposit` reservations with `hold_expires_at <= now` (`FOR UPDATE SKIP LOCKED`):
       one that a payment is charging at this moment is skipped, and if the payment wins it is
       «Confirmada» and the next pass does not see it; if this task wins, the payment finds it cancelled;
    2. release their rooms (`released_at`) and cancel them as `hold_expired`, with a history entry
       and an audit entry written by the system;
    3. no email goes to the guest.
    Running it again finds nothing left to expire, so it is idempotent.
    """

    def __init__(
        self, reservations: ReservationRepository, audit_log: AuditLog, clock: Clock
    ) -> None:
        self._reservations = reservations
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self) -> int:
        now = self._clock.now()
        expired = 0
        for hold in await self._reservations.claim_expired_holds(now):
            released = await self._reservations.cancel_expired_hold(hold, now)
            await self._audit_log.record(
                AuditEntry.of_change(
                    actor=AuditActor.system(),
                    action="reservation_hold_expired",
                    entity_type="reservation",
                    entity_id=released.reservation_id,
                    old_values={"status": ReservationStatus.PENDING_DEPOSIT},
                    new_values={
                        "status": ReservationStatus.CANCELLED,
                        "cancellation_type": CancellationType.HOLD_EXPIRED,
                        "released_room_ids": list(released.released_room_ids),
                    },
                )
            )
            expired += 1
        return expired


class ExpireHoldsOfActiveHotels:
    """One pass of the task: each active hotel in its own transaction, one hotel's failure never stops the others."""

    def __init__(
        self,
        hotels: ActiveHotelDirectory,
        scopes: HotelReservationScopeFactory,
        clock: Clock,
    ) -> None:
        self._hotels = hotels
        self._scopes = scopes
        self._clock = clock

    async def run_once(self) -> int:
        """How many reservations were cancelled in total."""
        total = 0
        for hotel in await self._hotels.list_active():
            try:
                total += await self.run_for_hotel(hotel.id)
            except Exception:
                logger.exception("Hold expiration failed for hotel %s", hotel.id)
        return total

    async def run_for_hotel(self, hotel_id: int) -> int:
        async with self._scopes.open(hotel_id) as scope:
            return await ExpireReservationHolds(
                scope.reservations, scope.audit_log, self._clock
            ).execute()
