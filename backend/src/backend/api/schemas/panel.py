from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.panel import DailyPanel, PanelCashShift, PanelReservation, RoomStatusCount


class PanelReservationResponse(BaseModel):
    id: int
    folio: str
    status: ReservationStatus
    guest_name: str
    room_codes: list[str]
    guests_count: int
    check_in_date: date
    check_out_date: date
    balance_due: Decimal
    hold_expires_at: datetime | None

    @classmethod
    def from_reservation(cls, reservation: PanelReservation) -> PanelReservationResponse:
        return cls(
            id=reservation.id,
            folio=reservation.folio,
            status=reservation.status,
            guest_name=reservation.guest_name,
            room_codes=list(reservation.room_codes),
            guests_count=reservation.guests_count,
            check_in_date=reservation.check_in_date,
            check_out_date=reservation.check_out_date,
            balance_due=reservation.balance_due,
            hold_expires_at=reservation.hold_expires_at,
        )


class RoomStatusCountResponse(BaseModel):
    status: RoomStatus
    count: int

    @classmethod
    def from_count(cls, counted: RoomStatusCount) -> RoomStatusCountResponse:
        return cls(status=counted.status, count=counted.count)


class PanelCashShiftResponse(BaseModel):
    id: int
    location_id: int
    location_name: str
    opened_at: datetime
    expected_cash: Decimal
    total_collected: Decimal

    @classmethod
    def from_shift(cls, shift: PanelCashShift) -> PanelCashShiftResponse:
        return cls(
            id=shift.shift_id,
            location_id=shift.location_id,
            location_name=shift.location_name,
            opened_at=shift.opened_at,
            expected_cash=shift.expected_cash,
            total_collected=shift.total_collected,
        )


class DailyPanelResponse(BaseModel):
    date: date
    arrivals: list[PanelReservationResponse]
    departures: list[PanelReservationResponse]
    expiring_holds: list[PanelReservationResponse]
    overdue_arrivals: list[PanelReservationResponse]
    room_status_counts: list[RoomStatusCountResponse]
    my_cash_shift: PanelCashShiftResponse | None

    @classmethod
    def from_panel(cls, panel: DailyPanel) -> DailyPanelResponse:
        def reservations(items: tuple[PanelReservation, ...]) -> list[PanelReservationResponse]:
            return [PanelReservationResponse.from_reservation(item) for item in items]

        return cls(
            date=panel.date,
            arrivals=reservations(panel.arrivals),
            departures=reservations(panel.departures),
            expiring_holds=reservations(panel.expiring_holds),
            overdue_arrivals=reservations(panel.overdue_arrivals),
            room_status_counts=[
                RoomStatusCountResponse.from_count(c) for c in panel.room_status_counts
            ],
            my_cash_shift=(
                PanelCashShiftResponse.from_shift(panel.my_cash_shift)
                if panel.my_cash_shift is not None
                else None
            ),
        )
