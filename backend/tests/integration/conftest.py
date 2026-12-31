import os
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.domain.access import Module
from backend.domain.users import UserRole
from tests.integration.database_provisioning import (
    current_xdist_worker,
    database_url_for_worker,
    provision_worker_database,
)
from tests.integration.tenancy import TenantHotel, TenantUser, TwoHotels
from tests.integration.tenant_test_router import build_tenant_test_router
from tests.unit.fakes import FakeClock

TEST_DATABASE_NAME = "staysync_test"
DEFAULT_APP_PASSWORD = "staysync_app_dev"
DEFAULT_PLATFORM_PASSWORD = "staysync_platform_dev"


def _url(user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@localhost:5432/{TEST_DATABASE_NAME}"


APP_PASSWORD = os.environ.get("STAYSYNC_APP_DB_PASSWORD", DEFAULT_APP_PASSWORD)
PLATFORM_PASSWORD = os.environ.get("STAYSYNC_PLATFORM_DB_PASSWORD", DEFAULT_PLATFORM_PASSWORD)
# The app runs as `staysync_app` and the admin panel as `staysync_platform`; setup, truncation and
# migrations use the schema OWNER, because the app roles can neither truncate nor bypass RLS.
APP_DATABASE_URL = os.environ.get("STAYSYNC_DATABASE_URL", _url("staysync_app", APP_PASSWORD))
PLATFORM_DATABASE_URL = os.environ.get(
    "STAYSYNC_PLATFORM_DATABASE_URL", _url("staysync_platform", PLATFORM_PASSWORD)
)
OWNER_DATABASE_URL = os.environ.get(
    "STAYSYNC_MIGRATIONS_DATABASE_URL", _url("staysync", "staysync")
)

# Tables are truncated between tests: refuse to run against anything that is not a test database.
for _database_url in (APP_DATABASE_URL, PLATFORM_DATABASE_URL, OWNER_DATABASE_URL):
    if not (make_url(_database_url).database or "").endswith("_test"):
        raise RuntimeError(
            "Integration tests truncate every table. The STAYSYNC_*DATABASE_URL variables must "
            "point to a database whose name ends in '_test'."
        )

# With pytest-xdist every worker has its own database (`<base>_gw0`...), created from a template in
# `migrated_database`; without xdist the URLs are used as they are.
XDIST_WORKER = current_xdist_worker()
BASE_OWNER_DATABASE_URL = OWNER_DATABASE_URL
APP_DATABASE_URL = database_url_for_worker(APP_DATABASE_URL, XDIST_WORKER)
PLATFORM_DATABASE_URL = database_url_for_worker(PLATFORM_DATABASE_URL, XDIST_WORKER)
OWNER_DATABASE_URL = database_url_for_worker(OWNER_DATABASE_URL, XDIST_WORKER)

# The CLI commands and the app settings read the databases from the environment.
os.environ["STAYSYNC_DATABASE_URL"] = APP_DATABASE_URL
os.environ["STAYSYNC_PLATFORM_DATABASE_URL"] = PLATFORM_DATABASE_URL
os.environ["STAYSYNC_MIGRATIONS_DATABASE_URL"] = OWNER_DATABASE_URL
os.environ["STAYSYNC_APP_DB_PASSWORD"] = APP_PASSWORD
os.environ["STAYSYNC_PLATFORM_DB_PASSWORD"] = PLATFORM_PASSWORD

from backend.api import dependencies  # noqa: E402
from backend.api.access_control import require_module  # noqa: E402
from backend.api.main import create_app  # noqa: E402
from backend.domain.tokens import TokenType  # noqa: E402
from backend.infrastructure.config import get_settings  # noqa: E402
from backend.infrastructure.database.migrator import set_role_passwords, upgrade_to_head  # noqa: E402
from backend.infrastructure.security import (  # noqa: E402
    JwtTokenService,
    PwdlibPasswordHasher,
    Sha256TokenHasher,
)

get_settings.cache_clear()

PASSWORD = "Secreta123"
CreateUser = Callable[..., Awaitable[int]]
CreateLocation = Callable[..., Awaitable[int]]
CreateRoomType = Callable[..., Awaitable[int]]
CreateRoom = Callable[..., Awaitable[int]]
CreateHotel = Callable[..., Awaitable[int]]
TEST_HOTEL_SLUG = "hotel-test"


def prepare_database() -> None:
    """Migrate with the owner role and give the app roles their passwords (as `staysync-migrate` does)."""
    upgrade_to_head(OWNER_DATABASE_URL)
    set_role_passwords(
        OWNER_DATABASE_URL, app_password=APP_PASSWORD, platform_password=PLATFORM_PASSWORD
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_database(worker_id: str, testrun_uid: str) -> None:
    """Leave the test database migrated, using the same code path as `staysync-migrate`.

    Without xdist it migrates the configured database. With xdist, each worker gets its own database
    cloned from a template that is migrated once per run.

    This fixture is synchronous on purpose: Alembic's async env runs its own event loop,
    which cannot be started inside a running one.
    """
    if worker_id == "master":
        prepare_database()
        return
    provision_worker_database(
        BASE_OWNER_DATABASE_URL, worker_id, testrun_uid, APP_PASSWORD, PLATFORM_PASSWORD
    )


@pytest.fixture
async def engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    """OWNER engine: bypasses row-level security. For test setup, truncation and assertions only."""
    owner_engine = create_async_engine(OWNER_DATABASE_URL, poolclass=NullPool)
    async with owner_engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE hotels, platform_users, login_attempts RESTART IDENTITY CASCADE")
        )
    yield owner_engine
    await owner_engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Owner sessions (no RLS): to prepare data and to inspect what the app wrote."""
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def app_engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    role_engine = create_async_engine(APP_DATABASE_URL, poolclass=NullPool)
    yield role_engine
    await role_engine.dispose()


@pytest.fixture
async def platform_engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    role_engine = create_async_engine(PLATFORM_DATABASE_URL, poolclass=NullPool)
    yield role_engine
    await role_engine.dispose()


@pytest.fixture
def app_session_factory(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(app_engine, expire_on_commit=False)


@pytest.fixture
def platform_session_factory(platform_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(platform_engine, expire_on_commit=False)


@pytest.fixture
def create_hotel(session_factory: async_sessionmaker[AsyncSession]) -> CreateHotel:
    async def _create_hotel(name: str = "Hotel Test", slug: str = TEST_HOTEL_SLUG) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text("SELECT provision_hotel(:name, :slug, 'America/Mexico_City')"),
                {"name": name, "slug": slug},
            )
            return result.scalar_one()

    return _create_hotel


@pytest.fixture
async def hotel_id(create_hotel: CreateHotel) -> int:
    return await create_hotel()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 1, 1, 8, 0, tzinfo=UTC))


def build_protected_test_router() -> APIRouter:
    """Stand-in for the future modules: one route per `Module`, protected by `require_module`."""
    router = APIRouter(prefix="/test-modules")
    for module in Module:
        router.add_api_route(
            f"/{module.value}",
            _module_endpoint(module),
            methods=["GET"],
            dependencies=[Depends(require_module(module))],
        )
    return router


def _module_endpoint(module: Module) -> Callable[[], Awaitable[dict[str, str]]]:
    async def endpoint() -> dict[str, str]:
        return {"module": module.value}

    return endpoint


@pytest.fixture
def app(
    app_session_factory: async_sessionmaker[AsyncSession],
    platform_session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
) -> FastAPI:
    application = create_app()
    application.include_router(build_protected_test_router())
    application.include_router(build_tenant_test_router())
    application.dependency_overrides[dependencies.get_session_factory] = lambda: app_session_factory
    application.dependency_overrides[dependencies.get_platform_session_factory] = lambda: (
        platform_session_factory
    )
    application.dependency_overrides[dependencies.get_clock] = lambda: clock
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
def create_location(
    session_factory: async_sessionmaker[AsyncSession], hotel_id: int
) -> CreateLocation:
    async def _create_location(name: str = "Centro", hotel: int | None = None) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text(
                    "INSERT INTO locations (hotel_id, name, address) "
                    "VALUES (:hotel_id, :name, 'Calle 1') RETURNING id"
                ),
                {"hotel_id": hotel or hotel_id, "name": name},
            )
            return result.scalar_one()

    return _create_location


@pytest.fixture
def create_room_type(
    session_factory: async_sessionmaker[AsyncSession], hotel_id: int
) -> CreateRoomType:
    async def _create_room_type(
        name: str = "Sencilla",
        hotel: int | None = None,
        is_active: bool = True,
        category: str = "room",
    ) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text(
                    "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, "
                    "base_price, is_active, category) VALUES (:hotel_id, :name, 2, 4, 800, :is_active, "
                    "CAST(:category AS room_category)) RETURNING id"
                ),
                {
                    "hotel_id": hotel or hotel_id,
                    "name": name,
                    "is_active": is_active,
                    "category": category,
                },
            )
            return result.scalar_one()

    return _create_room_type


@pytest.fixture
def create_room(session_factory: async_sessionmaker[AsyncSession], hotel_id: int) -> CreateRoom:
    async def _create_room(
        location_id: int,
        room_type_id: int,
        code: str = "101",
        is_active: bool = True,
        hotel: int | None = None,
        status: str = "available",
    ) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text(
                    "INSERT INTO rooms (hotel_id, location_id, room_type_id, code, is_active, status) "
                    "VALUES (:hotel_id, :location_id, :room_type_id, :code, :is_active, "
                    "CAST(:status AS room_status)) RETURNING id"
                ),
                {
                    "hotel_id": hotel or hotel_id,
                    "location_id": location_id,
                    "room_type_id": room_type_id,
                    "code": code,
                    "is_active": is_active,
                    "status": status,
                },
            )
            return result.scalar_one()

    return _create_room


@pytest.fixture
def create_user(session_factory: async_sessionmaker[AsyncSession], hotel_id: int) -> CreateUser:
    password_hasher = PwdlibPasswordHasher()

    async def _create_user(
        email: str = "ana@hotel.mx",
        password: str | None = PASSWORD,
        role: UserRole = UserRole.MANAGER,
        full_name: str = "Ana López",
        is_active: bool = True,
        location_id: int | None = None,
        hotel: int | None = None,
    ) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text(
                    "INSERT INTO users (hotel_id, full_name, email, password_hash, role, location_id, "
                    "is_active) VALUES (:hotel_id, :full_name, :email, :password_hash, "
                    "CAST(:role AS user_role), :location_id, :is_active) RETURNING id"
                ),
                {
                    "hotel_id": hotel or hotel_id,
                    "full_name": full_name,
                    "email": email,
                    "password_hash": password_hasher.hash(password) if password else None,
                    "role": role.value,
                    "location_id": location_id,
                    "is_active": is_active,
                },
            )
            return result.scalar_one()

    return _create_user


REFRESH_COOKIE = "staysync_refresh"


async def login(
    client: httpx.AsyncClient, email: str = "ana@hotel.mx", password: str = PASSWORD
) -> str:
    """Log in and return the access token. The refresh cookie stays in the client's cookie jar."""
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def login_with_refresh_token(
    client: httpx.AsyncClient, email: str = "ana@hotel.mx", password: str = PASSWORD
) -> tuple[str, str]:
    """(access token, refresh token): the refresh token is read from the Set-Cookie header."""
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response.cookies[REFRESH_COOKIE]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_tenant_hotel(
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
    label: str,
) -> TenantHotel:
    """Provision a hotel, its location and one user per role, each with an open session.

    Sessions are inserted directly (not through the login) so the fixture stays fast; each user gets a
    valid access token (valid for an hour of the fake clock).
    """
    token_hasher = Sha256TokenHasher()
    token_service = JwtTokenService(get_settings().require_token_secrets(), clock)
    name = f"Hotel {label}"
    slug = f"hotel-{label.lower()}"
    location_name = f"Sucursal {label}"
    async with session_factory() as session, session.begin():
        hotel_id = (
            await session.execute(
                text("SELECT provision_hotel(:name, :slug, 'America/Mexico_City')"),
                {"name": name, "slug": slug},
            )
        ).scalar_one()
        location_id = (
            await session.execute(
                text(
                    "INSERT INTO locations (hotel_id, name, address) "
                    "VALUES (:hotel_id, :name, 'Calle 1') RETURNING id"
                ),
                {"hotel_id": hotel_id, "name": location_name},
            )
        ).scalar_one()
        user_ids: dict[UserRole, int] = {}
        for role in UserRole:
            user_ids[role] = (
                await session.execute(
                    text(
                        "INSERT INTO users (hotel_id, full_name, email, password_hash, role, "
                        "location_id) VALUES (:hotel_id, :full_name, :email, :password_hash, "
                        "CAST(:role AS user_role), :location_id) RETURNING id"
                    ),
                    {
                        "hotel_id": hotel_id,
                        "full_name": f"{role.value.title()} {label}",
                        "email": f"{role.value}@{slug}.mx",
                        "password_hash": None,
                        "role": role.value,
                        "location_id": location_id if role is UserRole.HOUSEKEEPING else None,
                    },
                )
            ).scalar_one()
        users = {}
        for role, user_id in user_ids.items():
            session_id = (
                await session.execute(
                    text(
                        "INSERT INTO user_sessions (hotel_id, user_id, refresh_token_hash, "
                        "created_at, last_activity_at, expires_at) "
                        "VALUES (:hotel_id, :user_id, :token_hash, :now, :now, :expires_at) "
                        "RETURNING id"
                    ),
                    {
                        "hotel_id": hotel_id,
                        "user_id": user_id,
                        "token_hash": token_hasher.hash(f"unused-refresh-{hotel_id}-{user_id}"),
                        "now": clock.now(),
                        "expires_at": clock.now() + timedelta(hours=12),
                    },
                )
            ).scalar_one()
            token = token_service.issue(
                TokenType.HOTEL_ACCESS,
                user_id=user_id,
                session_id=session_id,
                role=role.value,
                hotel_id=hotel_id,
                issued_at=clock.now(),
                lifetime=timedelta(hours=1),
            ).value
            users[role] = TenantUser(user_id, f"{role.value}@{slug}.mx", role, token)
    return TenantHotel(hotel_id, name, slug, location_id, location_name, users)


@pytest.fixture
async def two_hotels(
    session_factory: async_sessionmaker[AsyncSession], clock: FakeClock
) -> TwoHotels:
    """Hotels A and B, each with a location and a logged-in user per role. Reuse it to prove isolation."""
    hotel_a = await _create_tenant_hotel(session_factory, clock, "Alfa")
    hotel_b = await _create_tenant_hotel(session_factory, clock, "Beta")
    return TwoHotels(a=hotel_a, b=hotel_b)


@pytest.fixture
async def manager_headers(create_user: CreateUser, client: httpx.AsyncClient) -> dict[str, str]:
    await create_user(email="gerente@hotel.mx", role=UserRole.MANAGER, full_name="Gerente Uno")
    return bearer(await login(client, "gerente@hotel.mx"))


# The fake clock is 2026-01-01 08:00 UTC, so «today» for the hotel is 2026-01-01.
FUTURE_STAY = (date(2026, 2, 10), date(2026, 2, 12))


@pytest.fixture
def reserve(
    session_factory: async_sessionmaker[AsyncSession], hotel_id: int
) -> Callable[..., Awaitable[int]]:
    """Insert (as the owner) a reservation holding `room_id` for the dates; returns its id."""
    counter = 0

    async def _reserve(
        room_id: int,
        stay: tuple[date, date] = FUTURE_STAY,
        status: str = "confirmed",
        released: bool = False,
        folio: str | None = None,
    ) -> int:
        nonlocal counter
        counter += 1
        async with session_factory() as session, session.begin():
            params = {"hotel_id": hotel_id, "folio": folio or f"R-{counter:04d}"}
            guest_id = (
                await session.execute(
                    text(
                        "INSERT INTO guests (hotel_id, full_name, phone) "
                        "VALUES (:hotel_id, 'Huésped', '5551234567') RETURNING id"
                    ),
                    params,
                )
            ).scalar_one()
            user_id = (
                await session.execute(
                    text(
                        "INSERT INTO users (hotel_id, full_name, email, role) "
                        f"VALUES (:hotel_id, 'Gerente', 'creador{counter}@hotel.mx', 'manager') "
                        "RETURNING id"
                    ),
                    params,
                )
            ).scalar_one()
            cancellation = "'guest_request'" if status == "cancelled" else "NULL"
            reservation_id = (
                await session.execute(
                    text(
                        "INSERT INTO reservations (hotel_id, folio, guest_id, status, "
                        "deposit_percentage, created_by, cancellation_type) VALUES "
                        "(:hotel_id, :folio, :guest_id, CAST(:status AS reservation_status), 50, "
                        f":user_id, {cancellation}) RETURNING id"
                    ),
                    params | {"guest_id": guest_id, "user_id": user_id, "status": status},
                )
            ).scalar_one()
            await session.execute(
                text(
                    "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, "
                    "check_in_date, check_out_date, guests_count, released_at) VALUES "
                    "(:hotel_id, :reservation_id, :room_id, :check_in, :check_out, 1, "
                    "CASE WHEN :released THEN now() END)"
                ),
                params
                | {
                    "reservation_id": reservation_id,
                    "room_id": room_id,
                    "check_in": stay[0],
                    "check_out": stay[1],
                    "released": released,
                },
            )
            return reservation_id

    return _reserve


@dataclass(frozen=True)
class Rooms:
    first: int
    second: int
    type_id: int


@pytest.fixture
async def rooms(
    create_location: CreateLocation, create_room_type: CreateRoomType, create_room: CreateRoom
) -> Rooms:
    location, double = await create_location(), await create_room_type("Doble")
    return Rooms(
        await create_room(location, double, "101"),
        await create_room(location, double, "102"),
        double,
    )
