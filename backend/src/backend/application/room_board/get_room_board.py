from datetime import date
from zoneinfo import ZoneInfo

from backend.domain.hotels import DEFAULT_HOTEL_TIMEZONE
from backend.domain.ports import Clock, HotelProfileReader, RoomBoardReader
from backend.domain.room_board import BoardRoom, RoomBoardFilters, scoped_filters
from backend.domain.users import User


class GetRoomBoard:
    """The room status board (HU-24): the active rooms by location and code, each with its guest or next arrival,
    its open cleaning task and its open maintenance reports.

    «Next arrival» is counted from today in the time zone of the hotel. The cleaning staff only sees
    their own location (`scoped_filters`). The reader answers with a fixed number of queries, however
    many rooms there are.
    """

    def __init__(
        self, reader: RoomBoardReader, hotel_profiles: HotelProfileReader, clock: Clock
    ) -> None:
        self._reader = reader
        self._hotel_profiles = hotel_profiles
        self._clock = clock

    async def execute(self, user: User, filters: RoomBoardFilters) -> list[BoardRoom]:
        allowed = scoped_filters(filters, user.role, user.location_id)
        if allowed is None:
            return []
        return list(await self._reader.list_board(allowed, await self._today()))

    async def _today(self) -> date:
        profile = await self._hotel_profiles.get_current()
        timezone = profile.timezone if profile is not None else DEFAULT_HOTEL_TIMEZONE
        return self._clock.now().astimezone(ZoneInfo(timezone)).date()
