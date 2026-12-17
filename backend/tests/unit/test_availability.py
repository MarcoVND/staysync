"""HU-12: the availability rule, the stay range and the two queries, without a database."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.application.availability import (
    FindAvailableRooms,
    GetAvailabilityCalendar,
    HotelInventoryLoader,
)
from backend.domain.availability import (
    MAX_AVAILABILITY_NIGHTS,
    RoomBooking,
    StayRange,
    is_room_available,
)
from backend.domain.enums import ReservationStatus, RoomCategory, RoomStatus
from backend.domain.errors import FieldValidationError
from backend.domain.ports import RoomBookingRepository
from backend.domain.room_types import RoomType
from backend.domain.rooms import Room, RoomLocationSummary, RoomTypeSummary
from backend.domain.seasons import Season, SeasonRate
from tests.unit.fakes import (
    InMemoryRoomRepository,
    InMemoryRoomTypeRepository,
    InMemorySeasonRepository,
)

STAY = StayRange(date(2026, 3, 10), date(2026, 3, 13))  # nights of the 10th, 11th and 12th
DOUBLE_SUMMARY = RoomTypeSummary(1, "Doble", RoomCategory.ROOM)
DOUBLE = RoomType(
    id=1,
    name="Doble",
    category=RoomCategory.ROOM,
    description=None,
    included_capacity=2,
    max_capacity=4,
    base_price=Decimal("800.00"),
    extra_person_price=Decimal("150.00"),
    is_active=True,
)
ROOM = Room(
    id=1,
    code="101",
    location=RoomLocationSummary(1, "Centro"),
    room_type=DOUBLE_SUMMARY,
    status=RoomStatus.AVAILABLE,
    is_active=True,
    notes=None,
)


def booking(
    check_in: date,
    check_out: date,
    *,
    room_id: int = 1,
    released_at: datetime | None = None,
    status: ReservationStatus = ReservationStatus.CONFIRMED,
) -> RoomBooking:
    return RoomBooking(
        room_id=room_id,
        reservation_id=10,
        folio="R-0001",
        status=status,
        guest_name="Lucía Pérez",
        check_in=check_in,
        check_out=check_out,
        released_at=released_at,
    )


def available(bookings: list[RoomBooking], *, room: Room = ROOM, guests: int = 2) -> bool:
    return is_room_available(room, DOUBLE, bookings, STAY, guests)


# --- The stay range: [check_in, check_out) ---


def test_a_stay_needs_the_check_out_after_the_check_in():
    with pytest.raises(FieldValidationError) as error:
        StayRange.validated(date(2026, 3, 10), date(2026, 3, 10))

    assert error.value.field == "check_out"
    assert error.value.message == "La salida debe ser posterior a la llegada"


def test_a_range_cannot_pass_the_maximum_of_days():
    first = date(2026, 1, 1)
    StayRange.validated(first, date(2026, 4, 3))  # 92 nights
    assert MAX_AVAILABILITY_NIGHTS == 92

    with pytest.raises(FieldValidationError, match="92"):
        StayRange.validated(first, date(2026, 4, 4))


def test_the_nights_of_a_stay_exclude_the_check_out_day():
    assert STAY.nights == 3
    assert list(STAY.days()) == [date(2026, 3, 10), date(2026, 3, 11), date(2026, 3, 12)]
    assert STAY.last_night == date(2026, 3, 12)


# --- The availability rule ---


def test_a_room_without_reservations_is_free():
    assert available([])


@pytest.mark.parametrize(
    ("check_in", "check_out"),
    [
        (date(2026, 3, 8), date(2026, 3, 11)),  # starts before, ends inside
        (date(2026, 3, 12), date(2026, 3, 15)),  # starts on the last night
        (date(2026, 3, 11), date(2026, 3, 12)),  # inside
        (date(2026, 3, 1), date(2026, 3, 31)),  # covers the whole stay
        (date(2026, 3, 10), date(2026, 3, 13)),  # identical
    ],
)
def test_an_overlapping_reservation_blocks_the_room(check_in: date, check_out: date):
    assert not available([booking(check_in, check_out)])


@pytest.mark.parametrize(
    ("check_in", "check_out"),
    [
        (date(2026, 3, 7), date(2026, 3, 10)),  # leaves the morning the stay arrives
        (date(2026, 3, 13), date(2026, 3, 16)),  # arrives the day the stay leaves
    ],
)
def test_a_reservation_that_only_touches_the_edge_does_not_block(check_in: date, check_out: date):
    assert available([booking(check_in, check_out)])


def test_a_released_reservation_does_not_block_the_room():
    released = booking(STAY.check_in, STAY.check_out, released_at=datetime(2026, 3, 1, tzinfo=UTC))

    assert available([released])


@pytest.mark.parametrize("status", list(ReservationStatus))
def test_only_released_at_decides_the_hold_not_the_reservation_status(status: ReservationStatus):
    assert not available([booking(STAY.check_in, STAY.check_out, status=status)])


def test_an_inactive_room_is_not_available():
    assert not available([], room=replace(ROOM, is_active=False))


def test_an_out_of_service_room_is_not_available():
    assert not available([], room=replace(ROOM, status=RoomStatus.OUT_OF_SERVICE))


@pytest.mark.parametrize("status", [RoomStatus.OCCUPIED, RoomStatus.DIRTY, RoomStatus.CLEANING])
def test_the_operational_status_of_today_does_not_block_a_stay(status: RoomStatus):
    assert available([], room=replace(ROOM, status=status))


def test_the_maximum_capacity_must_cover_the_guests():
    assert available([], guests=4)
    assert not available([], guests=5)


def test_a_room_of_an_inactive_type_is_not_available():
    assert not is_room_available(ROOM, replace(DOUBLE, is_active=False), [], STAY, 1)


# --- The queries ---


class InMemoryRoomBookingRepository(RoomBookingRepository):
    def __init__(self) -> None:
        self.bookings: list[RoomBooking] = []
        self.calls = 0
        self.locked: list[list[int]] = []

    async def list_holding(self, check_in: date, check_out: date) -> list[RoomBooking]:
        self.calls += 1
        return [
            b
            for b in self.bookings
            if b.released_at is None and b.check_in < check_out and b.check_out > check_in
        ]

    async def lock_rooms(self, room_ids: Sequence[int]) -> None:
        self.locked.append(list(room_ids))


class World:
    def __init__(self) -> None:
        self.rooms = InMemoryRoomRepository()
        self.rooms.locations = {1: "Centro", 2: "Torre"}
        self.rooms.room_types = {1: DOUBLE_SUMMARY}
        self.room_types = InMemoryRoomTypeRepository()
        self.room_types.seed(DOUBLE)
        self.seasons = InMemorySeasonRepository()
        self.bookings = InMemoryRoomBookingRepository()
        inventory = HotelInventoryLoader(self.rooms, self.room_types, self.bookings)
        self.find = FindAvailableRooms(inventory, self.seasons)
        self.calendar = GetAvailabilityCalendar(inventory)

    def add_room(self, room_id: int, code: str, location_id: int = 1, **changes: object) -> Room:
        room = replace(
            ROOM,
            id=room_id,
            code=code,
            location=RoomLocationSummary(location_id, self.rooms.locations[location_id]),
            **changes,  # type: ignore[arg-type]
        )
        return self.rooms.seed(room)


@pytest.fixture
def world() -> World:
    return World()


async def test_the_search_lists_only_the_free_rooms_with_their_rate(world: World):
    world.add_room(1, "101")
    world.add_room(2, "102")
    world.add_room(3, "103", status=RoomStatus.OUT_OF_SERVICE)
    world.add_room(4, "104", is_active=False)
    world.bookings.bookings.append(booking(date(2026, 3, 11), date(2026, 3, 12), room_id=2))

    result = await world.find.execute(STAY, guests=2)

    assert [found.room.code for found in result.rooms] == ["101"]
    assert result.rooms[0].nightly_rate == Decimal("800.00")
    assert result.rooms[0].estimated_total == Decimal("2400.00")


async def test_the_rooms_of_the_reservation_being_changed_count_as_free(world: World):
    world.add_room(1, "101")
    world.add_room(2, "102")
    world.bookings.bookings.append(booking(date(2026, 3, 11), date(2026, 3, 12), room_id=1))
    world.bookings.bookings.append(
        replace(booking(date(2026, 3, 10), date(2026, 3, 13), room_id=2), reservation_id=77)
    )

    taken = await world.find.execute(STAY, guests=2)
    changing = await world.find.execute(STAY, guests=2, ignoring_reservation_id=77)

    assert [found.room.code for found in taken.rooms] == []
    assert [found.room.code for found in changing.rooms] == [
        "102"
    ]  # the other reservation still blocks 101


async def test_the_rate_includes_the_extra_people_and_the_season(world: World):
    world.add_room(1, "101")
    world.seasons.seed(
        Season(
            1,
            "Primavera",
            date(2026, 3, 12),
            date(2026, 3, 20),
            0,
            (SeasonRate(1, Decimal("1100.00")),),
            True,
        )
    )

    result = await world.find.execute(STAY, guests=3)

    # 800 + 800 + 1100 for the rooms, plus 3 nights of 150 for the third person.
    assert result.rooms[0].estimated_total == Decimal("3150.00")
    assert result.rooms[0].nightly_rate == Decimal("1050.00")


async def test_the_search_filters_by_location_type_and_capacity(world: World):
    world.add_room(1, "101", location_id=1)
    world.add_room(2, "201", location_id=2)

    by_location = await world.find.execute(STAY, guests=1, location_id=2)
    too_many = await world.find.execute(STAY, guests=5)

    assert [found.room.code for found in by_location.rooms] == ["201"]
    assert too_many.rooms == []
    assert (await world.find.execute(STAY, guests=1, room_type_id=99)).rooms == []


async def test_the_search_rejects_less_than_one_guest(world: World):
    with pytest.raises(FieldValidationError, match="al menos una persona"):
        await world.find.execute(STAY, guests=0)


async def test_the_number_of_reads_does_not_grow_with_the_rooms(world: World):
    for room_id in range(1, 31):
        world.add_room(room_id, str(100 + room_id))

    await world.find.execute(STAY, guests=1)
    await world.calendar.execute(STAY)

    assert world.bookings.calls == 2  # one read per query, not one per room


async def test_the_calendar_groups_rooms_by_location_and_keeps_out_of_service_ones(world: World):
    world.add_room(1, "101")
    world.add_room(2, "201", location_id=2, status=RoomStatus.OUT_OF_SERVICE)
    world.add_room(3, "102", is_active=False)
    world.bookings.bookings.append(booking(date(2026, 3, 9), date(2026, 3, 11), room_id=1))
    world.bookings.bookings.append(
        booking(
            date(2026, 3, 10),
            date(2026, 3, 11),
            room_id=1,
            released_at=datetime(2026, 3, 1, tzinfo=UTC),
        )
    )

    calendar = await world.calendar.execute(STAY)

    assert [
        (location.name, [r.room.code for r in location.rooms]) for location in calendar.locations
    ] == [
        ("Centro", ["101"]),
        ("Torre", ["201"]),
    ]
    assert len(calendar.locations[0].rooms[0].bookings) == 1
    assert calendar.locations[1].rooms[0].room.status is RoomStatus.OUT_OF_SERVICE
