"""What the reservation screens read (HU-14): the list, the detail and the status history."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from backend.domain.enums import (
    CancellationType,
    PaymentConcept,
    PaymentMethod,
    ReservationSource,
    ReservationStatus,
)


class ReservationSort(StrEnum):
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    FOLIO = "folio"
    TOTAL = "total"
    BALANCE = "balance"
    CREATED_AT = "created_at"


@dataclass(frozen=True, slots=True)
class ReservationFilters:
    """What the list shows: statuses, stays that overlap `[date_from, date_to]`, a location, a search.

    `search_terms` are normalized (`search_terms()`): every one must be in the folio, the name or the phone of the guest.
    """

    statuses: frozenset[ReservationStatus] = frozenset()
    date_from: date | None = None
    date_to: date | None = None
    location_id: int | None = None
    search_terms: tuple[str, ...] = ()
    sort: ReservationSort = ReservationSort.CHECK_IN
    descending: bool = True


@dataclass(frozen=True, slots=True)
class ReservationAccountSummary:
    """`v_reservation_account` of one reservation."""

    lodging_total: Decimal
    charges_total: Decimal
    deposit_required: Decimal
    deposit_paid: Decimal
    paid_total: Decimal
    balance_due: Decimal

    @property
    def total(self) -> Decimal:
        return self.lodging_total + self.charges_total


@dataclass(frozen=True, slots=True)
class ReservationSummary:
    """A row of the list."""

    id: int
    folio: str
    status: ReservationStatus
    guest_id: int
    guest_name: str
    check_in_date: date | None
    check_out_date: date | None
    room_codes: tuple[str, ...]
    location_names: tuple[str, ...]
    hold_expires_at: datetime | None
    total: Decimal
    paid_total: Decimal
    balance_due: Decimal


@dataclass(frozen=True, slots=True)
class ReservationNightDetail:
    night: date
    room_rate: Decimal
    extra_persons: int
    extra_person_rate: Decimal

    @property
    def total(self) -> Decimal:
        return self.room_rate + self.extra_persons * self.extra_person_rate


@dataclass(frozen=True, slots=True)
class ReservationRoomDetail:
    id: int
    room_id: int
    room_code: str
    room_type_name: str
    location_id: int
    location_name: str
    check_in_date: date
    check_out_date: date
    guests_count: int
    released_at: datetime | None
    nights: tuple[ReservationNightDetail, ...]

    @property
    def total(self) -> Decimal:
        return sum((night.total for night in self.nights), Decimal("0.00"))


@dataclass(frozen=True, slots=True)
class ReservationPaymentLine:
    """How much of a payment was paid with one method (`payment_lines`)."""

    method: PaymentMethod
    amount: Decimal


@dataclass(frozen=True, slots=True)
class ReservationPaymentSummary:
    payment_id: int
    receipt_number: str
    concept: PaymentConcept
    created_at: datetime
    total: Decimal
    methods: tuple[PaymentMethod, ...]
    lines: tuple[ReservationPaymentLine, ...] = ()


@dataclass(frozen=True, slots=True)
class ReservationDetail:
    id: int
    folio: str
    status: ReservationStatus
    source: ReservationSource | None
    guest_id: int
    guest_name: str
    guest_phone: str
    guest_email: str | None
    deposit_percentage: Decimal
    hold_expires_at: datetime | None
    confirmed_at: datetime | None
    actual_check_in_at: datetime | None
    actual_check_out_at: datetime | None
    cancellation_type: CancellationType | None
    cancelled_at: datetime | None
    notes: str | None
    created_at: datetime
    account: ReservationAccountSummary
    rooms: tuple[ReservationRoomDetail, ...] = field(default=())
    payments: tuple[ReservationPaymentSummary, ...] = field(default=())


@dataclass(frozen=True, slots=True)
class StatusChange:
    """One row of the status history. No author (`changed_by_id` empty) means the system did it."""

    id: int
    from_status: ReservationStatus | None
    to_status: ReservationStatus
    is_rollback: bool
    reason: str | None
    changed_at: datetime
    changed_by_id: int | None
    changed_by_name: str | None

    @property
    def is_system(self) -> bool:
        return self.changed_by_id is None


@dataclass(frozen=True, slots=True)
class ExpiredHold:
    """A reservation whose hold ended without the deposit."""

    reservation_id: int
    folio: str
    hold_expires_at: datetime
    released_room_ids: tuple[int, ...] = ()
