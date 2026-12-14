import os
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.domain.access import Module
from backend.domain.users import UserRole
from tests.unit.fakes import FakeClock

DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://staysync:staysync@localhost:5432/staysync_test"
TEST_DATABASE_URL = os.environ.get("STAYSYNC_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)

# Tables are truncated between tests: refuse to run against anything that is not a test database.
if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    raise RuntimeError(
        "Integration tests truncate every table. STAYSYNC_DATABASE_URL must point to a "
        "database whose name ends in '_test'."
    )

# The CLI commands and the app settings read the database from the environment.
os.environ["STAYSYNC_DATABASE_URL"] = TEST_DATABASE_URL

from backend.api import dependencies  # noqa: E402
from backend.api.main import create_app  # noqa: E402
from backend.infrastructure.config import get_settings  # noqa: E402
from backend.infrastructure.database.migrator import upgrade_to_head  # noqa: E402
from backend.infrastructure.security import PwdlibPasswordHasher  # noqa: E402

get_settings.cache_clear()

PASSWORD = "Secreta123"
CreateUser = Callable[..., Awaitable[int]]


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Apply the migrations once per run, using the same code path as `staysync-migrate`.

    This fixture is synchronous on purpose: Alembic's async env runs its own event loop,
    which cannot be started inside a running one.
    """
    upgrade_to_head(TEST_DATABASE_URL)


@pytest.fixture
async def engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with test_engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE user_sessions, users, locations RESTART IDENTITY CASCADE")
        )
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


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
def app(session_factory: async_sessionmaker[AsyncSession], clock: FakeClock) -> FastAPI:
    application = create_app()
    application.include_router(build_protected_test_router())
    application.dependency_overrides[dependencies.get_session_factory] = lambda: session_factory
    application.dependency_overrides[dependencies.get_clock] = lambda: clock
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
def create_user(session_factory: async_sessionmaker[AsyncSession]) -> CreateUser:
    password_hasher = PwdlibPasswordHasher()

    async def _create_user(
        email: str = "ana@hotel.mx",
        password: str | None = PASSWORD,
        role: UserRole = UserRole.MANAGER,
        full_name: str = "Ana López",
        is_active: bool = True,
        location_id: int | None = None,
    ) -> int:
        async with session_factory() as session, session.begin():
            result = await session.execute(
                text(
                    "INSERT INTO users (full_name, email, password_hash, role, location_id, is_active) "
                    "VALUES (:full_name, :email, :password_hash, CAST(:role AS user_role), "
                    ":location_id, :is_active) RETURNING id"
                ),
                {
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


async def login(client: httpx.AsyncClient, email: str = "ana@hotel.mx", password: str = PASSWORD) -> str:
    response = await client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
