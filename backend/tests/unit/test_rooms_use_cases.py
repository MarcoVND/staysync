"""The rules of HU-08 without a database: field rules, references, the 409 guards and the audit action."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.application.rooms import (
    CreateRoom,
    CreateRoomCommand,
    ListRooms,
    RoomFieldRules,
    UpdateRoom,
    UpdateRoomCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.enums import RoomCategory, RoomStatus
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.locations import Location
from backend.domain.room_types import RoomType
from backend.domain.rooms import (
    ALIVE_RESERVATION_STATUSES,
    BlockingReservation,
    Room,
    RoomFilters,
    RoomLocationSummary,
    RoomTypeSummary,
)
from tests.unit.fakes import (
    FakeClock,
    FakeHotelProfileReader,
    InMemoryLocationRepository,
    InMemoryRoomRepository,
    InMemoryRoomTypeRepository,
    RecordingAuditLog,
)

ACTOR = AuditActor.hotel_user(1)
DOUBLE = RoomTypeSummary(1, "Doble", RoomCategory.ROOM)
SUITE = RoomTypeSummary(2, "Suite", RoomCategory.ROOM)
APARTMENT = RoomTypeSummary(3, "Departamento", RoomCategory.APARTMENT)
ROOM_101 = Room(
    id=1,
    code="101",
    location=RoomLocationSummary(1, "Centro"),
    room_type=DOUBLE,
    status=RoomStatus.OCCUPIED,
    is_active=True,
    notes=None,
)
TODAY = date(2026, 1, 1)


def a_room_type(summary: RoomTypeSummary, is_active: bool = True) -> RoomType:
    return RoomType(
        summary.id,
        summary.name,
        summary.category,
        None,
        2,
        4,
        Decimal("800.00"),
        Decimal(0),
        is_active,
    )


@pytest.fixture
def rooms() -> InMemoryRoomRepository:
    repository = InMemoryRoomRepository()
    repository.room_types = {t.id: t for t in (DOUBLE, SUITE, APARTMENT)}
    repository.seed(ROOM_101)
    return repository


@pytest.fixture
def locations() -> InMemoryLocationRepository:
    repository = InMemoryLocationRepository()
    repository.seed(Location(1, "Centro", "Calle 1", True))
    repository.seed(Location(2, "Torre Norte", "Calle 2", True))
    repository.seed(Location(3, "Cerrada", "Calle 3", False))
    return repository


@pytest.fixture
def room_types() -> InMemoryRoomTypeRepository:
    repository = InMemoryRoomTypeRepository()
    for summary in (DOUBLE, SUITE, APARTMENT):
        repository.seed(a_room_type(summary))
    repository.seed(a_room_type(RoomTypeSummary(4, "Cerrado", RoomCategory.ROOM), is_active=False))
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def field_rules(
    locations: InMemoryLocationRepository, room_types: InMemoryRoomTypeRepository
) -> RoomFieldRules:
    return RoomFieldRules(locations, room_types)


def create_command(**overrides: object) -> CreateRoomCommand:
    fields: dict[str, object] = {
        "code": "102",
        "location_id": 1,
        "room_type_id": 1,
        "notes": None,
        "actor": ACTOR,
    }
    return CreateRoomCommand(**(fields | overrides))  # type: ignore[arg-type]


def update_use_case(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
) -> UpdateRoom:
    clock = FakeClock(datetime(2026, 1, 1, 8, 0, tzinfo=UTC))
    return UpdateRoom(rooms, field_rules, FakeHotelProfileReader(), clock, audit_log)


# --- Creating ---


async def test_a_room_is_created_trimmed_available_and_audited(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    created = await CreateRoom(rooms, field_rules, audit_log).execute(
        create_command(code="  102A ", notes="  Vista  ")
    )

    assert (created.code, created.notes, created.status, created.is_active) == (
        "102A",
        "Vista",
        RoomStatus.AVAILABLE,
        True,
    )
    entry = audit_log.entries[0]
    assert (entry.action, entry.entity_type, entry.entity_id) == ("room_created", "room", 2)
    assert entry.new_values == {
        "code": "102A",
        "location_id": 1,
        "room_type_id": 1,
        "notes": "Vista",
        "is_active": True,
    }


async def test_blank_notes_are_stored_as_none(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    created = await CreateRoom(rooms, field_rules, audit_log).execute(create_command(notes="   "))

    assert created.notes is None


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"code": "   "}, "code"),
        ({"code": "x" * 31}, "code"),
        ({"notes": "n" * 1001}, "notes"),
        ({"location_id": 3}, "location_id"),  # inactive
        ({"location_id": 99}, "location_id"),  # unknown or of another hotel
        ({"room_type_id": 4}, "room_type_id"),  # inactive
        ({"room_type_id": 99}, "room_type_id"),
    ],
)
async def test_invalid_values_are_refused_next_to_their_field_and_nothing_is_saved(
    rooms: InMemoryRoomRepository,
    field_rules: RoomFieldRules,
    audit_log: RecordingAuditLog,
    overrides: dict[str, object],
    field: str,
):
    with pytest.raises(FieldValidationError) as refused:
        await CreateRoom(rooms, field_rules, audit_log).execute(create_command(**overrides))

    assert refused.value.field == field
    assert rooms.writes == 0 and audit_log.entries == []


async def test_a_repeated_code_in_the_location_is_a_conflict_next_to_the_code(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    with pytest.raises(ConflictError) as refused:
        await CreateRoom(rooms, field_rules, audit_log).execute(create_command(code="101"))

    assert refused.value.code == "room_code_unavailable"
    assert refused.value.details == {
        "code": ["Ya existe una habitación con ese número o nombre en la locación"]
    }
    assert audit_log.entries == []


async def test_the_same_code_in_another_location_is_allowed(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    created = await CreateRoom(rooms, field_rules, audit_log).execute(
        create_command(code="101", location_id=2)
    )

    assert created.location.id == 2


# --- Listing ---


async def test_the_list_uses_the_filters_and_hides_inactive_rooms_by_default(
    rooms: InMemoryRoomRepository,
):
    rooms.seed(replace(ROOM_101, id=2, code="102", room_type=SUITE, status=RoomStatus.DIRTY))
    rooms.seed(replace(ROOM_101, id=3, code="103", is_active=False))
    use_case = ListRooms(rooms)

    everything = await use_case.execute(RoomFilters())
    with_inactive = await use_case.execute(RoomFilters(include_inactive=True))
    suites = await use_case.execute(RoomFilters(room_type_id=2))
    dirty = await use_case.execute(RoomFilters(status=RoomStatus.DIRTY))

    assert [room.code for room in everything] == ["101", "102"]
    assert [room.code for room in with_inactive] == ["101", "102", "103"]
    assert [room.code for room in suites] == ["102"]
    assert [room.code for room in dirty] == ["102"]


async def test_the_operable_rooms_exclude_the_inactive_ones(rooms: InMemoryRoomRepository):
    rooms.seed(replace(ROOM_101, id=2, code="102", is_active=False))

    assert [room.code for room in await rooms.list_operable()] == ["101"]


# --- Updating ---


async def test_an_edit_without_real_changes_writes_nothing(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    result = await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, code=" 101 ", is_active=True)
    )

    assert result == ROOM_101
    assert rooms.writes == 0 and audit_log.entries == []


async def test_an_unknown_room_is_not_found(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    with pytest.raises(ResourceNotFoundError):
        await update_use_case(rooms, field_rules, audit_log).execute(
            UpdateRoomCommand(room_id=99, actor=ACTOR, code="X")
        )


async def test_the_status_survives_an_edit(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    updated = await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, code="101-A")
    )

    assert updated.status is RoomStatus.OCCUPIED


async def test_the_audit_entry_has_only_the_changed_fields(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, notes=" Esquina ")
    )

    entry = audit_log.entries[0]
    assert entry.action == "room_updated"
    assert (entry.old_values, entry.new_values) == ({"notes": None}, {"notes": "Esquina"})


async def test_deactivating_with_nothing_holding_the_room_is_audited(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    updated = await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, is_active=False)
    )

    assert updated.is_active is False
    assert audit_log.entries[0].action == "room_deactivated"


async def test_reactivating_is_audited_as_such(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    rooms.seed(replace(ROOM_101, is_active=False))

    await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, is_active=True)
    )

    assert audit_log.entries[0].action == "room_reactivated"


async def test_a_held_room_cannot_be_deactivated_and_the_folios_are_listed(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    rooms.holding[1] = [
        (BlockingReservation(10, "R-0010"), date(2026, 2, 3)),
        (BlockingReservation(11, "R-0011"), date(2026, 3, 3)),
    ]

    with pytest.raises(ConflictError) as refused:
        await update_use_case(rooms, field_rules, audit_log).execute(
            UpdateRoomCommand(room_id=1, actor=ACTOR, is_active=False)
        )

    assert refused.value.code == "room_has_active_reservations"
    assert refused.value.details == {
        "reservations": [{"id": 10, "folio": "R-0010"}, {"id": 11, "folio": "R-0011"}]
    }
    assert rooms.writes == 0 and audit_log.entries == []
    assert rooms.asked_from_dates == [TODAY]  # «today» of the hotel, not UTC


async def test_the_hotel_time_zone_decides_what_today_is(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    # 02:00 UTC of Jan 2 is still Jan 1 in Mexico City: a stay ending Jan 2 still holds the room.
    clock = FakeClock(datetime(2026, 1, 2, 2, 0, tzinfo=UTC))
    rooms.holding[1] = [(BlockingReservation(10, "R-0010"), date(2026, 1, 2))]
    use_case = UpdateRoom(rooms, field_rules, FakeHotelProfileReader(), clock, audit_log)

    with pytest.raises(ConflictError):
        await use_case.execute(UpdateRoomCommand(room_id=1, actor=ACTOR, is_active=False))

    assert rooms.asked_from_dates == [date(2026, 1, 1)]


@pytest.mark.parametrize("change", [{"location_id": 2}, {"room_type_id": 2}])
async def test_a_held_room_cannot_change_location_or_type(
    rooms: InMemoryRoomRepository,
    field_rules: RoomFieldRules,
    audit_log: RecordingAuditLog,
    change: dict[str, int],
):
    rooms.holding[1] = [(BlockingReservation(10, "R-0010"), date(2026, 2, 3))]

    with pytest.raises(ConflictError) as refused:
        await update_use_case(rooms, field_rules, audit_log).execute(
            UpdateRoomCommand(room_id=1, actor=ACTOR, **change)  # type: ignore[arg-type]
        )

    assert refused.value.code == "room_has_active_reservations"
    assert rooms.writes == 0


async def test_a_held_room_can_still_change_code_and_notes_without_asking_for_reservations(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    rooms.holding[1] = [(BlockingReservation(10, "R-0010"), date(2026, 2, 3))]

    await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, code="101-A", notes="Nota")
    )

    assert rooms.asked_from_dates == []
    assert rooms.writes == 1


async def test_a_free_room_moves_to_the_new_location_and_type(
    rooms: InMemoryRoomRepository, field_rules: RoomFieldRules, audit_log: RecordingAuditLog
):
    updated = await update_use_case(rooms, field_rules, audit_log).execute(
        UpdateRoomCommand(room_id=1, actor=ACTOR, location_id=2, room_type_id=3)
    )

    assert (updated.location.name, updated.room_type.name) == ("Torre Norte", "Departamento")
    assert audit_log.entries[0].new_values == {"location_id": 2, "room_type_id": 3}


@pytest.mark.parametrize(
    ("change", "field"),
    [({"location_id": 3}, "location_id"), ({"room_type_id": 4}, "room_type_id")],
)
async def test_an_active_room_cannot_point_to_an_inactive_location_or_type(
    rooms: InMemoryRoomRepository,
    field_rules: RoomFieldRules,
    audit_log: RecordingAuditLog,
    change: dict[str, int],
    field: str,
):
    with pytest.raises(FieldValidationError) as refused:
        await update_use_case(rooms, field_rules, audit_log).execute(
            UpdateRoomCommand(room_id=1, actor=ACTOR, **change)  # type: ignore[arg-type]
        )

    assert refused.value.field == field


async def test_the_alive_reservation_statuses_are_pending_confirmed_and_in_house():
    assert {status.value for status in ALIVE_RESERVATION_STATUSES} == {
        "pending_deposit",
        "confirmed",
        "in_house",
    }
