"""HU-13: the deposit, the hold, the capacity, the guest search and the creation of a reservation, without a database."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.application.guests import (
    CreateGuest,
    CreateGuestCommand,
    GuestFieldRules,
    SearchGuests,
    UpdateGuest,
    UpdateGuestCommand,
)
from backend.application.reservations import (
    CreateReservation,
    CreateReservationCommand,
    QuoteReservation,
    ReservationPlanner,
    RoomRequest,
)
from backend.domain.audit import AuditActor
from backend.domain.availability import RoomBooking, StayRange
from backend.domain.enums import ReservationSource, ReservationStatus
from backend.domain.errors import (
    ConflictError,
    FieldValidationError,
    InvalidReferenceError,
    ResourceNotFoundError,
    RoomNotAvailableError,
)
from backend.domain.guests import (
    Guest,
    GuestReservation,
    GuestValues,
    normalize_search_text,
    search_terms,
)
from backend.domain.ports import DocumentNumberGenerator, GuestRepository, ReservationRepository
from backend.domain.reservations import (
    ExpiredHold,
    NewReservation,
    NewReservationRoom,
    deposit_required,
    ensure_guests_fit,
    extra_persons,
    hold_expiration,
)
from backend.domain.unset import UNSET
from tests.unit.fakes import (
    FakeClock,
    InMemoryRoomRepository,
    InMemoryRoomTypeRepository,
    InMemorySeasonRepository,
    RecordingAuditLog,
)
from tests.unit.policy_fakes import InMemoryHotelPoliciesRepository
from tests.unit.test_availability import (
    DOUBLE,
    DOUBLE_SUMMARY,
    ROOM,
    InMemoryRoomBookingRepository,
)

STAY = StayRange(date(2026, 3, 10), date(2026, 3, 13))  # 3 nights
ACTOR = AuditActor.hotel_user(7)
NOW = datetime(2026, 3, 1, 15, 0, tzinfo=UTC)


# --- Pure rules ---


@pytest.mark.parametrize(
    ("total", "percentage", "expected"),
    [
        ("2400.00", "50.00", "1200.00"),
        ("1000.00", "33.33", "333.30"),
        ("100.05", "50.00", "50.03"),  # 50.025 rounds half up, like the view of the database
        ("500.00", "0.00", "0.00"),
        ("500.00", "100.00", "500.00"),
    ],
)
def test_the_deposit_is_the_percentage_of_the_total_rounded_to_the_cent(
    total: str, percentage: str, expected: str
):
    assert deposit_required(Decimal(total), Decimal(percentage)) == Decimal(expected)


def test_the_hold_ends_the_hours_of_the_policy_after_the_creation():
    assert hold_expiration(NOW, 24) == datetime(2026, 3, 2, 15, 0, tzinfo=UTC)
    assert hold_expiration(NOW, 6) == datetime(2026, 3, 1, 21, 0, tzinfo=UTC)


def test_people_above_the_included_capacity_are_extra_but_below_the_maximum_are_allowed():
    assert extra_persons(DOUBLE, 2) == 0
    assert extra_persons(DOUBLE, 1) == 0
    assert extra_persons(DOUBLE, 4) == 2
    ensure_guests_fit(DOUBLE, "101", 4)  # the maximum is allowed


def test_people_above_the_maximum_capacity_are_refused_with_the_room_in_the_message():
    with pytest.raises(FieldValidationError) as error:
        ensure_guests_fit(DOUBLE, "101", 5)

    assert error.value.field == "guests"
    assert "101" in error.value.message
    assert "4" in error.value.message


def test_the_search_ignores_letter_case_and_accents():
    assert normalize_search_text("JOSÉ Muñoz") == "jose munoz"
    assert search_terms("  Ñandú   LÓPEZ ") == ("nandu", "lopez")
    assert search_terms("") == ()
    assert search_terms(None) == ()


# --- Guests ---


class InMemoryGuestRepository(GuestRepository):
    def __init__(self) -> None:
        self.guests: dict[int, Guest] = {}
        self.writes = 0
        self.searched: list[tuple[tuple[str, ...], int]] = []

    def seed(self, guest_id: int = 1, full_name: str = "Lucía Pérez", **changes: object) -> Guest:
        guest = Guest(
            id=guest_id,
            full_name=full_name,
            phone="5551234567",
            email=None,
            origin=None,
            notes=None,
            created_at=NOW,
        )
        self.guests[guest_id] = replace(guest, **changes)  # type: ignore[arg-type]
        return self.guests[guest_id]

    async def search(self, terms: tuple[str, ...], limit: int) -> list[Guest]:
        self.searched.append((tuple(terms), limit))
        return list(self.guests.values())

    async def get_by_id(self, guest_id: int) -> Guest | None:
        return self.guests.get(guest_id)

    async def add(self, values: GuestValues) -> Guest:
        self.writes += 1
        guest_id = len(self.guests) + 1
        self.guests[guest_id] = Guest(guest_id, **vars_of(values), created_at=NOW)
        return self.guests[guest_id]

    async def update(self, guest_id: int, values: GuestValues) -> Guest:
        self.writes += 1
        self.guests[guest_id] = replace(self.guests[guest_id], **vars_of(values))
        return self.guests[guest_id]

    async def list_reservations(self, guest_id: int) -> list[GuestReservation]:
        return []


def vars_of(values: GuestValues) -> dict[str, object]:
    return {field: getattr(values, field) for field in GuestValues.__dataclass_fields__}


VALID_GUEST = GuestValues(full_name="  Ana Ruiz ", phone=" 55 1234 5678 ", email="  ")


def test_the_guest_fields_are_trimmed_and_the_empty_optional_ones_become_none():
    values = GuestFieldRules.normalized(VALID_GUEST)

    assert values == GuestValues("Ana Ruiz", "55 1234 5678", None, None, None)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"full_name": "  "}, "full_name"),
        ({"full_name": "x" * 151}, "full_name"),
        ({"phone": ""}, "phone"),
        ({"phone": "12345"}, "phone"),
        ({"phone": "abc1234567"}, "phone"),
        ({"email": "sin-arroba"}, "email"),
        ({"origin": "x" * 121}, "origin"),
    ],
)
def test_a_wrong_guest_field_is_refused_next_to_that_field(changes: dict[str, str], field: str):
    with pytest.raises(FieldValidationError) as error:
        GuestFieldRules.normalized(replace(VALID_GUEST, **changes))

    assert error.value.field == field


async def test_searching_guests_sends_the_normalized_words_and_caps_the_limit():
    guests = InMemoryGuestRepository()

    await SearchGuests(guests).execute("JOSÉ  Muñoz", limit=500)

    assert guests.searched == [(("jose", "munoz"), 50)]


async def test_creating_a_guest_saves_it_and_audits_it():
    guests, audit = InMemoryGuestRepository(), RecordingAuditLog()

    guest = await CreateGuest(guests, audit).execute(CreateGuestCommand(VALID_GUEST, ACTOR))

    assert guest.full_name == "Ana Ruiz"
    assert [entry.action for entry in audit.entries] == ["guest_created"]


async def test_correcting_a_guest_changes_only_what_was_sent_and_clears_with_none():
    guests, audit = InMemoryGuestRepository(), RecordingAuditLog()
    guests.seed(1, email="ana@correo.mx", origin="Puebla")

    updated = await UpdateGuest(guests, audit).execute(
        UpdateGuestCommand(guest_id=1, actor=ACTOR, phone="5559876543", email=None)
    )

    assert (updated.phone, updated.email, updated.origin) == ("5559876543", None, "Puebla")
    assert [entry.action for entry in audit.entries] == ["guest_updated"]


async def test_correcting_nothing_writes_nothing():
    guests, audit = InMemoryGuestRepository(), RecordingAuditLog()
    guests.seed(1)

    await UpdateGuest(guests, audit).execute(
        UpdateGuestCommand(guest_id=1, actor=ACTOR, full_name=UNSET, phone="5551234567")
    )

    assert guests.writes == 0
    assert audit.entries == []


async def test_correcting_an_unknown_guest_is_not_found():
    with pytest.raises(ResourceNotFoundError):
        await UpdateGuest(InMemoryGuestRepository(), RecordingAuditLog()).execute(
            UpdateGuestCommand(guest_id=99, actor=ACTOR)
        )


# --- Reservations ---


class InMemoryReservationRepository(ReservationRepository):
    def __init__(self, bookings: InMemoryRoomBookingRepository) -> None:
        self._bookings = bookings
        self.saved: list[NewReservation] = []
        self.overlap_on_add = False

    async def add(self, new_reservation: NewReservation) -> int:
        if self.overlap_on_add:
            raise RoomNotAvailableError([room.room_id for room in new_reservation.rooms])
        self.saved.append(new_reservation)
        return len(self.saved)

    async def replace_stay(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        raise NotImplementedError

    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        raise NotImplementedError

    async def rollback_status(self, *args: object) -> tuple[int, ...]:
        raise NotImplementedError

    async def claim_expired_holds(self, now: datetime) -> list[ExpiredHold]:
        raise NotImplementedError

    async def cancel_expired_hold(self, hold: ExpiredHold, now: datetime) -> ExpiredHold:
        raise NotImplementedError

    async def close_reservation(self, *args: object) -> tuple[int, ...]:
        raise NotImplementedError


class SequentialNumbers(DocumentNumberGenerator):
    def __init__(self) -> None:
        self.asked_for: list[int] = []

    async def next_reservation_folio(self, hotel_id: int) -> str:
        self.asked_for.append(hotel_id)
        return f"R-{len(self.asked_for):06d}"

    async def next_receipt_number(self, hotel_id: int) -> str:
        raise NotImplementedError


class Hotel:
    def __init__(self) -> None:
        self.clock = FakeClock(NOW)
        self.rooms = InMemoryRoomRepository()
        self.rooms.room_types = {1: DOUBLE_SUMMARY}
        self.rooms.seed(ROOM)
        self.rooms.seed(replace(ROOM, id=2, code="102"))
        self.room_types = InMemoryRoomTypeRepository()
        self.room_types.seed(DOUBLE)
        self.seasons = InMemorySeasonRepository()
        self.policies = InMemoryHotelPoliciesRepository()
        self.bookings = InMemoryRoomBookingRepository()
        self.guests = InMemoryGuestRepository()
        self.reservations = InMemoryReservationRepository(self.bookings)
        self.numbers = SequentialNumbers()
        self.audit = RecordingAuditLog()
        self.planner = ReservationPlanner(
            self.rooms,
            self.room_types,
            self.seasons,
            self.policies,
            self.bookings,
            self.clock,
        )
        self.create = CreateReservation(
            self.planner,
            self.guests,
            self.bookings,
            self.reservations,
            self.numbers,
            self.audit,
        )
        self.quote = QuoteReservation(self.planner)

    def command(self, **changes: object) -> CreateReservationCommand:
        values: dict[str, object] = {
            "hotel_id": 5,
            "user_id": 7,
            "stay": STAY,
            "rooms": [RoomRequest(1, 2)],
            "source": ReservationSource.PHONE,
            "new_guest": VALID_GUEST,
        }
        return CreateReservationCommand(**(values | changes))  # type: ignore[arg-type]

    def book(self, room_id: int = 1, **changes: object) -> None:
        self.bookings.bookings.append(
            RoomBooking(
                room_id=room_id,
                reservation_id=99,
                folio="R-000099",
                status=ReservationStatus.CONFIRMED,
                guest_name="Otro",
                check_in=date(2026, 3, 11),
                check_out=date(2026, 3, 12),
                **changes,  # type: ignore[arg-type]
            )
        )


@pytest.fixture
def hotel() -> Hotel:
    return Hotel()


async def test_a_reservation_is_saved_pending_the_deposit_with_the_folio_and_frozen_nights(
    hotel: Hotel,
):
    created = await hotel.create.execute(hotel.command(rooms=[RoomRequest(1, 3)]))

    assert (created.folio, created.status) == ("R-000001", ReservationStatus.PENDING_DEPOSIT)
    assert hotel.numbers.asked_for == [5]
    saved = hotel.reservations.saved[0]
    assert saved.deposit_percentage == Decimal("50.00")
    assert saved.hold_expires_at == datetime(2026, 3, 2, 15, 0, tzinfo=UTC)
    assert saved.created_by == 7
    (room,) = saved.rooms
    assert [night.night for night in room.nights] == [
        date(2026, 3, 10),
        date(2026, 3, 11),
        date(2026, 3, 12),
    ]
    assert {(n.room_rate, n.extra_persons, n.extra_person_rate) for n in room.nights} == {
        (Decimal("800.00"), 1, Decimal("150.00"))
    }
    # 3 nights of 800 plus 3 nights of the third person; 50 % of it is the deposit.
    assert created.plan.total == Decimal("2850.00")
    assert created.deposit_required == Decimal("1425.00")
    assert [entry.action for entry in hotel.audit.entries] == [
        "guest_created",
        "reservation_created",
    ]


async def test_the_rooms_are_locked_before_the_availability_is_checked_again(hotel: Hotel):
    await hotel.create.execute(hotel.command(rooms=[RoomRequest(2, 2), RoomRequest(1, 2)]))

    assert hotel.bookings.locked == [[1, 2]]  # always in id order


async def test_a_room_taken_in_the_meantime_is_refused_and_nothing_is_saved(hotel: Hotel):
    hotel.book(room_id=2)

    with pytest.raises(RoomNotAvailableError) as error:
        await hotel.create.execute(hotel.command(rooms=[RoomRequest(1, 2), RoomRequest(2, 2)]))

    assert error.value.code == "room_not_available"
    assert error.value.details == {"room_ids": [2]}
    assert isinstance(error.value, ConflictError)
    assert hotel.reservations.saved == []
    assert hotel.guests.writes == 0  # the new guest is registered only after the rooms are secured
    assert hotel.numbers.asked_for == []


async def test_a_released_booking_does_not_block_the_room(hotel: Hotel):
    hotel.book(released_at=NOW)

    created = await hotel.create.execute(hotel.command())

    assert created.id == 1


async def test_people_above_the_maximum_capacity_are_refused_before_locking(hotel: Hotel):
    with pytest.raises(FieldValidationError):
        await hotel.create.execute(hotel.command(rooms=[RoomRequest(1, 5)]))

    assert hotel.bookings.locked == []


async def test_people_above_the_included_capacity_are_allowed_and_quoted_as_extra(hotel: Hotel):
    plan = await hotel.quote.execute(STAY, [RoomRequest(1, 4)])

    (room,) = plan.rooms
    assert (room.extra_persons, room.total) == (2, Decimal("3300.00"))


async def test_the_quote_adds_the_rooms_and_reports_the_deposit_and_the_hold(hotel: Hotel):
    plan = await hotel.quote.execute(STAY, [RoomRequest(1, 2), RoomRequest(2, 2)])

    assert plan.total == Decimal("4800.00")
    assert plan.deposit_required == Decimal("2400.00")
    assert plan.hold_expires_at == datetime(2026, 3, 2, 15, 0, tzinfo=UTC)


async def test_the_quote_also_refuses_a_taken_room(hotel: Hotel):
    hotel.book()

    with pytest.raises(RoomNotAvailableError):
        await hotel.quote.execute(STAY, [RoomRequest(1, 2)])


async def test_the_hold_uses_the_hours_of_the_policy(hotel: Hotel):
    hotel.policies.policies = replace(
        hotel.policies.policies, values=replace(hotel.policies.policies.values, hold_hours=6)
    )

    plan = await hotel.quote.execute(STAY, [RoomRequest(1, 2)])

    assert plan.hold_expires_at == datetime(2026, 3, 1, 21, 0, tzinfo=UTC)
    assert plan.hold_hours == 6


async def test_the_reservation_keeps_the_deposit_percentage_of_the_moment(hotel: Hotel):
    hotel.policies.policies = replace(
        hotel.policies.policies,
        values=replace(hotel.policies.policies.values, deposit_percentage=Decimal("30.00")),
    )

    await hotel.create.execute(hotel.command())

    assert hotel.reservations.saved[0].deposit_percentage == Decimal("30.00")


@pytest.mark.parametrize(
    "rooms",
    [[], [RoomRequest(1, 2), RoomRequest(1, 2)], [RoomRequest(1, 0)]],
    ids=["no rooms", "repeated room", "no people"],
)
async def test_a_wrong_room_list_is_a_validation_error(hotel: Hotel, rooms: list[RoomRequest]):
    with pytest.raises(FieldValidationError):
        await hotel.create.execute(hotel.command(rooms=rooms))


async def test_an_unknown_room_is_an_invalid_reference(hotel: Hotel):
    with pytest.raises(InvalidReferenceError):
        await hotel.create.execute(hotel.command(rooms=[RoomRequest(99, 2)]))


async def test_a_stay_that_starts_before_today_in_the_time_zone_of_the_hotel_is_refused(
    hotel: Hotel,
):
    hotel.clock._now = datetime(2026, 3, 10, 5, 0, tzinfo=UTC)  # still the 9th in Mexico City

    with pytest.raises(FieldValidationError) as error:
        await hotel.create.execute(
            hotel.command(stay=StayRange(date(2026, 3, 8), date(2026, 3, 9)))
        )
    assert error.value.field == "check_in"

    created = await hotel.create.execute(hotel.command())  # checking in on the 10th is fine
    assert created.id == 1


async def test_a_registered_guest_is_reused_and_no_guest_is_created(hotel: Hotel):
    guest = hotel.guests.seed(3)

    created = await hotel.create.execute(hotel.command(guest_id=3, new_guest=None))

    assert created.guest == guest
    assert hotel.reservations.saved[0].guest_id == 3
    assert hotel.guests.writes == 0


async def test_an_unknown_guest_is_an_invalid_reference(hotel: Hotel):
    with pytest.raises(InvalidReferenceError):
        await hotel.create.execute(hotel.command(guest_id=99, new_guest=None))


@pytest.mark.parametrize("guest_id", [None, 3])
async def test_exactly_one_guest_source_is_needed(hotel: Hotel, guest_id: int | None):
    hotel.guests.seed(3)
    changes = {"guest_id": guest_id, "new_guest": VALID_GUEST if guest_id else None}

    with pytest.raises(FieldValidationError) as error:
        await hotel.create.execute(hotel.command(**changes))

    assert error.value.field == "guest"


async def test_the_guest_data_is_validated_before_locking_any_room(hotel: Hotel):
    with pytest.raises(FieldValidationError):
        await hotel.create.execute(hotel.command(new_guest=GuestValues("Ana", "123")))

    assert hotel.bookings.locked == []


async def test_the_overlap_of_the_database_is_the_same_conflict(hotel: Hotel):
    hotel.reservations.overlap_on_add = True

    with pytest.raises(RoomNotAvailableError):
        await hotel.create.execute(hotel.command())
