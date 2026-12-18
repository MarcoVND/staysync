from backend.application.reservations.get_reservation import DEFAULT_TIMEZONE
from backend.domain.panel import (
    DailyPanel,
    PanelCashShift,
    counts_for_every_status,
    hold_alert_deadline,
    hotel_today,
)
from backend.domain.ports import (
    CashShiftReader,
    CashShiftRepository,
    Clock,
    DailyPanelReader,
    HotelPoliciesRepository,
)


class GetDailyPanel:
    """The home screen (HU-45): arrivals, departures, holds, late arrivals, room states and the shift of the user.

    «Today» is the day it is in the time zone of the hotel (`hotel_settings.timezone`). The shift is
    always the viewer's own, whatever the location filter says.
    """

    def __init__(
        self,
        reader: DailyPanelReader,
        policies: HotelPoliciesRepository,
        shifts: CashShiftRepository,
        shift_reader: CashShiftReader,
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._policies = policies
        self._shifts = shifts
        self._shift_reader = shift_reader
        self._clock = clock

    async def execute(self, user_id: int, location_id: int | None = None) -> DailyPanel:
        now = self._clock.now()
        policies = await self._policies.get()
        timezone = policies.values.timezone if policies else DEFAULT_TIMEZONE
        today = hotel_today(now, timezone)
        return DailyPanel(
            date=today,
            arrivals=tuple(await self._reader.arrivals_on(today, location_id)),
            departures=tuple(await self._reader.departures_on(today, location_id)),
            expiring_holds=tuple(
                await self._reader.holds_ending_before(
                    hold_alert_deadline(now, timezone), location_id
                )
            ),
            overdue_arrivals=tuple(await self._reader.overdue_arrivals_before(today, location_id)),
            room_status_counts=counts_for_every_status(
                await self._reader.count_rooms_by_status(location_id)
            ),
            my_cash_shift=await self._my_cash_shift(user_id),
        )

    async def _my_cash_shift(self, user_id: int) -> PanelCashShift | None:
        shift = await self._shifts.get_open_by_user(user_id)
        if shift is None:
            return None
        summary = await self._shift_reader.get_summary(shift.id)
        if summary is None:
            return None
        return PanelCashShift(
            shift_id=shift.id,
            location_id=shift.location_id,
            location_name=shift.location_name,
            opened_at=shift.opened_at,
            expected_cash=summary.expected_cash,
            total_collected=summary.total_collected,
        )
