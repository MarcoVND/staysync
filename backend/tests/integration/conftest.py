import os
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime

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

# The CLI commands and the app settings read the databases from the environment.
os.environ["STAYSYNC_DATABASE_URL"] = APP_DATABASE_URL
os.environ["STAYSYNC_PLATFORM_DATABASE_URL"] = PLATFORM_DATABASE_URL
os.environ["STAYSYNC_MIGRATIONS_DATABASE_URL"] = OWNER_DATABASE_URL
os.environ["STAYSYNC_APP_DB_PASSWORD"] = APP_PASSWORD
os.environ["STAYSYNC_PLATFORM_DB_PASSWORD"] = PLATFORM_PASSWORD

from backend.api import dependencies  # noqa: E402
from backend.api.main import create_app  # noqa: E402
from backend.infrastructure.config import get_settings  # noqa: E402
from backend.infrastructure.database.migrator import set_role_passwords, upgrade_to_head  # noqa: E402
from backend.infrastructure.security import PwdlibPasswordHasher  # noqa: E402

get_settings.cache_clear()

PASSWORD = "Secreta123"
CreateUser = Callable[..., Awaitable[int]]
CreateLocation = Callable[..., Awaitable[int]]
CreateHotel = Callable[..., Awaitable[int]]
TEST_HOTEL_SLUG = "hotel-test"


def prepare_database() -> None:
    """Migrate with the owner role and give the app roles their passwords (as `staysync-migrate` does)."""
    upgrade_to_head(OWNER_DATABASE_URL)
    set_role_passwords(
        OWNER_DATABASE_URL, app_password=APP_PASSWORD, platform_password=PLATFORM_PASSWORD
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Apply the migrations once per run, using the same code path as `staysync-migrate`.

    This fixture is synchronous on purpose: Alembic's async env runs its own event loop,
    which cannot be started inside a running one.
    """
    prepare_database()


@pytest.fixture
async def engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    """OWNER engine: bypasses row-level security. For test setup, truncation and assertions only."""
    owner_engine = create_async_engine(OWNER_DATABASE_URL, poolclass=NullPool)
    async with owner_engine.begin() as connection:
        await connection.execute(text("TRUNCATE hotels, platform_users RESTART IDENTITY CASCADE"))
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
    """Stand-in for the future reports and configuration modules."""
    router = APIRouter(prefix="/test-modules")

    @router.get("/reports", dependencies=[Depends(dependencies.require_module(Module.REPORTS))])
    async def reports() -> dict[str, str]:
        return {"module": "reports"}

    @router.get(
        "/configuration", dependencies=[Depends(dependencies.require_module(Module.CONFIGURATION))]
    )
    async def configuration() -> dict[str, str]:
        return {"module": "configuration"}

    return router


@pytest.fixture
def app(app_session_factory: async_sessionmaker[AsyncSession], clock: FakeClock) -> FastAPI:
    application = create_app()
    application.include_router(build_protected_test_router())
    application.dependency_overrides[dependencies.get_session_factory] = lambda: app_session_factory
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


async def login(
    client: httpx.AsyncClient, email: str = "ana@hotel.mx", password: str = PASSWORD
) -> str:
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
