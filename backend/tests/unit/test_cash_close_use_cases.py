"""The rules of HU-23 without a database: the cut, its owner, the difference and who sees what."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.application.cash import (
    CashShiftDetailLoader,
    CloseCashShift,
    CloseCashShiftCommand,
    GetCashShift,
    ListCashCuts,
    OpenCashShift,
    OpenCashShiftCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.cash import (
    CashShiftAlreadyClosedError,
    CashShiftFilters,
    CashShiftNotOwnedError,
    ShiftPayment,
    ShiftPaymentLine,
    cash_difference,
)
from backend.domain.enums import PaymentConcept, PaymentMethod
from backend.domain.errors import FieldValidationError, ResourceNotFoundError
from backend.domain.locations import Location
from backend.domain.pagination import PageRequest
from backend.domain.users import User, UserRole
from tests.unit.fakes import (
    FakeClock,
    InMemoryCashShiftReader,
    InMemoryCashShiftRepository,
    InMemoryLocationRepository,
    RecordingAuditLog,
)

OWNER_ID = 7
ACTOR = AuditActor.hotel_user(OWNER_ID)


def user(user_id: int, role: UserRole = UserRole.RECEPTIONIST) -> User:
    return User(user_id, 1, f"Usuario {user_id}", f"u{user_id}@hotel.mx", "hash", role, None, True)


def payment(
    payment_id: int, *lines: tuple[PaymentMethod, str], concept: PaymentConcept
) -> ShiftPayment:
    return ShiftPayment(
        payment_id=payment_id,
        receipt_number=f"C-{payment_id:06d}",
        created_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        reservation_id=1,
        folio="R-000001",
        concept=concept,
        lines=[ShiftPaymentLine(method, Decimal(amount)) for method, amount in lines],
    )


@pytest.fixture
def shifts() -> InMemoryCashShiftRepository:
    return InMemoryCashShiftRepository({1: "Centro"})


@pytest.fixture
def reader(shifts: InMemoryCashShiftRepository) -> InMemoryCashShiftReader:
    return InMemoryCashShiftReader(shifts)


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def close_shift(
    shifts: InMemoryCashShiftRepository,
    reader: InMemoryCashShiftReader,
    audit_log: RecordingAuditLog,
) -> CloseCashShift:
    return CloseCashShift(shifts, reader, CashShiftDetailLoader(reader), audit_log, FakeClock())


@pytest.fixture
async def shift_id(shifts: InMemoryCashShiftRepository, reader: InMemoryCashShiftReader) -> int:
    locations = InMemoryLocationRepository()
    locations.seed(Location(1, "Centro", "Calle 1", True))
    opened = await OpenCashShift(shifts, locations, RecordingAuditLog(), FakeClock()).execute(
        OpenCashShiftCommand(OWNER_ID, 1, Decimal("500"), ACTOR)
    )
    reader.payments[opened.id] = [
        payment(
            1,
            (PaymentMethod.CASH, "300.00"),
            (PaymentMethod.TRANSFER, "200.00"),
            concept=PaymentConcept.DEPOSIT,
        ),
        payment(2, (PaymentMethod.CARD_TERMINAL, "150.00"), concept=PaymentConcept.BALANCE),
        payment(3, (PaymentMethod.CASH, "50.00"), concept=PaymentConcept.SETTLEMENT),
    ]
    return opened.id


def close_command(
    shift_id: int, counted_cash: str = "850", user_id: int = OWNER_ID, notes: str | None = None
) -> CloseCashShiftCommand:
    return CloseCashShiftCommand(shift_id, user_id, Decimal(counted_cash), ACTOR, notes)


@pytest.mark.parametrize(
    ("counted", "expected", "difference"),
    [("850", "850", "0"), ("900", "850", "50"), ("800.50", "850", "-49.50")],
)
def test_the_difference_is_counted_minus_expected(counted: str, expected: str, difference: str):
    assert cash_difference(Decimal(counted), Decimal(expected)) == Decimal(difference)


async def test_closing_saves_the_cut_and_answers_the_final_summary(
    close_shift: CloseCashShift, shift_id: int
):
    detail = await close_shift.execute(close_command(shift_id, "800.50", notes="  Faltó cambio  "))

    assert not detail.shift.is_open
    assert detail.shift.closed_at == FakeClock().now()
    assert detail.shift.counted_cash == Decimal("800.50")
    assert detail.shift.notes == "Faltó cambio"
    summary = detail.summary
    assert (summary.cash_total, summary.transfer_total, summary.terminal_total) == (
        Decimal("350.00"),
        Decimal("200.00"),
        Decimal("150.00"),
    )
    assert summary.total_collected == Decimal("700.00")
    assert summary.expected_cash == Decimal("850.00")  # float 500 + cash 350
    assert summary.cash_difference == Decimal("-49.50")
    assert [p.receipt_number for p in detail.payments] == ["C-000001", "C-000002", "C-000003"]


async def test_the_cut_is_audited_with_the_expected_cash_and_the_difference(
    close_shift: CloseCashShift, shift_id: int, audit_log: RecordingAuditLog
):
    await close_shift.execute(close_command(shift_id, "900"))

    entry = audit_log.entries[-1]
    assert (entry.action, entry.entity_type, entry.entity_id) == (
        "cash_shift_closed",
        "cash_shift",
        shift_id,
    )
    assert entry.new_values is not None
    assert entry.new_values["counted_cash"] == "900.00"
    assert entry.new_values["expected_cash"] == "850.00"
    assert entry.new_values["cash_difference"] == "50.00"


async def test_only_the_owner_closes_the_shift_even_a_manager(
    close_shift: CloseCashShift, shift_id: int, shifts: InMemoryCashShiftRepository
):
    with pytest.raises(CashShiftNotOwnedError):
        await close_shift.execute(close_command(shift_id, user_id=99))

    assert (await shifts.get_by_id(shift_id)) is not None
    assert (await shifts.get_open_by_user(OWNER_ID)) is not None


async def test_a_closed_shift_cannot_be_closed_again(close_shift: CloseCashShift, shift_id: int):
    await close_shift.execute(close_command(shift_id))

    with pytest.raises(CashShiftAlreadyClosedError) as error:
        await close_shift.execute(close_command(shift_id, "10"))

    assert error.value.shift.counted_cash == Decimal("850.00")


@pytest.mark.parametrize("counted", ["-0.01", "10.999"])
async def test_the_counted_cash_is_not_negative_and_has_two_decimals(
    close_shift: CloseCashShift, shift_id: int, counted: str
):
    with pytest.raises(FieldValidationError) as error:
        await close_shift.execute(close_command(shift_id, counted))

    assert error.value.field == "counted_cash"


async def test_a_shift_that_does_not_exist_is_not_found(close_shift: CloseCashShift):
    with pytest.raises(ResourceNotFoundError):
        await close_shift.execute(close_command(404))


async def test_a_receptionist_reads_only_their_own_shift_and_a_manager_any(
    shifts: InMemoryCashShiftRepository, reader: InMemoryCashShiftReader, shift_id: int
):
    get_shift = GetCashShift(shifts, CashShiftDetailLoader(reader))

    assert (await get_shift.execute(shift_id, user(OWNER_ID))).shift.id == shift_id
    assert (await get_shift.execute(shift_id, user(1, UserRole.MANAGER))).shift.id == shift_id
    with pytest.raises(CashShiftNotOwnedError):
        await get_shift.execute(shift_id, user(99))


async def test_the_history_is_forced_to_the_own_shifts_of_a_receptionist(
    close_shift: CloseCashShift, reader: InMemoryCashShiftReader, shift_id: int
):
    await close_shift.execute(close_command(shift_id))
    list_cuts = ListCashCuts(reader)
    everyone = CashShiftFilters()

    own = await list_cuts.execute(everyone, PageRequest(), user(OWNER_ID))
    other = await list_cuts.execute(CashShiftFilters(user_id=OWNER_ID), PageRequest(), user(99))
    manager = await list_cuts.execute(everyone, PageRequest(), user(1, UserRole.MANAGER))

    assert [cut.shift_id for cut in own.items] == [shift_id]
    assert other.items == ()
    assert manager.total == 1


async def test_inverted_dates_are_a_422_next_to_the_end_date(reader: InMemoryCashShiftReader):
    filters = CashShiftFilters(date_from=date(2026, 1, 5), date_to=date(2026, 1, 1))

    with pytest.raises(FieldValidationError) as error:
        await ListCashCuts(reader).execute(filters, PageRequest(), user(1, UserRole.MANAGER))

    assert error.value.field == "to"
