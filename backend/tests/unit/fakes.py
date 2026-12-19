from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from backend.domain.audit import AuditEntry
from backend.domain.auth import LoginAttemptWindow
from backend.domain.cash import (
    CashCutRow,
    CashShift,
    CashShiftFilters,
    CashShiftSummary,
    OpenShiftAlreadyExistsError,
    ShiftPayment,
)
from backend.domain.enums import HotelStatus, LoginScope, PaymentMethod, RoomStatus
from backend.domain.errors import (
    DuplicateNameError,
    DuplicateRoomCodeError,
    EmailAlreadyRegisteredError,
)
from backend.domain.hotels import HotelAccess, HotelProfile
from backend.domain.locations import Location, LocationValues
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import (
    AuditLog,
    CashShiftReader,
    CashShiftRepository,
    Clock,
    HotelProfileReader,
    LocationRepository,
    LoginAttemptRepository,
    PasswordHasher,
    PlatformSessionRepository,
    RoomRepository,
    RoomTypeRepository,
    SeasonRepository,
    SessionRepository,
    TenantContext,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.room_types import RoomType, RoomTypeValues
from backend.domain.rooms import (
    BlockingReservation,
    Room,
    RoomFilters,
    RoomLocationSummary,
    RoomTypeSummary,
    RoomValues,
)
from backend.domain.seasons import Season, SeasonValues
from backend.domain.sessions import NewSession, Session
from backend.domain.users import NewUser, User, UserFilters, UserUpdate

DEFAULT_HOTEL_ID = 1


class FakeClock(Clock):
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 8, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakePasswordHasher(PasswordHasher):
    """Reversible fake: never use outside tests. Counts verifications to check timing protection."""

    def __init__(self) -> None:
        self.verify_calls: list[str] = []

    def hash(self, password: str) -> str:
        return f"hashed:{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        self.verify_calls.append(password_hash)
        return password_hash == self.hash(password)


class FakeTenantContext(TenantContext):
    """Records the hotels activated, in order."""

    def __init__(self) -> None:
        self.activated_hotel_ids: list[int] = []

    async def activate(self, hotel_id: int) -> None:
        self.activated_hotel_ids.append(hotel_id)


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[int, User] = {}
        self.hotel_status = HotelStatus.ACTIVE

    async def get_by_id(self, user_id: int) -> User | None:
        return self.users.get(user_id)

    async def get_by_email(self, normalized_email: str) -> User | None:
        return next((u for u in self.users.values() if u.email.lower() == normalized_email), None)

    async def find_hotel_access_by_email(self, normalized_email: str) -> HotelAccess | None:
        user = await self.get_by_email(normalized_email)
        return HotelAccess(user.hotel_id, self.hotel_status) if user is not None else None

    async def add(self, new_user: NewUser) -> User:
        if await self.get_by_email(new_user.email) is not None:
            raise EmailAlreadyRegisteredError
        user = User(
            id=len(self.users) + 1,
            hotel_id=DEFAULT_HOTEL_ID,
            full_name=new_user.full_name,
            email=new_user.email,
            password_hash=new_user.password_hash,
            role=new_user.role,
            location_id=new_user.location_id,
            is_active=True,
        )
        self.users[user.id] = user
        return user

    async def list_page(self, filters: UserFilters, page_request: PageRequest) -> Page[User]:
        matching = [
            user
            for user in sorted(
                self.users.values(), key=lambda user: (user.full_name.lower(), user.id)
            )
            if filters.role in (None, user.role)
        ]
        start = page_request.offset
        return Page(
            items=tuple(matching[start : start + page_request.page_size]),
            total=len(matching),
            page=page_request.page,
            page_size=page_request.page_size,
        )

    async def update(self, user_id: int, new_values: UserUpdate) -> User:
        taken = await self.get_by_email(new_values.email)
        if taken is not None and taken.id != user_id:
            raise EmailAlreadyRegisteredError
        self.users[user_id] = replace(
            self.users[user_id],
            full_name=new_values.full_name,
            email=new_values.email,
            role=new_values.role,
            location_id=new_values.location_id,
        )
        return self.users[user_id]

    async def set_active(self, user_id: int, is_active: bool) -> None:
        self.users[user_id] = replace(self.users[user_id], is_active=is_active)

    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None:
        self.users[user_id] = replace(self.users[user_id], last_login_at=logged_in_at)

    async def set_password_hash(self, user_id: int, password_hash: str) -> None:
        self.users[user_id] = replace(self.users[user_id], password_hash=password_hash)

    def deactivate(self, user_id: int) -> None:
        self.users[user_id] = replace(self.users[user_id], is_active=False)


class InMemorySessionRepository(SessionRepository):
    def __init__(self) -> None:
        self.sessions: dict[int, Session] = {}

    async def add(self, new_session: NewSession) -> Session:
        session = Session(
            id=len(self.sessions) + 1,
            owner_id=new_session.owner_id,
            refresh_token_hash=new_session.refresh_token_hash,
            created_at=new_session.created_at,
            last_activity_at=new_session.created_at,
            expires_at=new_session.expires_at,
            user_agent=new_session.user_agent,
            ip_address=new_session.ip_address,
        )
        self.sessions[session.id] = session
        return session

    async def get_by_id(self, session_id: int) -> Session | None:
        return self.sessions.get(session_id)

    async def rotate_refresh_token(
        self, session_id: int, expected_hash: str, new_hash: str, activity_at: datetime
    ) -> bool:
        session = self.sessions[session_id]
        if session.refresh_token_hash != expected_hash or session.revoked_at is not None:
            return False
        self.sessions[session_id] = replace(
            session, refresh_token_hash=new_hash, last_activity_at=activity_at
        )
        return True

    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None:
        self.sessions[session_id] = replace(self.sessions[session_id], last_activity_at=activity_at)

    async def revoke(self, session_id: int, revoked_at: datetime) -> None:
        session = self.sessions[session_id]
        if session.revoked_at is None:
            self.sessions[session_id] = replace(session, revoked_at=revoked_at)

    async def revoke_all_for_owner(
        self, owner_id: int, revoked_at: datetime, except_session_id: int | None = None
    ) -> int:
        open_ids = [
            s.id
            for s in self.sessions.values()
            if s.owner_id == owner_id and s.revoked_at is None and s.id != except_session_id
        ]
        for session_id in open_ids:
            await self.revoke(session_id, revoked_at)
        return len(open_ids)


class InMemoryUserSessionRepository(InMemorySessionRepository, UserSessionRepository):
    pass


class InMemoryPlatformSessionRepository(InMemorySessionRepository, PlatformSessionRepository):
    pass


class FakeHotelProfileReader(HotelProfileReader):
    def __init__(self, status: HotelStatus = HotelStatus.ACTIVE) -> None:
        self.status = status

    async def get_current(self) -> HotelProfile | None:
        return HotelProfile(
            id=DEFAULT_HOTEL_ID,
            name="Hotel Real del Gorrión",
            timezone="America/Mexico_City",
            status=self.status,
        )


class InMemoryLoginAttemptRepository(LoginAttemptRepository):
    def __init__(self) -> None:
        self.attempts: list[tuple[LoginScope, str, str | None, datetime]] = []

    async def window(
        self, scope: LoginScope, email: str, ip_address: str | None, since: datetime
    ) -> LoginAttemptWindow:
        times = [
            at
            for (s, e, ip, at) in self.attempts
            if (s, e, ip) == (scope, email, ip_address) and at > since
        ]
        return LoginAttemptWindow(count=len(times), oldest_attempt_at=min(times, default=None))

    async def record_failure(
        self,
        scope: LoginScope,
        email: str,
        ip_address: str | None,
        attempted_at: datetime,
        purge_before: datetime,
    ) -> None:
        self.attempts = [a for a in self.attempts if a[3] >= purge_before]
        self.attempts.append((scope, email, ip_address, attempted_at))

    async def clear(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        self.attempts = [a for a in self.attempts if a[:3] != (scope, email, ip_address)]


class RecordingAuditLog(AuditLog):
    """Keeps the entries it receives, in order."""

    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def record(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


class InMemoryLocationRepository(LocationRepository):
    def __init__(self) -> None:
        self.locations: dict[int, Location] = {}
        self.active_housekeeping_users: dict[int, int] = {}
        self.writes = 0

    def seed(self, location: Location, housekeeping_users: int = 0) -> Location:
        self.locations[location.id] = location
        self.active_housekeeping_users[location.id] = housekeeping_users
        return location

    def _name_taken(self, name: str, except_id: int | None = None) -> bool:
        return any(
            other.name.lower() == name.lower()
            for other in self.locations.values()
            if other.id != except_id
        )

    async def list_all(self, *, include_inactive: bool) -> list[Location]:
        found = [loc for loc in self.locations.values() if include_inactive or loc.is_active]
        return sorted(found, key=lambda loc: (loc.name.lower(), loc.id))

    async def get_by_id(self, location_id: int) -> Location | None:
        return self.locations.get(location_id)

    async def get_active(self, location_id: int) -> Location | None:
        found = self.locations.get(location_id)
        return found if found and found.is_active else None

    async def add(self, values: LocationValues) -> Location:
        if self._name_taken(values.name):
            raise DuplicateNameError
        self.writes += 1
        location = Location(len(self.locations) + 1, values.name, values.address, values.is_active)
        return self.seed(location)

    async def update(self, location_id: int, values: LocationValues) -> Location:
        if self._name_taken(values.name, except_id=location_id):
            raise DuplicateNameError
        self.writes += 1
        current = self.locations[location_id]
        self.locations[location_id] = replace(
            current, name=values.name, address=values.address, is_active=values.is_active
        )
        return self.locations[location_id]

    async def count_active_housekeeping_users(self, location_id: int) -> int:
        return self.active_housekeeping_users.get(location_id, 0)


class InMemoryRoomTypeRepository(RoomTypeRepository):
    def __init__(self) -> None:
        self.room_types: dict[int, RoomType] = {}
        self.writes = 0

    def seed(self, room_type: RoomType) -> RoomType:
        self.room_types[room_type.id] = room_type
        return room_type

    def _name_taken(self, name: str, except_id: int | None = None) -> bool:
        return any(
            other.name.lower() == name.lower()
            for other in self.room_types.values()
            if other.id != except_id
        )

    async def list_all(self, *, include_inactive: bool) -> list[RoomType]:
        found = [rt for rt in self.room_types.values() if include_inactive or rt.is_active]
        return sorted(found, key=lambda rt: (rt.name.lower(), rt.id))

    async def get_by_id(self, room_type_id: int) -> RoomType | None:
        return self.room_types.get(room_type_id)

    async def add(self, values: RoomTypeValues) -> RoomType:
        if self._name_taken(values.name):
            raise DuplicateNameError
        self.writes += 1
        return self.seed(RoomType(len(self.room_types) + 1, **asdict_of(values)))

    async def update(self, room_type_id: int, values: RoomTypeValues) -> RoomType:
        if self._name_taken(values.name, except_id=room_type_id):
            raise DuplicateNameError
        self.writes += 1
        self.room_types[room_type_id] = replace(self.room_types[room_type_id], **asdict_of(values))
        return self.room_types[room_type_id]


def asdict_of(values: RoomTypeValues) -> dict[str, object]:
    return {field: getattr(values, field) for field in RoomTypeValues.__dataclass_fields__}


class InMemorySeasonRepository(SeasonRepository):
    def __init__(self) -> None:
        self.seasons: dict[int, Season] = {}
        self.writes = 0

    def seed(self, season: Season) -> Season:
        self.seasons[season.id] = season
        return season

    def _name_taken(self, name: str, except_id: int | None = None) -> bool:
        return any(
            other.name.lower() == name.lower()
            for other in self.seasons.values()
            if other.id != except_id
        )

    async def list_all(self, *, include_inactive: bool) -> list[Season]:
        found = [s for s in self.seasons.values() if include_inactive or s.is_active]
        return sorted(found, key=lambda s: (s.start_date, s.id))

    async def list_active_covering(self, first_night: date, last_night: date) -> list[Season]:
        return [
            s
            for s in await self.list_all(include_inactive=False)
            if s.start_date <= last_night and s.end_date >= first_night
        ]

    async def get_by_id(self, season_id: int) -> Season | None:
        return self.seasons.get(season_id)

    async def add(self, values: SeasonValues) -> Season:
        if self._name_taken(values.name):
            raise DuplicateNameError
        self.writes += 1
        return self.seed(Season(len(self.seasons) + 1, **season_fields_of(values)))

    async def update(self, season_id: int, values: SeasonValues) -> Season:
        if self._name_taken(values.name, except_id=season_id):
            raise DuplicateNameError
        self.writes += 1
        self.seasons[season_id] = Season(season_id, **season_fields_of(values))
        return self.seasons[season_id]


def season_fields_of(values: SeasonValues) -> dict[str, object]:
    return {field: getattr(values, field) for field in SeasonValues.__dataclass_fields__}


class InMemoryRoomRepository(RoomRepository):
    """Rooms in memory. `holding` maps a room id to the reservations that hold it (with their last night's date)."""

    def __init__(self) -> None:
        self.rooms: dict[int, Room] = {}
        self.holding: dict[int, list[tuple[BlockingReservation, date]]] = {}
        self.locations: dict[int, str] = {1: "Centro", 2: "Torre Norte"}
        self.room_types: dict[int, RoomTypeSummary] = {}
        self.writes = 0
        self.asked_from_dates: list[date] = []

    def seed(self, room: Room) -> Room:
        self.rooms[room.id] = room
        return room

    def _code_taken(self, location_id: int, code: str, except_id: int | None = None) -> bool:
        return any(
            other.location.id == location_id and other.code.lower() == code.lower()
            for other in self.rooms.values()
            if other.id != except_id
        )

    def _build(self, room_id: int, values: RoomValues, status: RoomStatus) -> Room:
        return Room(
            id=room_id,
            code=values.code,
            location=RoomLocationSummary(values.location_id, self.locations[values.location_id]),
            room_type=self.room_types[values.room_type_id],
            status=status,
            is_active=values.is_active,
            notes=values.notes,
        )

    async def list_all(self, filters: RoomFilters) -> list[Room]:
        found = [
            room
            for room in self.rooms.values()
            if (filters.include_inactive or room.is_active)
            and filters.location_id in (None, room.location.id)
            and filters.room_type_id in (None, room.room_type.id)
            and filters.status in (None, room.status)
        ]
        return sorted(found, key=lambda room: (room.location.name.lower(), room.code.lower()))

    async def list_operable(self, location_id: int | None = None) -> list[Room]:
        return await self.list_all(RoomFilters(location_id=location_id))

    async def get_by_id(self, room_id: int) -> Room | None:
        return self.rooms.get(room_id)

    async def add(self, values: RoomValues) -> Room:
        if self._code_taken(values.location_id, values.code):
            raise DuplicateRoomCodeError
        self.writes += 1
        return self.seed(self._build(len(self.rooms) + 1, values, RoomStatus.AVAILABLE))

    async def update(self, room_id: int, values: RoomValues) -> Room:
        if self._code_taken(values.location_id, values.code, except_id=room_id):
            raise DuplicateRoomCodeError
        self.writes += 1
        return self.seed(self._build(room_id, values, self.rooms[room_id].status))

    async def list_reservations_holding(
        self, room_id: int, from_date: date
    ) -> list[BlockingReservation]:
        self.asked_from_dates.append(from_date)
        return [
            reservation
            for reservation, check_out in self.holding.get(room_id, [])
            if check_out > from_date
        ]


class InMemoryCashShiftRepository(CashShiftRepository):
    def __init__(self, location_names: dict[int, str] | None = None) -> None:
        self.shifts: list[CashShift] = []
        self._location_names = location_names or {}

    async def get_open_by_user(self, user_id: int) -> CashShift | None:
        return next((s for s in self.shifts if s.user_id == user_id and s.is_open), None)

    async def open(
        self, user_id: int, location_id: int, opening_float: Decimal, opened_at: datetime
    ) -> CashShift:
        if await self.get_open_by_user(user_id) is not None:
            raise OpenShiftAlreadyExistsError
        shift = CashShift(
            id=len(self.shifts) + 1,
            user_id=user_id,
            location_id=location_id,
            location_name=self._location_names.get(location_id, "Centro"),
            opening_float=opening_float,
            opened_at=opened_at,
        )
        self.shifts.append(shift)
        return shift

    async def lock_open_by_user(self, user_id: int) -> CashShift | None:
        return await self.get_open_by_user(user_id)

    async def get_by_id(self, shift_id: int) -> CashShift | None:
        return next((s for s in self.shifts if s.id == shift_id), None)

    async def lock_by_id(self, shift_id: int) -> CashShift | None:
        return await self.get_by_id(shift_id)

    async def close(
        self, shift_id: int, counted_cash: Decimal, notes: str | None, closed_at: datetime
    ) -> None:
        index = next(i for i, s in enumerate(self.shifts) if s.id == shift_id)
        self.shifts[index] = replace(
            self.shifts[index], counted_cash=counted_cash, notes=notes, closed_at=closed_at
        )


class InMemoryCashShiftReader(CashShiftReader):
    """Computes the summary like `v_cash_shift_summary` from the payments seeded for each shift."""

    def __init__(self, shifts: InMemoryCashShiftRepository) -> None:
        self._shifts = shifts
        self.payments: dict[int, list[ShiftPayment]] = {}

    async def get_summary(self, shift_id: int) -> CashShiftSummary | None:
        shift = await self._shifts.get_by_id(shift_id)
        if shift is None:
            return None
        totals = {method: Decimal("0.00") for method in PaymentMethod}
        for payment in self.payments.get(shift_id, []):
            for line in payment.lines:
                totals[line.method] += line.amount
        expected = shift.opening_float + totals[PaymentMethod.CASH]
        return CashShiftSummary(
            opening_float=shift.opening_float,
            cash_total=totals[PaymentMethod.CASH],
            transfer_total=totals[PaymentMethod.TRANSFER],
            terminal_total=totals[PaymentMethod.CARD_TERMINAL],
            expected_cash=expected,
            counted_cash=shift.counted_cash,
            cash_difference=(None if shift.counted_cash is None else shift.counted_cash - expected),
        )

    async def list_payments(self, shift_id: int) -> list[ShiftPayment]:
        return list(self.payments.get(shift_id, []))

    async def search_closed(
        self, filters: CashShiftFilters, page_request: PageRequest
    ) -> Page[CashCutRow]:
        rows: list[CashCutRow] = []
        for shift in self._shifts.shifts:
            summary = await self.get_summary(shift.id)
            if shift.closed_at is None or summary is None:
                continue
            if filters.user_id not in (None, shift.user_id):
                continue
            rows.append(
                CashCutRow(
                    shift.id,
                    shift.user_id,
                    shift.user_name,
                    shift.location_id,
                    shift.location_name,
                    shift.opened_at,
                    shift.closed_at,
                    summary,
                )
            )
        page = rows[page_request.offset : page_request.offset + page_request.page_size]
        return Page(tuple(page), len(rows), page_request.page, page_request.page_size)
