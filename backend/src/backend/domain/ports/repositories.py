from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from backend.domain.auth import LoginAttemptWindow
from backend.domain.availability import RoomBooking
from backend.domain.cash import (
    CashCutRow,
    CashShift,
    CashShiftFilters,
    CashShiftSummary,
    ShiftPayment,
)
from backend.domain.cleaning import (
    Assignment,
    CleaningFinish,
    CleaningStaffMember,
    CleaningStart,
    CleaningTaskCard,
    CleaningTaskFilters,
    NewStaffNotification,
    StaffNotification,
    TaskInProgress,
    TaskTaking,
    TaskToAssign,
)
from backend.domain.enums import (
    AuthTokenPurpose,
    CancellationType,
    LoginScope,
    ReservationStatus,
    RoomStatus,
)
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from backend.domain.guests import Guest, GuestReservation, GuestValues
from backend.domain.hotels import HotelAccess, HotelProfile
from backend.domain.locations import Location, LocationValues
from backend.domain.maintenance import (
    MaintenanceReport,
    MaintenanceReportFilters,
    MaintenanceRoom,
    NewMaintenanceReport,
    ReportClosing,
    ReportToFollowUp,
    RoomActivity,
)
from backend.domain.pagination import Page, PageRequest
from backend.domain.panel import PanelReservation
from backend.domain.payments import NewPayment, Receipt, ReservationAccount
from backend.domain.policies import HotelPolicies, PolicyValues
from backend.domain.reservations import (
    CheckInRecord,
    CheckOutRecord,
    CheckOutResult,
    ExpiredHold,
    NewReservation,
    NewReservationCharge,
    NewReservationRoom,
    ReservationCharge,
    ReservationDetail,
    ReservationFilters,
    ReservationSummary,
    StatusChange,
)
from backend.domain.room_board import BoardRoom, RoomBoardFilters
from backend.domain.room_types import RoomType, RoomTypeValues
from backend.domain.rooms import BlockingReservation, Room, RoomFilters, RoomValues
from backend.domain.seasons import Season, SeasonValues
from backend.domain.sessions import NewSession, Session
from backend.domain.tokens import AuthToken, NewAuthToken
from backend.domain.users import NewUser, User, UserFilters, UserUpdate


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, normalized_email: str) -> User | None:
        """Find a user of the hotel set in the tenant context."""

    @abstractmethod
    async def find_hotel_access_by_email(self, normalized_email: str) -> HotelAccess | None:
        """Hotel that owns the email and its status, or None if the email is unknown.

        Not hotel-scoped: it is the lookup that tells which hotel to activate before logging in.
        """

    @abstractmethod
    async def add(self, new_user: NewUser) -> User:
        """Persist a user. Raises EmailAlreadyRegisteredError if the email is taken."""

    @abstractmethod
    async def list_page(self, filters: UserFilters, page_request: PageRequest) -> Page[User]:
        """Users of the hotel in the tenant context, ordered by name (then id) so pages are stable."""

    @abstractmethod
    async def update(self, user_id: int, new_values: UserUpdate) -> User:
        """Save the editable fields and return the user. Raises EmailAlreadyRegisteredError if the email is taken."""

    @abstractmethod
    async def set_active(self, user_id: int, is_active: bool) -> None: ...

    @abstractmethod
    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None: ...

    @abstractmethod
    async def set_password_hash(self, user_id: int, password_hash: str) -> None: ...


