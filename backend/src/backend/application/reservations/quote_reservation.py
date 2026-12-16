from collections.abc import Sequence

from backend.application.reservations.reservation_plan import (
    ReservationPlan,
    ReservationPlanner,
    RoomRequest,
)
from backend.domain.availability import StayRange


class QuoteReservation:
    """The total, the deposit and the hold of a reservation before it is saved (RF-17).

    It also checks that the rooms are still free, so the receptionist learns about a taken room
    (409 `room_not_available`) before filling in the rest. Nothing is written.
    """

    def __init__(self, planner: ReservationPlanner) -> None:
        self._planner = planner

    async def execute(self, stay: StayRange, requests: Sequence[RoomRequest]) -> ReservationPlan:
        plan = await self._planner.plan(stay, requests)
        await self._planner.ensure_rooms_are_free(plan)
        return plan
