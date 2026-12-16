"""The rules of HU-07 without a database: field rules, the deactivation guard and the audit action."""

from dataclasses import replace
from decimal import Decimal

import pytest

from backend.application.room_types import (
    CreateRoomType,
    CreateRoomTypeCommand,
    ListRoomTypes,
    RoomTypeFieldRules,
    UpdateRoomType,
    UpdateRoomTypeCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.enums import RoomCategory
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.room_types import RoomType, RoomTypeValues
from tests.unit.fakes import InMemoryRoomTypeRepository, RecordingAuditLog

ACTOR = AuditActor.hotel_user(1)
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


def new_values(**overrides: object) -> RoomTypeValues:
    return replace(DOUBLE.values(), **overrides)  # type: ignore[arg-type]


def create_command(**overrides: object) -> CreateRoomTypeCommand:
    fields: dict[str, object] = {
        "name": "Suite",
        "category": RoomCategory.ROOM,
        "description": None,
        "included_capacity": 2,
        "max_capacity": 4,
        "base_price": Decimal("1200"),
        "extra_person_price": Decimal("200"),
        "actor": ACTOR,
    }
    return CreateRoomTypeCommand(**(fields | overrides))  # type: ignore[arg-type]


@pytest.fixture
def room_types() -> InMemoryRoomTypeRepository:
    repository = InMemoryRoomTypeRepository()
    repository.seed(DOUBLE)
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


# --- Field rules ---


def test_the_values_are_trimmed_and_the_prices_get_two_decimals():
    validated = RoomTypeFieldRules.validated(
        new_values(
            name="  Suite ",
            description="   ",
            base_price=Decimal("1200"),
            extra_person_price=Decimal("99.5"),
        )
    )

    assert validated.name == "Suite"
    assert validated.description is None
    assert (validated.base_price, validated.extra_person_price) == (
        Decimal("1200.00"),
        Decimal("99.50"),
    )
    assert str(validated.base_price) == "1200.00"


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"name": "  "}, "name", "Escribe el nombre del tipo de habitación"),
        ({"name": "x" * 81}, "name", "El nombre no puede tener más de 80 caracteres"),
        (
            {"description": "x" * 1001},
            "description",
            "La descripción no puede tener más de 1000 caracteres",
        ),
        (
            {"included_capacity": 0},
            "included_capacity",
            "La capacidad incluida debe ser al menos 1",
        ),
        (
            {"included_capacity": 100, "max_capacity": 100},
            "included_capacity",
            "La capacidad no puede ser mayor que 99",
        ),
        (
            {"included_capacity": 3, "max_capacity": 2},
            "max_capacity",
            "La capacidad máxima no puede ser menor que la incluida",
        ),
        ({"max_capacity": 100}, "max_capacity", "La capacidad no puede ser mayor que 99"),
        ({"base_price": Decimal("-0.01")}, "base_price", "El precio base no puede ser negativo"),
        (
            {"extra_person_price": Decimal("-1")},
            "extra_person_price",
            "El costo por persona extra no puede ser negativo",
        ),
        ({"base_price": Decimal("10.001")}, "base_price", "Usa máximo 2 decimales"),
        ({"base_price": Decimal("100000000")}, "base_price", "El monto es demasiado grande"),
        ({"base_price": Decimal("NaN")}, "base_price", "Usa máximo 2 decimales"),
    ],
)
def test_invalid_fields_are_refused_next_to_their_field(overrides, field, message):
    with pytest.raises(FieldValidationError) as refused:
        RoomTypeFieldRules.validated(new_values(**overrides))

    assert (refused.value.field, refused.value.message) == (field, message)


@pytest.mark.parametrize(
    "overrides",
    [
        {"max_capacity": 2},  # equal to the included capacity
        {"included_capacity": 1, "max_capacity": 1},
        {"base_price": Decimal("0"), "extra_person_price": Decimal("0.00")},
        {"base_price": Decimal("99999999.99")},
    ],
)
def test_the_limits_themselves_are_valid(overrides):
    RoomTypeFieldRules.validated(new_values(**overrides))


# --- Create ---