class AuthTokenRepository(ABC):
    """Single-use links (`auth_tokens`) of the hotel in the tenant context."""

    @abstractmethod
    async def add(self, new_token: NewAuthToken) -> None: ...

    @abstractmethod
    async def find_hotel_id_by_hash(self, token_hash: str) -> int | None:
        """Hotel that owns the token, or None if unknown.

        Not hotel-scoped: it tells which hotel to activate before opening a link. It does not set
        the tenant context; the caller does that explicitly.
        """

    @abstractmethod
    async def get_by_hash(self, token_hash: str) -> AuthToken | None:
        """The token of the hotel in the tenant context."""

    @abstractmethod
    async def mark_as_used(self, token_id: int, used_at: datetime) -> bool:
        """Set `used_at` only if it was still unused; False means someone else used it first."""

    @abstractmethod
    async def mark_unused_as_used(
        self, user_id: int, purpose: AuthTokenPurpose, used_at: datetime
    ) -> int:
        """Set `used_at` on every unused token of the user and purpose; returns how many there were."""

    @abstractmethod
    async def mark_all_unused_as_used(self, user_id: int, used_at: datetime) -> int:
        """Like `mark_unused_as_used` for every purpose: no pending link of the user stays valid."""


class LocationRepository(ABC):
    """Locations of the hotel in the tenant context."""

    @abstractmethod
    async def list_all(self, *, include_inactive: bool) -> list[Location]:
        """Locations ordered by name (case insensitive), each with its number of active rooms."""

    @abstractmethod
    async def get_by_id(self, location_id: int) -> Location | None:
        """The location of the hotel (active or not) with its active rooms count; None if unknown."""

    @abstractmethod
    async def get_active(self, location_id: int) -> Location | None:
        """The location if it is active and belongs to the hotel; None otherwise."""

    @abstractmethod
    async def add(self, values: LocationValues) -> Location:
        """Persist a location. Raises DuplicateNameError if the name is taken (any letter case)."""

    @abstractmethod
    async def update(self, location_id: int, values: LocationValues) -> Location:
        """Save the fields and return the location. Raises DuplicateNameError if the name is taken."""

    @abstractmethod
    async def count_active_housekeeping_users(self, location_id: int) -> int:
        """Active housekeeping users whose assigned location is this one."""


class RoomTypeRepository(ABC):
    """Room types of the hotel in the tenant context."""

    @abstractmethod
    async def list_all(self, *, include_inactive: bool) -> list[RoomType]:
        """Room types ordered by name (case insensitive), each with its room counts."""

    @abstractmethod
    async def get_by_id(self, room_type_id: int) -> RoomType | None:
        """The room type of the hotel (active or not) with its room counts; None if unknown."""

    @abstractmethod
    async def add(self, values: RoomTypeValues) -> RoomType:
        """Persist a room type. Raises DuplicateNameError if the name is taken (any letter case)."""

    @abstractmethod
    async def update(self, room_type_id: int, values: RoomTypeValues) -> RoomType:
        """Save the fields and return the room type. Raises DuplicateNameError if the name is taken."""


class SeasonRepository(ABC):
    """Seasons of the hotel, with their rates, in the tenant context."""

    @abstractmethod
    async def list_all(self, *, include_inactive: bool) -> list[Season]:
        """Seasons ordered by start date, then id; by default only the active ones."""

    @abstractmethod
    async def list_active_covering(self, first_night: date, last_night: date) -> list[Season]:
        """The active seasons with any night between the two dates (both included)."""

    @abstractmethod
    async def get_by_id(self, season_id: int) -> Season | None:
        """The season of the hotel (active or not); None if unknown."""

    @abstractmethod
    async def add(self, values: SeasonValues) -> Season:
        """Persist a season with its rates. Raises DuplicateNameError if the name is taken (any letter case)."""

    @abstractmethod
    async def update(self, season_id: int, values: SeasonValues) -> Season:
        """Save the fields and replace the rates. Raises DuplicateNameError if the name is taken."""


class HotelPoliciesRepository(ABC):
    """The policies of the hotel in the tenant context (`hotel_settings`: one row per hotel)."""

    @abstractmethod
    async def get(self) -> HotelPolicies | None:
        """The policies of the hotel with who changed them last; None only if the hotel has no settings."""

    @abstractmethod
    async def save(self, values: PolicyValues, updated_by: int | None) -> HotelPolicies:
        """Replace every policy, stamp `updated_by` and `updated_at`, and return them."""


