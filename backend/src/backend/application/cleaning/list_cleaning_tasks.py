from collections.abc import Sequence
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from backend.domain.cleaning import CleaningTaskCard, CleaningTaskFilters
from backend.domain.hotels import DEFAULT_HOTEL_TIMEZONE
from backend.domain.ports import CleaningTaskReader, Clock, HotelProfileReader


class ListCleaningTasks:
    """The cleaning screen (HU-25): the open tasks plus the ones finished today.

    «Today» is the calendar day in the time zone of the hotel, not the one of the server or the
    browser: a task finished at 23:30 of the hotel is of that day even if it is already tomorrow in UTC.
    The reader answers with a fixed number of queries, however many tasks there are.
    """

    def __init__(
        self, reader: CleaningTaskReader, hotel_profiles: HotelProfileReader, clock: Clock
    ) -> None:
        self._reader = reader
        self._hotel_profiles = hotel_profiles
        self._clock = clock

    async def execute(self, filters: CleaningTaskFilters) -> Sequence[CleaningTaskCard]:
        profile = await self._hotel_profiles.get_current()
        timezone = ZoneInfo(profile.timezone if profile is not None else DEFAULT_HOTEL_TIMEZONE)
        today = self._clock.now().astimezone(timezone).date()
        day_start = datetime.combine(today, time.min, tzinfo=timezone)
        # Local midnights, so the day of a daylight saving change is 23 or 25 hours long, not 24.
        day_end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=timezone)
        return await self._reader.list_tasks(filters, day_start, day_end)
