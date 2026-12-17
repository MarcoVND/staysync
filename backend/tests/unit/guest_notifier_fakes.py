"""In-memory stand-in of the reservation read side used by the emails to the guest (HU-29)."""

from datetime import date
from decimal import Decimal

from backend.domain.ports import ReservationEmailContextReader
from backend.domain.reservations import ReservationEmailContext, ReservationEmailStay


def sample_context(**changes: object) -> ReservationEmailContext:
    values: dict[str, object] = {
        "reservation_id": 1,
        "folio": "R-000001",
        "guest_name": "Lucía Pérez",
        "guest_email": "lucia@correo.mx",
        "stays": [
            ReservationEmailStay("101", "Doble", "Centro", date(2026, 3, 10), date(2026, 3, 13)),
            ReservationEmailStay("Suite 2", "Suite", "Playa", date(2026, 3, 11), date(2026, 3, 14)),
        ],
        "total": Decimal("4800.00"),
        "paid_total": Decimal("2400.00"),
        "balance_due": Decimal("2400.00"),
    }
    values.update(changes)
    return ReservationEmailContext(**values)  # type: ignore[arg-type]


class InMemoryReservationEmailContexts(ReservationEmailContextReader):
    def __init__(self, context: ReservationEmailContext | None = None) -> None:
        self.context = sample_context() if context is None else context
        self.missing = False

    async def get(self, reservation_id: int) -> ReservationEmailContext | None:
        return None if self.missing else self.context