class ExtraChargeRepository(ABC):
    """The catalog of extra charges of the hotel in the tenant context."""

    @abstractmethod
    async def list_all(self, *, include_inactive: bool) -> list[ExtraCharge]:
        """Charges ordered by name (case insensitive); by default only the active ones."""

    @abstractmethod
    async def get_by_id(self, extra_charge_id: int) -> ExtraCharge | None:
        """The charge of the hotel (active or not); None if unknown."""

    @abstractmethod
    async def get_by_system_code(self, system_code: str) -> ExtraCharge | None:
        """The charge the system finds by itself (`late_checkout`), active or not; None if the hotel has none."""

    @abstractmethod
    async def add(self, values: ExtraChargeValues) -> ExtraCharge:
        """Persist a charge without `system_code`. Raises DuplicateNameError if the name is taken (any letter case)."""

    @abstractmethod
    async def update(self, extra_charge_id: int, values: ExtraChargeValues) -> ExtraCharge:
        """Save the fields (never the `system_code`). Raises DuplicateNameError if the name is taken."""


class RoomRepository(ABC):
    """Rooms of the hotel in the tenant context."""

    @abstractmethod
    async def list_all(self, filters: RoomFilters) -> list[Room]:
        """Rooms ordered by location name, then by code (shorter codes first: «9» before «10»)."""

    @abstractmethod
    async def list_operable(self, location_id: int | None = None) -> list[Room]:
        """The rooms availability may offer: the active ones (an inactive room is never returned).

        Ordered like `list_all`; `location_id` narrows it to one location.
        """

    @abstractmethod
    async def get_by_id(self, room_id: int) -> Room | None:
        """The room of the hotel (active or not); None if unknown."""

    @abstractmethod
    async def add(self, values: RoomValues) -> Room:
        """Persist a room as `available`. Raises DuplicateRoomCodeError if the code is taken in its location."""

    @abstractmethod
    async def update(self, room_id: int, values: RoomValues) -> Room:
        """Save the fields and return the room. Raises DuplicateRoomCodeError if the code is taken in its location."""

    @abstractmethod
    async def list_reservations_holding(
        self, room_id: int, from_date: date
    ) -> list[BlockingReservation]:
        """The alive reservations (see `ALIVE_RESERVATION_STATUSES`) that hold the room on or after `from_date`.

        A reservation holds the room while its stay has not ended (`check_out_date > from_date`)
        and the room was not released. Ordered by check-in date, then folio.
        """


class RoomBookingRepository(ABC):
    """Reads the rooms held by reservations of the hotel in the tenant context."""

    @abstractmethod
    async def list_holding(self, check_in: date, check_out: date) -> list[RoomBooking]:
        """Bookings that still hold a room (`released_at` empty) and share a night with `[check_in, check_out)`.

        Ordered by room, then by check-in date, so the calendar bars come in sequence.
        """

    @abstractmethod
    async def lock_rooms(self, room_ids: Sequence[int]) -> None:
        """Lock the rooms until the end of the transaction (`SELECT ... FOR UPDATE`, in id order).

        Two reservations of the same room take the lock one after the other: the second one waits,
        then reads the bookings of the first one. The fixed order prevents deadlocks.
        """


class GuestRepository(ABC):
    """The guest catalog of the hotel in the tenant context."""

    @abstractmethod
    async def search(self, terms: Sequence[str], limit: int) -> list[Guest]:
        """Guests whose name, phone or email contain every term (already normalized), ordered by name.

        The comparison ignores letter case and accents. No terms lists the first `limit` guests.
        """

    @abstractmethod
    async def get_by_id(self, guest_id: int) -> Guest | None: ...

    @abstractmethod
    async def add(self, values: GuestValues) -> Guest: ...

    @abstractmethod
    async def update(self, guest_id: int, values: GuestValues) -> Guest: ...

    @abstractmethod
    async def list_reservations(self, guest_id: int) -> list[GuestReservation]:
        """Every reservation of the guest, the newest first."""