async def test_a_room_type_is_created_normalized_and_audited(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    created = await CreateRoomType(room_types, audit_log).execute(
        create_command(name=" Suite ", category=RoomCategory.APARTMENT, description=" Con cocina ")
    )

    assert (created.name, created.category, created.description) == (
        "Suite",
        RoomCategory.APARTMENT,
        "Con cocina",
    )
    assert created.base_price == Decimal("1200.00")
    entry = audit_log.entries[0]
    assert entry.action == "room_type_created"
    assert entry.new_values is not None
    assert entry.new_values["base_price"] == "1200.00"
    assert entry.new_values["category"] == "apartment"
    assert entry.old_values is None


async def test_a_duplicated_name_is_a_conflict_on_the_name_field_ignoring_case(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    with pytest.raises(ConflictError) as refused:
        await CreateRoomType(room_types, audit_log).execute(create_command(name="DOBLE"))

    assert refused.value.code == "room_type_name_unavailable"
    assert refused.value.details == {"name": ["Ya existe un tipo de habitación con ese nombre"]}
    assert audit_log.entries == []


# --- Update ---


async def test_an_update_without_real_changes_writes_and_audits_nothing(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    await UpdateRoomType(room_types, audit_log).execute(
        UpdateRoomTypeCommand(1, ACTOR, name=" Doble ", base_price=Decimal("800"))
    )

    assert room_types.writes == 0
    assert audit_log.entries == []


async def test_an_update_audits_only_the_changed_fields(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    await UpdateRoomType(room_types, audit_log).execute(
        UpdateRoomTypeCommand(1, ACTOR, base_price=Decimal("900"), description="Vista al mar")
    )

    entry = audit_log.entries[0]
    assert entry.action == "room_type_updated"
    assert entry.old_values == {"base_price": "800.00", "description": None}
    assert entry.new_values == {"base_price": "900.00", "description": "Vista al mar"}


async def test_the_description_can_be_cleared(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    room_types.seed(replace(DOUBLE, description="Vieja"))

    await UpdateRoomType(room_types, audit_log).execute(
        UpdateRoomTypeCommand(1, ACTOR, description=None)
    )

    assert room_types.room_types[1].description is None


async def test_the_capacities_are_checked_against_each_other_when_only_one_is_sent(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    with pytest.raises(FieldValidationError) as refused:
        await UpdateRoomType(room_types, audit_log).execute(
            UpdateRoomTypeCommand(1, ACTOR, included_capacity=5)  # the max stays 4
        )

    assert refused.value.field == "max_capacity"


async def test_the_status_alone_is_audited_as_deactivated_or_reactivated(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    use_case = UpdateRoomType(room_types, audit_log)

    await use_case.execute(UpdateRoomTypeCommand(1, ACTOR, is_active=False))
    await use_case.execute(UpdateRoomTypeCommand(1, ACTOR, is_active=True))

    assert [entry.action for entry in audit_log.entries] == [
        "room_type_deactivated",
        "room_type_reactivated",
    ]


async def test_a_type_with_active_rooms_cannot_be_deactivated(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    room_types.seed(replace(DOUBLE, rooms_count=5, active_rooms_count=3))

    with pytest.raises(ConflictError) as refused:
        await UpdateRoomType(room_types, audit_log).execute(
            UpdateRoomTypeCommand(1, ACTOR, is_active=False)
        )

    assert refused.value.code == "room_type_has_active_rooms"
    assert refused.value.message == "Desactiva primero sus habitaciones"
    assert refused.value.details == {"active_rooms": 3}
    assert audit_log.entries == []


async def test_a_type_with_only_inactive_rooms_can_be_deactivated(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    room_types.seed(replace(DOUBLE, rooms_count=2, active_rooms_count=0))

    updated = await UpdateRoomType(room_types, audit_log).execute(
        UpdateRoomTypeCommand(1, ACTOR, is_active=False)
    )

    assert updated.is_active is False


async def test_an_unknown_type_is_not_found(
    room_types: InMemoryRoomTypeRepository, audit_log: RecordingAuditLog
):
    with pytest.raises(ResourceNotFoundError):
        await UpdateRoomType(room_types, audit_log).execute(
            UpdateRoomTypeCommand(99, ACTOR, name="X")
        )


async def test_listing_hides_the_inactive_types_unless_asked(
    room_types: InMemoryRoomTypeRepository,
):
    room_types.seed(replace(DOUBLE, id=2, name="Antigua", is_active=False))

    assert [rt.name for rt in await ListRoomTypes(room_types).execute()] == ["Doble"]
    assert [rt.name for rt in await ListRoomTypes(room_types).execute(include_inactive=True)] == [
        "Antigua",
        "Doble",
    ]
