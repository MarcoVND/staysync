"""The rules of HU-06 without a database: field rules, deactivation guards and the audit action."""

import pytest

from backend.application.locations import (
    CreateLocation,
    CreateLocationCommand,
    ListLocations,
    UpdateLocation,
    UpdateLocationCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.locations import Location
from tests.unit.fakes import InMemoryLocationRepository, RecordingAuditLog

ACTOR = AuditActor.hotel_user(1)


@pytest.fixture
def locations() -> InMemoryLocationRepository:
    repository = InMemoryLocationRepository()
    repository.seed(Location(1, "Centro", "Calle 1", True, active_rooms_count=0))
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


async def test_a_location_is_created_trimmed_and_audited(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    created = await CreateLocation(locations, audit_log).execute(
        CreateLocationCommand("  Playa ", " Av. del Mar 5 ", ACTOR)
    )

    assert (created.name, created.address, created.is_active) == ("Playa", "Av. del Mar 5", True)
    entry = audit_log.entries[0]
    assert entry.action == "location_created"
    assert entry.new_values == {"name": "Playa", "address": "Av. del Mar 5", "is_active": True}


@pytest.mark.parametrize(
    ("name", "address", "field"),
    [
        ("  ", "Calle", "name"),
        ("x" * 81, "Calle", "name"),
        ("Playa", "  ", "address"),
        ("Playa", "x" * 256, "address"),
    ],
)
async def test_invalid_fields_are_refused_next_to_their_field(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog, name, address, field
):
    with pytest.raises(FieldValidationError) as refused:
        await CreateLocation(locations, audit_log).execute(
            CreateLocationCommand(name, address, ACTOR)
        )

    assert refused.value.field == field
    assert audit_log.entries == []


async def test_a_duplicated_name_is_a_conflict_on_the_name_field_ignoring_case(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    with pytest.raises(ConflictError) as refused:
        await CreateLocation(locations, audit_log).execute(
            CreateLocationCommand("CENTRO", "Otra calle", ACTOR)
        )

    assert refused.value.code == "location_name_unavailable"
    assert refused.value.details == {"name": ["Ya existe una locación con ese nombre"]}
    assert audit_log.entries == []


async def test_an_update_without_changes_writes_and_audits_nothing(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    await UpdateLocation(locations, audit_log).execute(
        UpdateLocationCommand(1, ACTOR, name=" Centro ", address="Calle 1", is_active=True)
    )

    assert locations.writes == 0
    assert audit_log.entries == []


async def test_an_update_audits_only_the_changed_fields(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    await UpdateLocation(locations, audit_log).execute(
        UpdateLocationCommand(1, ACTOR, address="Calle 2")
    )

    entry = audit_log.entries[0]
    assert entry.action == "location_updated"
    assert (entry.old_values, entry.new_values) == ({"address": "Calle 1"}, {"address": "Calle 2"})


async def test_the_status_alone_is_audited_as_deactivated_or_reactivated(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    use_case = UpdateLocation(locations, audit_log)

    await use_case.execute(UpdateLocationCommand(1, ACTOR, is_active=False))
    await use_case.execute(UpdateLocationCommand(1, ACTOR, is_active=True))

    assert [entry.action for entry in audit_log.entries] == [
        "location_deactivated",
        "location_reactivated",
    ]


async def test_a_location_with_active_rooms_cannot_be_deactivated(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    locations.seed(Location(2, "Playa", "Mar", True, active_rooms_count=3))

    with pytest.raises(ConflictError) as refused:
        await UpdateLocation(locations, audit_log).execute(
            UpdateLocationCommand(2, ACTOR, is_active=False)
        )

    assert refused.value.code == "location_has_active_rooms"
    assert refused.value.message == "Desactiva primero sus habitaciones"
    assert refused.value.details == {"active_rooms": 3}
    assert audit_log.entries == []


@pytest.mark.parametrize(
    ("staff", "noun"),
    [(1, "1 persona de limpieza activa asignada"), (2, "2 personas de limpieza activas asignadas")],
)
async def test_a_location_with_active_housekeeping_staff_cannot_be_deactivated(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog, staff: int, noun: str
):
    locations.seed(Location(2, "Playa", "Mar", True), housekeeping_users=staff)

    with pytest.raises(ConflictError) as refused:
        await UpdateLocation(locations, audit_log).execute(
            UpdateLocationCommand(2, ACTOR, is_active=False)
        )

    assert refused.value.code == "location_has_housekeeping_users"
    assert noun in refused.value.message
    assert refused.value.details == {"housekeeping_users": staff}


async def test_an_unknown_location_is_not_found(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    with pytest.raises(ResourceNotFoundError):
        await UpdateLocation(locations, audit_log).execute(
            UpdateLocationCommand(99, ACTOR, name="X")
        )


async def test_listing_hides_the_inactive_locations_unless_asked(
    locations: InMemoryLocationRepository,
):
    locations.seed(Location(2, "Antigua", "Calle 9", False))

    assert [loc.name for loc in await ListLocations(locations).execute()] == ["Centro"]
    assert [loc.name for loc in await ListLocations(locations).execute(include_inactive=True)] == [
        "Antigua",
        "Centro",
    ]
