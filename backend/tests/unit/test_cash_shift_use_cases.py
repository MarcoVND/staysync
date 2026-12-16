"""The rules of HU-22 without a database: float, location, one open shift per user and audit."""

from dataclasses import replace
from decimal import Decimal

import pytest

from backend.application.cash import GetCurrentShift, OpenCashShift, OpenCashShiftCommand
from backend.domain.audit import AuditActor
from backend.domain.cash import CashShiftAlreadyOpenError, OpenShiftAlreadyExistsError
from backend.domain.errors import FieldValidationError, InvalidReferenceError
from backend.domain.locations import Location
from tests.unit.fakes import (
    FakeClock,
    InMemoryCashShiftRepository,
    InMemoryLocationRepository,
    RecordingAuditLog,
)

ACTOR = AuditActor.hotel_user(7)


@pytest.fixture
def shifts() -> InMemoryCashShiftRepository:
    return InMemoryCashShiftRepository({1: "Centro"})


@pytest.fixture
def locations() -> InMemoryLocationRepository:
    repository = InMemoryLocationRepository()
    repository.seed(Location(1, "Centro", "Calle 1", True))
    repository.seed(Location(2, "Playa", "Calle 2", False))
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def open_shift(
    shifts: InMemoryCashShiftRepository,
    locations: InMemoryLocationRepository,
    audit_log: RecordingAuditLog,
) -> OpenCashShift:
    return OpenCashShift(shifts, locations, audit_log, FakeClock())


def command(
    opening_float: str = "1500", location_id: int = 1, user_id: int = 7
) -> OpenCashShiftCommand:
    return OpenCashShiftCommand(user_id, location_id, Decimal(opening_float), ACTOR)


async def test_the_shift_opens_with_the_float_at_the_clock_time_and_is_audited(
    open_shift: OpenCashShift, audit_log: RecordingAuditLog
):
    shift = await open_shift.execute(command("1500"))

    assert (shift.user_id, shift.location_id, shift.opening_float) == (7, 1, Decimal("1500.00"))
    assert shift.opened_at == FakeClock().now()
    assert shift.is_open
    entry = audit_log.entries[0]
    assert (entry.action, entry.entity_type, entry.entity_id) == (
        "cash_shift_opened",
        "cash_shift",
        shift.id,
    )
    assert entry.new_values == {"user_id": 7, "location_id": 1, "opening_float": "1500.00"}


async def test_a_zero_float_is_allowed(open_shift: OpenCashShift):
    assert (await open_shift.execute(command("0"))).opening_float == Decimal("0.00")


@pytest.mark.parametrize(("amount", "message"), [("-1", "negativo"), ("10.505", "decimales")])
async def test_a_wrong_float_is_refused_next_to_its_field(
    open_shift: OpenCashShift, audit_log: RecordingAuditLog, amount: str, message: str
):
    with pytest.raises(FieldValidationError) as refused:
        await open_shift.execute(command(amount))

    assert refused.value.field == "opening_float"
    assert message in refused.value.message
    assert audit_log.entries == []


async def test_an_unknown_location_is_an_invalid_reference(open_shift: OpenCashShift):
    with pytest.raises(InvalidReferenceError) as refused:
        await open_shift.execute(command(location_id=99))

    assert refused.value.field == "location_id"


async def test_an_inactive_location_is_refused_in_spanish(open_shift: OpenCashShift):
    with pytest.raises(FieldValidationError) as refused:
        await open_shift.execute(command(location_id=2))

    assert (refused.value.field, refused.value.message) == (
        "location_id",
        "La locación está desactivada",
    )


async def test_a_second_open_shift_is_a_conflict_carrying_the_first(
    open_shift: OpenCashShift, audit_log: RecordingAuditLog
):
    first = await open_shift.execute(command())

    with pytest.raises(CashShiftAlreadyOpenError) as refused:
        await open_shift.execute(command("200"))

    assert refused.value.shift == first
    assert refused.value.code == "cash_shift_already_open"
    assert len(audit_log.entries) == 1


async def test_another_user_can_open_their_own_shift(open_shift: OpenCashShift):
    await open_shift.execute(command(user_id=7))

    assert (await open_shift.execute(command(user_id=8))).user_id == 8


class RacingShiftRepository(InMemoryCashShiftRepository):
    """Another request wins between the check and the insert: the index refuses this one."""

    async def open(self, *args: object, **kwargs: object) -> None:  # type: ignore[override]
        winner = await super().open(7, 1, Decimal("50.00"), FakeClock().now())
        self.shifts[0] = replace(winner)
        raise OpenShiftAlreadyExistsError


async def test_losing_the_race_answers_with_the_winning_shift(
    locations: InMemoryLocationRepository, audit_log: RecordingAuditLog
):
    racing = RacingShiftRepository()
    use_case = OpenCashShift(racing, locations, audit_log, FakeClock())

    with pytest.raises(CashShiftAlreadyOpenError) as refused:
        await use_case.execute(command())

    assert refused.value.shift.opening_float == Decimal("50.00")


async def test_the_current_shift_is_the_open_one_of_that_user(
    open_shift: OpenCashShift, shifts: InMemoryCashShiftRepository
):
    current = GetCurrentShift(shifts)
    assert await current.execute(7) is None

    opened = await open_shift.execute(command())

    assert await current.execute(7) == opened
    assert await current.execute(8) is None
