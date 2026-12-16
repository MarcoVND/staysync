"""HU-10 without a database: field rules, overlaps, the audit action and the stay quote."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from backend.application.rates import QuoteStay
from backend.application.seasons import (
    CreateSeason,
    CreateSeasonCommand,
    ListSeasons,
    SeasonFieldRules,
    UpdateSeason,
    UpdateSeasonCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.enums import RoomCategory
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.room_types import RoomType
from backend.domain.seasons import Season, SeasonRate, SeasonValues
from tests.unit.fakes import InMemoryRoomTypeRepository, InMemorySeasonRepository, RecordingAuditLog

ACTOR = AuditActor.hotel_user(1)
DOUBLE = RoomType(
    1, "Doble", RoomCategory.ROOM, None, 2, 4, Decimal("800.00"), Decimal("150.00"), True
)
CLOSED = replace(DOUBLE, id=2, name="Antigua", is_active=False)
EASTER = Season(
    1,
    "Semana Santa",
    date(2026, 3, 29),
    date(2026, 4, 5),
    1,
    (SeasonRate(1, Decimal("1200.00")),),
    True,
)


def values(**overrides: object) -> SeasonValues:
    return replace(EASTER.values(), **overrides)  # type: ignore[arg-type]


def create_command(**overrides: object) -> CreateSeasonCommand:
    fields: dict[str, object] = {
        "name": "Verano",
        "start_date": date(2026, 7, 1),
        "end_date": date(2026, 8, 31),
        "priority": 0,
        "rates": (SeasonRate(1, Decimal("950")),),
        "actor": ACTOR,
    }
    return CreateSeasonCommand(**(fields | overrides))  # type: ignore[arg-type]


@pytest.fixture
def room_types() -> InMemoryRoomTypeRepository:
    repository = InMemoryRoomTypeRepository()
    repository.seed(DOUBLE)
    repository.seed(CLOSED)
    return repository


@pytest.fixture
def seasons() -> InMemorySeasonRepository:
    repository = InMemorySeasonRepository()
    repository.seed(EASTER)
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def field_rules(room_types: InMemoryRoomTypeRepository) -> SeasonFieldRules:
    return SeasonFieldRules(room_types)


@pytest.fixture
def create_season(seasons, field_rules, audit_log) -> CreateSeason:
    return CreateSeason(seasons, field_rules, audit_log)


@pytest.fixture
def update_season(seasons, field_rules, audit_log) -> UpdateSeason:
    return UpdateSeason(seasons, field_rules, audit_log)


# --- Field rules ---


def test_the_values_are_trimmed_and_the_rates_are_ordered_with_two_decimals():
    validated = SeasonFieldRules.validated(
        values(
            name="  Verano ", rates=(SeasonRate(3, Decimal("10")), SeasonRate(1, Decimal("9.5")))
        )
    )

    assert validated.name == "Verano"
    assert validated.rates == (SeasonRate(1, Decimal("9.50")), SeasonRate(3, Decimal("10.00")))


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"name": "  "}, "name", "Escribe el nombre de la temporada"),
        ({"name": "x" * 81}, "name", "El nombre no puede tener más de 80 caracteres"),
        (
            {"end_date": date(2026, 3, 28)},
            "end_date",
            "La fecha final no puede ser anterior a la inicial",
        ),
        ({"priority": -1}, "priority", "La prioridad debe estar entre 0 y 999"),
        ({"priority": 1000}, "priority", "La prioridad debe estar entre 0 y 999"),
        (
            {"rates": (SeasonRate(1, Decimal("-1")),)},
            "rates.1",
            "El precio no puede ser negativo",
        ),
        ({"rates": (SeasonRate(1, Decimal("1.234")),)}, "rates.1", "Usa máximo 2 decimales"),
        (
            {"rates": (SeasonRate(1, Decimal(1)), SeasonRate(1, Decimal(2)))},
            "rates.1",
            "Cada tipo de habitación solo puede tener un precio por temporada",
        ),
    ],
)
def test_invalid_values_name_the_field(overrides: dict[str, object], field: str, message: str):
    with pytest.raises(FieldValidationError) as error:
        SeasonFieldRules.validated(values(**overrides))

    assert (error.value.field, error.value.message) == (field, message)


def test_a_single_day_season_is_valid():
    assert SeasonFieldRules.validated(values(end_date=EASTER.start_date)).end_date == (
        EASTER.start_date
    )


async def test_a_rate_of_an_inactive_or_unknown_type_is_refused(create_season):
    for room_type_id in (CLOSED.id, 99):
        with pytest.raises(FieldValidationError) as error:
            await create_season.execute(
                create_command(rates=(SeasonRate(room_type_id, Decimal(1)),))
            )
        assert error.value.field == f"rates.{room_type_id}"


# --- Create ---


async def test_creating_a_season_saves_it_active_and_audits_it(create_season, audit_log):
    created = await create_season.execute(create_command(name="  Verano "))

    assert created.season.name == "Verano"
    assert created.season.is_active
    assert created.overlapping == ()
    [entry] = audit_log.entries
    assert (entry.action, entry.entity_type, entry.entity_id) == ("season_created", "season", 2)
    assert entry.new_values is not None
    assert entry.new_values["rates"] == {"1": "950.00"}


async def test_an_overlapping_season_is_saved_and_reports_the_overlap(create_season, seasons):
    created = await create_season.execute(
        create_command(start_date=date(2026, 4, 1), end_date=date(2026, 4, 10))
    )

    assert [other.id for other in created.overlapping] == [1]
    assert 2 in seasons.seasons  # saved anyway


async def test_a_repeated_name_without_regard_to_case_is_a_conflict_next_to_the_field(
    create_season, audit_log
):
    with pytest.raises(ConflictError) as error:
        await create_season.execute(create_command(name="semana SANTA"))

    assert error.value.code == "season_name_unavailable"
    assert error.value.details == {"name": ["Ya existe una temporada con ese nombre"]}
    assert audit_log.entries == []


# --- Update ---


async def test_updating_audits_only_the_changed_fields(update_season, audit_log):
    await update_season.execute(UpdateSeasonCommand(1, ACTOR, priority=7))

    [entry] = audit_log.entries
    assert entry.action == "season_updated"
    assert entry.old_values == {"priority": 1}
    assert entry.new_values == {"priority": 7}


async def test_changing_a_price_audits_the_rates_only(update_season, audit_log):
    await update_season.execute(
        UpdateSeasonCommand(1, ACTOR, rates=(SeasonRate(1, Decimal("1300")),))
    )

    [entry] = audit_log.entries
    assert entry.old_values == {"rates": {"1": "1200.00"}}
    assert entry.new_values == {"rates": {"1": "1300.00"}}


async def test_sending_the_same_values_writes_and_audits_nothing(update_season, seasons, audit_log):
    await update_season.execute(UpdateSeasonCommand(1, ACTOR, name="Semana Santa", priority=1))

    assert seasons.writes == 0
    assert audit_log.entries == []


@pytest.mark.parametrize(
    ("is_active", "action"), [(False, "season_deactivated"), (True, "season_reactivated")]
)
async def test_only_the_status_changing_audits_deactivation_or_reactivation(
    update_season, seasons, audit_log, is_active, action
):
    seasons.seed(replace(EASTER, is_active=not is_active))

    await update_season.execute(UpdateSeasonCommand(1, ACTOR, is_active=is_active))

    assert [entry.action for entry in audit_log.entries] == [action]


async def test_the_season_keeps_the_price_of_a_type_closed_later(update_season, seasons):
    seasons.seed(replace(EASTER, rates=(SeasonRate(2, Decimal("700.00")),)))

    updated = await update_season.execute(
        UpdateSeasonCommand(1, ACTOR, priority=3, rates=(SeasonRate(2, Decimal("700.00")),))
    )

    assert updated.season.rates == (SeasonRate(2, Decimal("700.00")),)


async def test_an_unknown_season_is_not_found(update_season):
    with pytest.raises(ResourceNotFoundError):
        await update_season.execute(UpdateSeasonCommand(99, ACTOR, priority=1))


async def test_a_season_closed_does_not_report_overlaps(update_season, seasons):
    seasons.seed(
        Season(2, "Puente", date(2026, 4, 1), date(2026, 4, 3), 0, (), True),
    )

    closed = await update_season.execute(UpdateSeasonCommand(2, ACTOR, is_active=False))

    assert closed.overlapping == ()


# --- List ---


async def test_listing_reports_the_overlaps_of_each_season(seasons):
    seasons.seed(Season(2, "Puente", date(2026, 4, 1), date(2026, 4, 3), 0, (), True))
    seasons.seed(Season(3, "Cerrada", date(2026, 4, 1), date(2026, 4, 3), 0, (), False))

    listed = await ListSeasons(seasons).execute(include_inactive=True)

    assert [(item.season.id, [o.id for o in item.overlapping]) for item in listed] == [
        (1, [2]),
        (2, [1]),
        (3, []),
    ]
    active_only = await ListSeasons(seasons).execute()
    assert [item.season.id for item in active_only] == [1, 2]


# --- Stay quote ---


@pytest.fixture
def quote_stay(room_types, seasons) -> QuoteStay:
    return QuoteStay(room_types, seasons)


async def test_each_night_of_a_stay_is_priced_with_the_rate_of_its_date(quote_stay):
    quote = await quote_stay.execute(
        room_type_id=1, check_in=date(2026, 3, 27), check_out=date(2026, 3, 31), guests=2
    )

    assert [(n.night.day, n.room_rate, n.season_name) for n in quote.nights] == [
        (27, Decimal("800.00"), None),
        (28, Decimal("800.00"), None),
        (29, Decimal("1200.00"), "Semana Santa"),
        (30, Decimal("1200.00"), "Semana Santa"),
    ]
    assert quote.total == Decimal("4000.00")


async def test_the_night_of_the_check_out_day_is_not_charged(quote_stay):
    quote = await quote_stay.execute(
        room_type_id=1, check_in=date(2026, 4, 5), check_out=date(2026, 4, 6), guests=1
    )

    assert [n.night for n in quote.nights] == [date(2026, 4, 5)]


async def test_the_people_above_the_included_capacity_pay_each_night(quote_stay):
    quote = await quote_stay.execute(
        room_type_id=1, check_in=date(2026, 6, 1), check_out=date(2026, 6, 3), guests=4
    )

    assert [(n.extra_persons, n.extra_person_rate) for n in quote.nights] == [
        (2, Decimal("150.00")),
        (2, Decimal("150.00")),
    ]
    assert quote.total == Decimal(2 * (800 + 2 * 150))


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"check_out": date(2026, 6, 1)}, "check_out"),
        ({"check_out": date(2028, 6, 1)}, "check_out"),
        ({"guests": 0}, "guests"),
        ({"guests": 5}, "guests"),
        ({"room_type_id": 2}, "room_type_id"),
    ],
)
async def test_an_invalid_quote_names_the_field(quote_stay, overrides, field):
    arguments = {
        "room_type_id": 1,
        "check_in": date(2026, 6, 1),
        "check_out": date(2026, 6, 3),
        "guests": 2,
    } | overrides

    with pytest.raises(FieldValidationError) as error:
        await quote_stay.execute(**arguments)

    assert error.value.field == field


async def test_quoting_an_unknown_type_is_not_found(quote_stay):
    with pytest.raises(ResourceNotFoundError):
        await quote_stay.execute(
            room_type_id=99, check_in=date(2026, 6, 1), check_out=date(2026, 6, 2), guests=1
        )
