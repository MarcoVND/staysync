from dataclasses import dataclass
from decimal import Decimal

from backend.application.shared.require_found import require_found
from backend.domain.enums import ReservationStatus
from backend.domain.ports import HotelPoliciesRepository, ReservationReader
from backend.domain.reservations import (
    ReservationAction,
    ReservationDetail,
    StatusChange,
    allowed_actions,
    previous_status,
)

DEFAULT_TIMEZONE = "America/Mexico_City"


@dataclass(frozen=True, slots=True)
class ReservationView:
    """The reservation, what its status allows to do with it and the time zone of the hotel."""

    detail: ReservationDetail
    allowed_actions: tuple[ReservationAction, ...]
    hotel_timezone: str

    @property
    def rollback_target(self) -> ReservationStatus | None:
        """The status «Regresar estado» goes back to, when the status allows that action."""
        if ReservationAction.ROLLBACK_STATUS not in self.allowed_actions:
            return None
        return previous_status(self.detail.status)


class GetReservation:
    """The detail screen: the API says which actions the current status allows, the screen shows only those.

    Registering a payment also needs something left to pay.
    """

    def __init__(self, reader: ReservationReader, policies: HotelPoliciesRepository) -> None:
        self._reader = reader
        self._policies = policies

    async def execute(self, reservation_id: int) -> ReservationView:
        detail = require_found("reservation", await self._reader.get_detail(reservation_id))
        actions = tuple(
            action
            for action in allowed_actions(detail.status)
            if action is not ReservationAction.REGISTER_PAYMENT
            or detail.account.balance_due > Decimal(0)
        )
        policies = await self._policies.get()
        timezone = policies.values.timezone if policies else DEFAULT_TIMEZONE
        return ReservationView(detail=detail, allowed_actions=actions, hotel_timezone=timezone)


class ListReservationStatusHistory:
    """The «Historial de estados» tab: every change, the oldest first, with its author (empty = system)."""

    def __init__(self, reader: ReservationReader) -> None:
        self._reader = reader

    async def execute(self, reservation_id: int) -> list[StatusChange]:
        return require_found("reservation", await self._reader.list_status_history(reservation_id))