class ReservationRepository(ABC):
    """Stores reservations of the hotel in the tenant context."""

    @abstractmethod
    async def add(self, new_reservation: NewReservation) -> int:
        """Persist the reservation with its rooms, frozen nights and first status; returns its id.

        Raises RoomNotAvailableError if the database refuses an overlapping stay
        (`reservation_rooms_no_overlap`): the last defense when two requests race.
        """

    @abstractmethod
    async def replace_stay(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        """Swap the rooms, dates and frozen nights of the reservation for `rooms` (HU-15, HU-17).

        The current rooms and their nights are deleted and the new ones inserted in the same
        transaction, so the exclusion constraint never sees the old stay next to the new one. The
        status, the deposit percentage, the payments and the history stay as they are.
        Raises RoomNotAvailableError if the database refuses an overlapping stay.
        """

    @abstractmethod
    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        """Move a `pending_deposit` reservation to `confirmed`: save `confirmed_at`, clear `hold_expires_at`
        and add the status history entry."""

    @abstractmethod
    async def rollback_status(
        self,
        reservation_id: int,
        from_status: ReservationStatus,
        to_status: ReservationStatus,
        reason: str,
        changed_by: int,
        changed_at: datetime,
        hold_expires_at: datetime | None,
    ) -> tuple[int, ...]:
        """Move the reservation back to the previous status of the stay and add the history entry
        (`is_rollback`, with the reason). Returns the ids of the rooms that went back to `available`
        (the screens of the rooms are told about them).

        It undoes what the status being left had saved: back to `pending_deposit` clears `confirmed_at`
        and sets `hold_expires_at`; back to `confirmed` clears `actual_check_in_at` and frees its `occupied` rooms (`available`); back to `in_house`
        clears `actual_check_out_at`.
        """

    @abstractmethod
    async def claim_expired_holds(self, now: datetime) -> list[ExpiredHold]:
        """Lock (`FOR UPDATE SKIP LOCKED`) the `pending_deposit` reservations whose hold ended at or before `now`.

        A reservation another transaction is changing at this moment (a payment) is skipped, never waited for.
        """

    @abstractmethod
    async def cancel_expired_hold(self, hold: ExpiredHold, now: datetime) -> ExpiredHold:
        """Release its rooms (`released_at`), cancel it as `hold_expired` and add the history entry
        written by the system (no author). Returns the hold with the ids of the rooms released."""

    @abstractmethod
    async def close_reservation(
        self,
        reservation_id: int,
        from_status: ReservationStatus,
        to_status: ReservationStatus,
        cancellation_type: CancellationType | None,
        reason: str | None,
        changed_by: int | None,
        changed_at: datetime,
    ) -> tuple[int, ...]:
        """Release the rooms (`released_at`), move the reservation to `cancelled` or `no_show` and add the
        history entry (`changed_by` empty = the system). The payments are not touched.

        `cancellation_type` and `cancelled_at` are saved only when the target is `cancelled`.
        Returns the ids of the rooms released, sorted. `cancel_expired_hold` uses it too.
        """


class CheckInRepository(ABC):
    """What the check-in reads and writes, in the transaction of the request (HU-18)."""

    @abstractmethod
    async def billed_additional_persons(self, reservation_id: int) -> dict[int, int]:
        """People already charged as `additional_person` per `reservation_room_id`, from earlier check-ins."""

    @abstractmethod
    async def additional_person_charge_type_id(self) -> int | None:
        """The catalog charge `additional_person` of the hotel; None if the hotel has none."""

    @abstractmethod
    async def check_in(self, record: CheckInRecord) -> tuple[int, ...]:
        """Save the extra person charges, the people per room and the identification, move the reservation
        to `in_house` with `actual_check_in_at`, mark its active rooms `occupied` and add the history entry.

        Returns the ids of the rooms occupied, sorted.
        """


class CheckOutRepository(ABC):
    """What the check-out writes, in the transaction of the request (HU-20)."""

    @abstractmethod
    async def check_out(self, record: CheckOutRecord) -> CheckOutResult:
        """Move the reservation to `completed` with `actual_check_out_at`, mark its active rooms `dirty`
        (a room «Fuera de servicio» stays as it is), open one `pending` cleaning task per room that has none
        open (the open one is reused) and add the history entry.
        """


class ReservationChargeRepository(ABC):
    """The extra charges of a reservation, in the transaction of the request (HU-19)."""

    @abstractmethod
    async def add(self, charge: NewReservationCharge, created_at: datetime) -> int:
        """Persist the charge; returns its id."""

    @abstractmethod
    async def get(self, charge_id: int) -> ReservationCharge | None:
        """The charge with its description resolved; None if unknown."""

    @abstractmethod
    async def list_for_reservation(self, reservation_id: int) -> list[ReservationCharge]:
        """The charges of the reservation, the oldest first."""


class ReservationReader(ABC):
    """Reads reservations of the hotel in the tenant context for the list and the detail (HU-14)."""

    @abstractmethod
    async def search(
        self, filters: ReservationFilters, page_request: PageRequest
    ) -> Page[ReservationSummary]:
        """The reservations that match every filter, with their total, paid and balance, one page of them."""

    @abstractmethod
    async def get_detail(self, reservation_id: int) -> ReservationDetail | None:
        """The reservation with its rooms, nights, account and payments; None if it does not exist."""

    @abstractmethod
    async def list_status_history(self, reservation_id: int) -> list[StatusChange] | None:
        """Every status change, the oldest first; None if the reservation does not exist."""


class SessionRepository(ABC):
    """Sessions of one kind of user. Refresh tokens are stored only as hashes."""

    @abstractmethod
    async def add(self, new_session: NewSession) -> Session: ...

    @abstractmethod
    async def get_by_id(self, session_id: int) -> Session | None: ...

    @abstractmethod
    async def rotate_refresh_token(
        self, session_id: int, expected_hash: str, new_hash: str, activity_at: datetime
    ) -> bool:
        """Replace the stored refresh token hash if it still is `expected_hash` and the session is open.

        False means somebody else rotated or revoked it first (a reused or concurrent token).
        """

    @abstractmethod
    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None: ...

    @abstractmethod
    async def revoke(self, session_id: int, revoked_at: datetime) -> None: ...

    @abstractmethod
    async def revoke_all_for_owner(
        self, owner_id: int, revoked_at: datetime, except_session_id: int | None = None
    ) -> int:
        """Close every open session of the user, except `except_session_id`; returns how many were closed."""


class UserSessionRepository(SessionRepository):
    """Sessions of hotel users: only those of the hotel set in the tenant context are visible."""


class PlatformSessionRepository(SessionRepository):
    """Sessions of the StaySync team (`platform_sessions`)."""


class HotelProfileReader(ABC):
    @abstractmethod
    async def get_current(self) -> HotelProfile | None:
        """Profile of the hotel set in the tenant context, or None if there is none."""


class LoginAttemptRepository(ABC):
    """Failed logins, shared by every API process (PostgreSQL). Not scoped to a hotel."""

    @abstractmethod
    async def window(
        self, scope: LoginScope, email: str, ip_address: str | None, since: datetime
    ) -> LoginAttemptWindow:
        """Failed attempts of the (scope, email, IP) key made after `since`."""

    @abstractmethod
    async def record_failure(
        self,
        scope: LoginScope,
        email: str,
        ip_address: str | None,
        attempted_at: datetime,
        purge_before: datetime,
    ) -> None:
        """Store a failed attempt and delete every attempt, of any key, older than `purge_before`."""

    @abstractmethod
    async def clear(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        """Forget the attempts of the key (after a successful login)."""


class HotelRepository(ABC):
    @abstractmethod
    async def find_id_by_slug(self, slug: str) -> int | None: ...

    @abstractmethod
    async def provision(self, name: str, slug: str, timezone: str) -> int:
        """Create a hotel with its settings and extra charge catalog.

        Raises HotelSlugAlreadyExistsError if the slug is taken.
        """


class TenantContext(ABC):
    @abstractmethod
    async def activate(self, hotel_id: int) -> None:
        """Scope every following statement of the current transaction to one hotel."""


class DocumentNumberGenerator(ABC):
    """Consecutive folios and receipt numbers, each hotel with its own sequence.

    It works inside the caller's transaction and never commits: the number is only taken if the
    document that uses it is committed, so there are no gaps. Concurrent callers of the same hotel
    and document type wait for each other until the transaction of the previous one ends, so
    call it as late as possible, right before inserting the document.
    """

    @abstractmethod
    async def next_reservation_folio(self, hotel_id: int) -> str:
        """The next `R-000001` style folio of the hotel."""

    @abstractmethod
    async def next_receipt_number(self, hotel_id: int) -> str:
        """The next `C-000001` style receipt number of the hotel."""


class CashShiftRepository(ABC):
    """Cash shifts of the hotel in the tenant context."""

    @abstractmethod
    async def get_open_by_user(self, user_id: int) -> CashShift | None:
        """The user's open shift (at most one exists), or None."""

    @abstractmethod
    async def open(
        self, user_id: int, location_id: int, opening_float: Decimal, opened_at: datetime
    ) -> CashShift:
        """Persist an open shift. Raises OpenShiftAlreadyExistsError if the user already has one."""

    @abstractmethod
    async def lock_open_by_user(self, user_id: int) -> CashShift | None:
        """The user's open shift, locked against closing until the end of the transaction.

        Registering a payment uses it: a shift that is being closed makes the payment wait, and
        once closed it is no longer found, so a closed shift never receives a payment.
        """

    @abstractmethod
    async def lock_by_id(self, shift_id: int) -> CashShift | None:
        """The shift (open or closed) locked (`FOR UPDATE`) until the end of the transaction; None if it is not of this hotel."""

    @abstractmethod
    async def get_by_id(self, shift_id: int) -> CashShift | None:
        """The shift (open or closed); None if it does not exist or is another hotel's."""

    @abstractmethod
    async def close(
        self, shift_id: int, counted_cash: Decimal, notes: str | None, closed_at: datetime
    ) -> None:
        """Save the cut: counted cash, notes and closing moment together."""


class CashShiftReader(ABC):
    """Reads the cut of the shifts of the hotel (`v_cash_shift_summary`) and their payments (HU-23)."""

    @abstractmethod
    async def get_summary(self, shift_id: int) -> CashShiftSummary | None:
        """Totals by method, expected cash and difference of the shift; None if it is not of this hotel."""

    @abstractmethod
    async def list_payments(self, shift_id: int) -> Sequence[ShiftPayment]:
        """The payments received in the shift, oldest first, with their lines by method."""

    @abstractmethod
    async def search_closed(
        self, filters: CashShiftFilters, page_request: PageRequest
    ) -> Page[CashCutRow]:
        """The closed shifts that match every filter, the most recently closed first."""


class PaymentRepository(ABC):
    """Payments, their lines and receipts of the hotel in the tenant context."""

    @abstractmethod
    async def lock_reservation_account(self, reservation_id: int) -> ReservationAccount | None:
        """Lock the reservation (`SELECT ... FOR UPDATE`) until the end of the transaction and read its account.

        Two simultaneous payments of the same reservation take the lock one after the other, so
        the second one sees what the first one paid. None if it does not exist (or is another hotel's).
        """

    @abstractmethod
    async def add(self, new_payment: NewPayment) -> int:
        """Persist the payment with its lines; returns its id."""

    @abstractmethod
    async def get_receipt(self, payment_id: int) -> Receipt | None:
        """The receipt of the payment with hotel, location, guest, cashier and the balance left after it."""

    @abstractmethod
    async def mark_printed(self, payment_id: int, printed_at: datetime) -> None:
        """Save the moment the receipt was printed (the last time, if it is printed again)."""


class DailyPanelReader(ABC):
    """Reads what the home screen needs from the hotel in the tenant context (HU-45).

    Every method takes the optional `location_id`: only reservations with a room in that location
    (and only that location's rooms in the counts). Each one costs a fixed number of queries.
    """

    @abstractmethod
    async def arrivals_on(self, day: date, location_id: int | None) -> Sequence[PanelReservation]:
        """Reservations «Confirmada» or «Pendiente de anticipo» whose stay starts on `day`."""

    @abstractmethod
    async def departures_on(self, day: date, location_id: int | None) -> Sequence[PanelReservation]:
        """Reservations «En estancia» whose stay ends on `day`."""

    @abstractmethod
    async def overdue_arrivals_before(
        self, day: date, location_id: int | None
    ) -> Sequence[PanelReservation]:
        """«Confirmada» reservations whose stay started before `day`: no check-in and no no-show yet, oldest first."""

    @abstractmethod
    async def holds_ending_before(
        self, deadline: datetime, location_id: int | None
    ) -> Sequence[PanelReservation]:
        """«Pendiente de anticipo» reservations whose hold ends before `deadline`, the soonest first."""

    @abstractmethod
    async def count_rooms_by_status(self, location_id: int | None) -> dict[RoomStatus, int]:
        """How many active rooms have each status; statuses without rooms are absent."""


class RoomBoardReader(ABC):
    """Reads the room status board of the hotel in the tenant context (HU-24)."""

    @abstractmethod
    async def list_board(self, filters: RoomBoardFilters, today: date) -> Sequence[BoardRoom]:
        """The active rooms that match the filters, by location name and code.

        Each one carries the guest in it («En estancia») or, if it is not «Ocupada», the next
        «Confirmada» reservation that arrives (its last night not over on `today`), its open cleaning
        task and its open maintenance reports. A fixed number of queries, never one per room.
        """


class CleaningTaskRepository(ABC):
    """Assigns the cleaning tasks of the hotel in the tenant context (HU-25)."""

    @abstractmethod
    async def lock_for_assignment(self, task_id: int) -> TaskToAssign | None:
        """Lock the task (`SELECT ... FOR UPDATE`) until the end of the transaction and read it with its room.

        Two people assigning the same task, or one assigning while the employee takes it, go one after the
        other and the second one sees the status the first one left. None if it does not exist (or is another hotel's).
        """

    @abstractmethod
    async def assign(self, assignment: Assignment) -> None:
        """Give the task to the employee: `assigned_to`, `assigned_by`, `assigned_at` and the status `assigned`."""

    @abstractmethod
    async def take(self, taking: TaskTaking) -> bool:
        """The employee takes the task: `assigned`, `assigned_to` = them, `assigned_by` empty, `assigned_at` = now.

        A conditional update (`WHERE status = 'pending' AND assigned_to IS NULL`): False, with nothing
        changed, if somebody took or was given the task first.
        """


class CleaningTaskReader(ABC):
    """Reads what the cleaning screen of the front desk shows, in the tenant context (HU-25)."""

    @abstractmethod
    async def list_tasks(
        self, filters: CleaningTaskFilters, finished_from: datetime, finished_until: datetime
    ) -> Sequence[CleaningTaskCard]:
        """The open tasks plus the `done` ones finished in `[finished_from, finished_until)`, oldest first.

        A fixed number of queries, never one per task.
        """

    @abstractmethod
    async def get_task(self, task_id: int) -> CleaningTaskCard | None:
        """One card, whatever its status."""

    @abstractmethod
    async def list_staff(self, location_id: int) -> Sequence[CleaningStaffMember]:
        """The active housekeeping employees of the location with their open tasks, by name."""


class CleaningProgressRepository(ABC):
    """Starts and finishes the cleaning tasks of the employees, with their room, in the tenant context (HU-27)."""

    @abstractmethod
    async def lock_for_progress(self, task_id: int) -> TaskInProgress | None:
        """Lock the task (the lock of the assignment) and its room, and read them.

        Two taps on the same button, or reception reassigning meanwhile, go one after the other. None if it
        does not exist (or is another hotel's).
        """

    @abstractmethod
    async def start(self, start: CleaningStart) -> bool:
        """`assigned` to `in_progress` with `started_at`, and the room to the status of the start, together.

        A conditional update (`WHERE status = 'assigned' AND assigned_to = user`): False, with nothing changed,
        if the task is no longer so.
        """

    @abstractmethod
    async def finish(self, finish: CleaningFinish) -> bool:
        """`in_progress` to `done` with `finished_at`, and the room to the status of the finish, together.

        A conditional update (`WHERE status = 'in_progress' AND assigned_to = user`): False, with nothing
        changed, if the task is no longer so.
        """


class MaintenanceReportReader(ABC):
    """What the photo download and the cleaning ask about the maintenance reports, in the tenant context."""

    @abstractmethod
    async def find_photo_path(self, report_id: int) -> str | None:
        """The `photo_path` of the report, or None if it has no photo or does not exist for this hotel."""

    @abstractmethod
    async def has_open_blocking_report(self, room_id: int) -> bool:
        """Whether the room has a report that is not closed (see `OPEN_MAINTENANCE_STATUSES`) with `blocks_room`."""


class MaintenanceReportCatalog(ABC):
    """The maintenance reports as the list and the detail show them, in the tenant context (HU-28)."""

    @abstractmethod
    async def list_page(
        self, filters: MaintenanceReportFilters, page_request: PageRequest
    ) -> Page[MaintenanceReport]:
        """The latest first, in a fixed number of queries."""

    @abstractmethod
    async def get(self, report_id: int) -> MaintenanceReport | None: ...


class MaintenanceReportRepository(ABC):
    """Writes the maintenance reports and the status of their room, in the tenant context (HU-28).

    The lock of the ROOM comes first, always: two reports of one room, closed at the same time, go one after
    the other and the last one sees that nothing blocks the room any more.
    """

    @abstractmethod
    async def lock_room(self, room_id: int) -> MaintenanceRoom | None:
        """Lock the room and read it; None if it does not exist (or is another hotel's)."""

    @abstractmethod
    async def lock_report(self, report_id: int) -> ReportToFollowUp | None:
        """Lock the room of the report, then the report, and read them; None if it does not exist."""

    @abstractmethod
    async def add(self, report: NewMaintenanceReport) -> int:
        """Persist the report as `open` and return its id."""

    @abstractmethod
    async def start_repair(self, report_id: int) -> bool:
        """`open` to `in_progress`. A conditional update: False, with nothing changed, if it is no longer so."""

    @abstractmethod
    async def close(self, closing: ReportClosing) -> bool:
        """To `closed` with its notes. A conditional update: False, with nothing changed, if it already was."""

    @abstractmethod
    async def room_activity(self, room_id: int) -> RoomActivity:
        """Whether a guest is in the room and the status of its open cleaning task."""

    @abstractmethod
    async def set_room_status(self, room_id: int, status: RoomStatus) -> None: ...


class StaffNotificationRepository(ABC):
    """The in-app notices of the staff of the hotel in the tenant context (RF-47)."""

    @abstractmethod
    async def add(self, notification: NewStaffNotification) -> StaffNotification:
        """Persist the notice in the transaction of the operation (unread, no push sent yet)."""
