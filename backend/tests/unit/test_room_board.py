"""HU-24: who sees which rooms of the board, and what the use case asks of the reader."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from backend.application.room_board import GetRoomBoard
from backend.domain.enums import RoomStatus
from backend.domain.ports import RoomBoardReader
from backend.domain.room_board import (
    BoardMaintenance,
    BoardRoom,
    BoardRoomType,
    RoomBoardFilters,
    next_arrival_applies,
    scoped_filters,
)
from backend.domain.rooms import RoomLocationSummary
from backend.domain.users import User, UserRole
from tests.unit.fakes import FakeClock, FakeHotelProfileReader

CENTRO = 1
NORTE = 2


def user(role: UserRole, location_id: int | None = None) -> User:
    return User(
        id=5,
        hotel_id=1,
        full_name="Persona",
        email="persona@hotel.mx",
        password_hash=None,
        role=role,
        location_id=location_id,
        is_active=True,
    )


@pytest.mark.parametrize("role", [UserRole.MANAGER, UserRole.RECEPTIONIST])
def test_the_front_desk_roles_keep_the_filters_they_ask_for(role: UserRole):
    filters = RoomBoardFilters(location_id=NORTE, status=RoomStatus.DIRTY)

    assert scoped_filters(filters, role, CENTRO) == filters
    assert scoped_filters(RoomBoardFilters(), role, None) == RoomBoardFilters()


def test_the_cleaning_staff_is_limited_to_their_location_whatever_they_ask():
    everywhere = scoped_filters(RoomBoardFilters(), UserRole.HOUSEKEEPING, CENTRO)
    own = scoped_filters(
        RoomBoardFilters(location_id=CENTRO, status=RoomStatus.DIRTY), UserRole.HOUSEKEEPING, CENTRO
    )

    assert everywhere == RoomBoardFilters(location_id=CENTRO)
    assert own == RoomBoardFilters(location_id=CENTRO, status=RoomStatus.DIRTY)


def test_the_cleaning_staff_asking_for_another_location_gets_nothing():
    filters = RoomBoardFilters(location_id=NORTE)

    assert scoped_filters(filters, UserRole.HOUSEKEEPING, CENTRO) is None


def test_a_cleaning_user_without_location_sees_nothing():
    assert scoped_filters(RoomBoardFilters(), UserRole.HOUSEKEEPING, None) is None


def test_only_a_room_that_is_not_occupied_waits_for_an_arrival():
    assert {status for status in RoomStatus if next_arrival_applies(status)} == set(RoomStatus) - {
        RoomStatus.OCCUPIED
    }


def board_room(room_id: int = 1) -> BoardRoom:
    return BoardRoom(
        id=room_id,
        code="101",
        room_type=BoardRoomType(id=1, name="Doble"),
        location=RoomLocationSummary(id=CENTRO, name="Centro"),
        status=RoomStatus.AVAILABLE,
        current_stay=None,
        next_arrival=None,
        cleaning_task=None,
        maintenance=BoardMaintenance(count=0, reports=()),
    )


class RecordingReader(RoomBoardReader):
    def __init__(self) -> None:
        self.calls: list[tuple[RoomBoardFilters, date]] = []

    async def list_board(self, filters: RoomBoardFilters, today: date) -> Sequence[BoardRoom]:
        self.calls.append((filters, today))
        return [board_room()]


def use_case(reader: RoomBoardReader, now: datetime) -> GetRoomBoard:
    return GetRoomBoard(reader, FakeHotelProfileReader(), FakeClock(now))


async def test_the_reader_gets_the_scoped_filters_and_the_day_of_the_hotel():
    reader = RecordingReader()
    # 03:00 UTC of the 2nd is still the 1st at the hotel (Mexico City, UTC-6).
    board = use_case(reader, datetime(2026, 1, 2, 3, 0, tzinfo=UTC))

    rooms = await board.execute(user(UserRole.HOUSEKEEPING, CENTRO), RoomBoardFilters())

    assert [room.id for room in rooms] == [1]
    assert reader.calls == [(RoomBoardFilters(location_id=CENTRO), date(2026, 1, 1))]


async def test_nothing_is_read_when_the_user_may_not_see_any_room():
    reader = RecordingReader()
    board = use_case(reader, datetime(2026, 1, 1, 8, 0, tzinfo=UTC))

    nobody = await board.execute(user(UserRole.HOUSEKEEPING), RoomBoardFilters())
    elsewhere = await board.execute(
        user(UserRole.HOUSEKEEPING, CENTRO), replace(RoomBoardFilters(), location_id=NORTE)
    )

    assert nobody == elsewhere == []
    assert reader.calls == []
