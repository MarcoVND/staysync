from dataclasses import dataclass

from backend.application.shared.require_found import require_found
from backend.domain.guests import Guest, GuestReservation
from backend.domain.ports import GuestRepository


@dataclass(frozen=True, slots=True)
class GuestDetail:
    guest: Guest
    reservations: list[GuestReservation]


class GetGuest:
    """A guest with the history of their reservations."""

    def __init__(self, guests: GuestRepository) -> None:
        self._guests = guests

    async def execute(self, guest_id: int) -> GuestDetail:
        guest = require_found("guest", await self._guests.get_by_id(guest_id))
        return GuestDetail(guest, await self._guests.list_reservations(guest.id))
