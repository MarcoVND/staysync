"""HU-14 without a database: the state machine, the allowed actions, the rollback and the hold expiration."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from backend.application.reservations import (
    ExpireHoldsOfActiveHotels,
    ExpireReservationHolds,
    GetReservation,
    RollbackReservationStatus,
    RollbackStatusCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.enums import ReservationStatus
from backend.domain.errors import FieldValidationError, ResourceNotFoundError
from backend.domain.hotels import ActiveHotel
from backend.domain.payments import NewPayment, Receipt, ReservationAccount
from backend.domain.ports import (
    ActiveHotelDirectory,
    HotelReservationScope,
    PaymentRepository,
    ReservationReader,
    ReservationRepository,
)
from backend.domain.reservations import (
    ALLOWED_TRANSITIONS,
    ExpiredHold,
    InvalidStatusRollbackError,
    NewReservation,
    NewReservationRoom,
    ReservationAccountSummary,
    ReservationAction,
    ReservationDetail,
    allowed_actions,
    can_transition,
    previous_status,
)
from tests.unit.fakes import FakeClock, RecordingAuditLog
from tests.unit.policy_fakes import InMemoryHotelPoliciesRepository

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
PENDING, CONFIRMED, IN_HOUSE = (
    ReservationStatus.PENDING_DEPOSIT,
    ReservationStatus.CONFIRMED,
    ReservationStatus.IN_HOUSE,
)
COMPLETED, CANCELLED, NO_SHOW = (
    ReservationStatus.COMPLETED,
    ReservationStatus.CANCELLED,
    ReservationStatus.NO_SHOW,
)


# --- State machine ---


def test_every_status_has_its_transitions_and_the_final_ones_have_none():
    assert set(ALLOWED_TRANSITIONS) == set(ReservationStatus)
    assert can_transition(PENDING, CONFIRMED)
    assert can_transition(CONFIRMED, IN_HOUSE)
    assert can_transition(IN_HOUSE, COMPLETED)
    assert can_transition(PENDING, CANCELLED)
    assert not can_transition(PENDING, IN_HOUSE)
    assert not can_transition(IN_HOUSE, CANCELLED)
    for final in (COMPLETED, CANCELLED, NO_SHOW):
        assert ALLOWED_TRANSITIONS[final] == frozenset()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (PENDING, None),
        (CONFIRMED, PENDING),
        (IN_HOUSE, CONFIRMED),
        (COMPLETED, IN_HOUSE),
        (CANCELLED, None),
        (NO_SHOW, None),
    ],
)
def test_the_immediate_previous_status_of_the_stay(status, expected):
    assert previous_status(status) is expected


def test_the_allowed_actions_depend_on_the_status():
    assert ReservationAction.CHECK_IN in allowed_actions(CONFIRMED)
    assert ReservationAction.CHECK_IN not in allowed_actions(PENDING)
    assert ReservationAction.CHECK_OUT in allowed_actions(IN_HOUSE)
    assert ReservationAction.CANCEL not in allowed_actions(IN_HOUSE)
    assert ReservationAction.ADD_CHARGE in allowed_actions(IN_HOUSE)
    assert allowed_actions(CANCELLED) == allowed_actions(NO_SHOW) == ()
    assert ReservationAction.ROLLBACK_STATUS not in allowed_actions(PENDING)
    assert ReservationAction.MODIFY in allowed_actions(PENDING)
    assert ReservationAction.MODIFY in allowed_actions(CONFIRMED)
    assert ReservationAction.MODIFY not in allowed_actions(IN_HOUSE)
    assert ReservationAction.ROLLBACK_STATUS in allowed_actions(COMPLETED)


# --- Detail and actions ---


def detail(status: ReservationStatus, balance_due: str = "100.00") -> ReservationDetail:
    zero = Decimal("0.00")
    return ReservationDetail(
        id=1,
        folio="R-000001",
        status=status,
        source=None,
        guest_id=1,
        guest_name="Lucía",
        guest_phone="555",
        guest_email=None,
        deposit_percentage=Decimal("50.00"),
        hold_expires_at=None,
        confirmed_at=None,
        actual_check_in_at=None,
        actual_check_out_at=None,
        cancellation_type=None,
        cancelled_at=None,
        notes=None,
        created_at=NOW,
        account=ReservationAccountSummary(
            lodging_total=Decimal("100.00"),
            charges_total=zero,
            deposit_required=Decimal("50.00"),
            deposit_paid=zero,
            paid_total=zero,
            balance_due=Decimal(balance_due),
        ),
    )


class OneReservationReader(ReservationReader):
    def __init__(self, reservation: ReservationDetail | None) -> None:
        self.reservation = reservation

    async def search(self, filters, page_request):  # type: ignore[no-untyped-def]
        raise NotImplementedError

    async def get_detail(self, reservation_id: int) -> ReservationDetail | None:
        return self.reservation

    async def list_status_history(self, reservation_id: int):  # type: ignore[no-untyped-def]
        raise NotImplementedError


async def test_registering_a_payment_is_offered_only_while_there_is_a_balance():
    owing = GetReservation(
        OneReservationReader(detail(CONFIRMED)), InMemoryHotelPoliciesRepository(), FakeClock(NOW)
    )
    paid = GetReservation(
        OneReservationReader(detail(CONFIRMED, "0.00")),
        InMemoryHotelPoliciesRepository(),
        FakeClock(NOW),
    )

    assert ReservationAction.REGISTER_PAYMENT in (await owing.execute(1)).allowed_actions
    assert ReservationAction.REGISTER_PAYMENT not in (await paid.execute(1)).allowed_actions
    assert (await owing.execute(1)).hotel_timezone == "America/Mexico_City"


async def test_a_missing_reservation_is_not_found():
    use_case = GetReservation(
        OneReservationReader(None), InMemoryHotelPoliciesRepository(), FakeClock(NOW)
    )

    with pytest.raises(ResourceNotFoundError):
        await use_case.execute(9)


# --- Rollback ---


class RollbackRepository(ReservationRepository):
    def __init__(self) -> None:
        self.rollbacks: list[tuple[object, ...]] = []
        self.freed_room_ids: tuple[int, ...] = ()

    async def add(self, new_reservation: NewReservation) -> int:
        raise NotImplementedError

    async def replace_stay(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        raise NotImplementedError

    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        raise NotImplementedError

    async def rollback_status(self, *args: object) -> tuple[int, ...]:
        self.rollbacks.append(args)
        return self.freed_room_ids

    async def claim_expired_holds(self, now: datetime) -> list[ExpiredHold]:
        raise NotImplementedError

    async def cancel_expired_hold(self, hold: ExpiredHold, now: datetime) -> ExpiredHold:
        raise NotImplementedError

    async def close_reservation(self, *args: object) -> tuple[int, ...]:
        raise NotImplementedError


class LockedAccountPayments(PaymentRepository):
    def __init__(self, account: ReservationAccount | None) -> None:
        self.account = account

    async def lock_reservation_account(self, reservation_id: int) -> ReservationAccount | None:
        return self.account

    async def add(self, new_payment: NewPayment) -> int:
        raise NotImplementedError

    async def get_receipt(self, payment_id: int) -> Receipt | None:
        raise NotImplementedError

    async def mark_printed(self, payment_id: int, printed_at: datetime) -> None:
        raise NotImplementedError


def account(status: ReservationStatus, paid: str = "0.00") -> ReservationAccount:
    return ReservationAccount(
        reservation_id=1,
        folio="R-000001",
        status=status,
        guest_id=1,
        check_in_date=date(2026, 3, 10),
        check_out_date=date(2026, 3, 13),
        deposit_required=Decimal("1200.00"),
        paid_total=Decimal(paid),
        balance_due=Decimal("2400.00") - Decimal(paid),
    )


class Rollback:
    def __init__(self, current: ReservationStatus, paid: str = "0.00") -> None:
        self.repository = RollbackRepository()
        self.audit = RecordingAuditLog()
        self.use_case = RollbackReservationStatus(
            LockedAccountPayments(account(current, paid)),
            self.repository,
            InMemoryHotelPoliciesRepository(),
            self.audit,
            FakeClock(NOW),
        )

    async def run(self, to_status: ReservationStatus, **changes: object) -> tuple[int, ...]:
        values: dict[str, object] = {
            "user_id": 7,
            "reservation_id": 1,
            "to_status": to_status,
            "reason": "Se marcó por error",
            "confirmed": True,
        }
        return await self.use_case.execute(RollbackStatusCommand(**(values | changes)))  # type: ignore[arg-type]


async def test_the_rollback_returns_the_rooms_that_became_available_again():
    rollback = Rollback(IN_HOUSE)
    rollback.repository.freed_room_ids = (4, 9)

    assert await rollback.run(CONFIRMED) == (4, 9)


async def test_in_house_goes_back_to_confirmed_and_it_is_recorded_and_audited():
    rollback = Rollback(IN_HOUSE)

    await rollback.run(CONFIRMED, reason="  Se marcó por error  ")

    assert rollback.repository.rollbacks == [
        (1, IN_HOUSE, CONFIRMED, "Se marcó por error", 7, NOW, None)
    ]
    entry = rollback.audit.entries[0]
    assert entry.action == "reservation_status_rolled_back"
    assert entry.actor == AuditActor.hotel_user(7)
    assert entry.old_values == {"status": "in_house"}
    assert entry.new_values == {"status": "confirmed", "reason": "Se marcó por error"}


async def test_back_to_pending_without_the_deposit_starts_a_new_hold():
    rollback = Rollback(CONFIRMED, paid="0.00")

    await rollback.run(PENDING)

    assert rollback.repository.rollbacks[0][-1] == NOW + timedelta(hours=24)


async def test_back_to_pending_with_the_deposit_paid_keeps_no_hold():
    rollback = Rollback(CONFIRMED, paid="1200.00")

    await rollback.run(PENDING)

    assert rollback.repository.rollbacks[0][-1] is None


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (IN_HOUSE, PENDING),  # not the immediate previous one
        (CONFIRMED, IN_HOUSE),  # forward, not back
        (PENDING, PENDING),  # the first status has no previous one
        (CANCELLED, CONFIRMED),  # final
        (NO_SHOW, CONFIRMED),  # final
    ],
)
async def test_only_the_immediate_previous_status_is_accepted(current, requested):
    rollback = Rollback(current)

    with pytest.raises(InvalidStatusRollbackError) as error:
        await rollback.run(requested)

    assert error.value.code == "invalid_status_rollback"
    assert rollback.repository.rollbacks == []
    assert rollback.audit.entries == []


@pytest.mark.parametrize("reason", [None, "", "   "])
async def test_the_reason_is_required(reason):
    rollback = Rollback(IN_HOUSE)

    with pytest.raises(FieldValidationError) as error:
        await rollback.run(CONFIRMED, reason=reason)

    assert error.value.field == "reason"


async def test_the_reason_has_a_maximum_length():
    with pytest.raises(FieldValidationError) as error:
        await Rollback(IN_HOUSE).run(CONFIRMED, reason="x" * 256)

    assert error.value.field == "reason"


async def test_without_the_explicit_confirmation_nothing_changes():
    rollback = Rollback(IN_HOUSE)

    with pytest.raises(FieldValidationError) as error:
        await rollback.run(CONFIRMED, confirmed=False)

    assert error.value.field == "confirmed"
    assert rollback.repository.rollbacks == []


async def test_rolling_back_a_missing_reservation_is_not_found():
    use_case = RollbackReservationStatus(
        LockedAccountPayments(None),
        RollbackRepository(),
        InMemoryHotelPoliciesRepository(),
        RecordingAuditLog(),
        FakeClock(NOW),
    )

    with pytest.raises(ResourceNotFoundError):
        await use_case.execute(RollbackStatusCommand(7, 1, CONFIRMED, "x", True))


# --- Hold expiration ---


class HoldsRepository(RollbackRepository):
    def __init__(self, holds: list[ExpiredHold]) -> None:
        super().__init__()
        self.holds = holds
        self.cancelled: list[tuple[int, datetime]] = []

    async def claim_expired_holds(self, now: datetime) -> list[ExpiredHold]:
        claimed, self.holds = (
            [hold for hold in self.holds if hold.hold_expires_at <= now],
            [hold for hold in self.holds if hold.hold_expires_at > now],
        )
        return claimed

    async def cancel_expired_hold(self, hold: ExpiredHold, now: datetime) -> ExpiredHold:
        self.cancelled.append((hold.reservation_id, now))
        return replace(hold, released_room_ids=(4, 5))


async def test_the_expired_holds_are_cancelled_by_the_system_and_it_is_idempotent():
    repository = HoldsRepository(
        [
            ExpiredHold(1, "R-000001", NOW - timedelta(minutes=1)),
            ExpiredHold(2, "R-000002", NOW + timedelta(hours=1)),
        ]
    )
    audit = RecordingAuditLog()
    use_case = ExpireReservationHolds(repository, audit, FakeClock(NOW))

    assert await use_case.execute() == 1
    assert await use_case.execute() == 0

    assert repository.cancelled == [(1, NOW)]
    entry = audit.entries[0]
    assert entry.actor.is_system
    assert entry.action == "reservation_hold_expired"
    assert entry.entity_id == 1
    assert entry.new_values == {
        "status": "cancelled",
        "cancellation_type": "hold_expired",
        "released_room_ids": [4, 5],
    }


class Hotels(ActiveHotelDirectory):
    async def list_active(self) -> list[ActiveHotel]:
        return [ActiveHotel(1, "America/Mexico_City"), ActiveHotel(2, "America/Mexico_City")]


class FailingFirstHotelScopes:
    def __init__(self) -> None:
        self.opened: list[int] = []

    def open(self, hotel_id: int):  # type: ignore[no-untyped-def]
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def scope():  # type: ignore[no-untyped-def]
            self.opened.append(hotel_id)
            if hotel_id == 1:
                raise RuntimeError("boom")
            yield HotelReservationScope(
                HoldsRepository([ExpiredHold(9, "R-000009", NOW - timedelta(hours=1))]),
                RecordingAuditLog(),
            )

        return scope()


async def test_one_hotel_failing_does_not_stop_the_others():
    scopes = FailingFirstHotelScopes()
    runner = ExpireHoldsOfActiveHotels(Hotels(), scopes, FakeClock(NOW))  # type: ignore[arg-type]

    assert await runner.run_once() == 1
    assert scopes.opened == [1, 2]
