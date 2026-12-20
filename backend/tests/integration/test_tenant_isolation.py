"""TEC-03: nothing of hotel B is visible or writable from hotel A (and the other way around)."""

import httpx
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.api import dependencies
from tests.integration.conftest import APP_DATABASE_URL
from tests.integration.tenancy import TwoHotels, bearer_header, leaked_identifiers
from tests.route_helpers import api_routes

# The event stream stays open until the token expires: its isolation has its own tests
# (test_realtime_channel.py).
EXCLUDED_ROUTE_PREFIXES = ("/api/health", "/api/docs", "/api/openapi", "/api/eventos")
NOT_FOUND_ENVELOPE = {
    "code": "not_found",
    "message": "No se encontró el recurso solicitado",
    "details": {"resource": "location"},
}


def _walkable_get_routes(app: FastAPI) -> list[str]:
    """GET routes under /api that need no path parameters."""
    return sorted(
        route.path
        for route in api_routes(app)
        if "GET" in route.methods
        and route.path.startswith("/api")
        and not route.path.startswith(EXCLUDED_ROUTE_PREFIXES)
        and "{" not in route.path
    )


def test_the_walker_finds_the_known_hotel_routes(app: FastAPI) -> None:
    routes = _walkable_get_routes(app)

    assert "/api/auth/me" in routes
    assert "/api/_test/locations" in routes


async def test_me_never_returns_data_of_the_other_hotel(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    for own, other in ((two_hotels.a, two_hotels.b), (two_hotels.b, two_hotels.a)):
        response = await client.get("/api/auth/me", headers=bearer_header(own.manager.token))

        assert response.status_code == 200
        assert response.json()["email"] == own.manager.email
        assert leaked_identifiers(response, other) == []


async def test_every_get_route_of_hotel_a_shows_nothing_of_hotel_b(
    app: FastAPI, client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    routes = _walkable_get_routes(app)
    assert routes

    for own, other in ((two_hotels.a, two_hotels.b), (two_hotels.b, two_hotels.a)):
        for user in own.users.values():
            for path in routes:
                response = await client.get(path, headers=bearer_header(user.token))

                assert response.status_code < 500, f"{path}: {response.text}"
                assert leaked_identifiers(response, other) == [], f"{path} as {user.role}"


async def test_listing_shows_only_the_locations_of_the_own_hotel(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.get(
        "/api/_test/locations", headers=bearer_header(two_hotels.a.manager.token)
    )

    assert response.json() == [{"id": two_hotels.a.location_id, "name": two_hotels.a.location_name}]


# --- Other hotel's records: 404, never 403 ---


async def test_reading_a_location_of_the_other_hotel_is_404_not_403(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.get(
        f"/api/_test/locations/{two_hotels.b.location_id}",
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 404
    assert response.json() == NOT_FOUND_ENVELOPE


async def test_a_location_of_the_other_hotel_looks_the_same_as_one_that_does_not_exist(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    headers = bearer_header(two_hotels.a.manager.token)

    hidden = await client.get(f"/api/_test/locations/{two_hotels.b.location_id}", headers=headers)
    missing = await client.get("/api/_test/locations/999999", headers=headers)

    assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())


async def test_reading_the_own_location_works(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.get(
        f"/api/_test/locations/{two_hotels.a.location_id}",
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 200
    assert response.json()["name"] == two_hotels.a.location_name


async def test_editing_a_location_of_the_other_hotel_is_404_and_leaves_it_unchanged(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await client.patch(
        f"/api/_test/locations/{two_hotels.b.location_id}",
        json={"name": "Hackeada"},
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 404
    assert response.json() == NOT_FOUND_ENVELOPE
    async with session_factory() as session:
        name = (
            await session.execute(
                text("SELECT name FROM locations WHERE id = :id"),
                {"id": two_hotels.b.location_id},
            )
        ).scalar_one()
    assert name == two_hotels.b.location_name


async def test_editing_the_own_location_works(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.patch(
        f"/api/_test/locations/{two_hotels.a.location_id}",
        json={"name": "Renombrada"},
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Renombrada"


async def test_creating_a_user_with_a_location_of_the_other_hotel_fails_without_leaking(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await client.post(
        "/api/_test/users",
        json={"email": "intruso@hotel-alfa.mx", "location_id": two_hotels.b.location_id},
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_error",
        "message": "Los datos enviados no son válidos",
        "details": {"location_id": ["El registro indicado no existe"]},
    }
    assert leaked_identifiers(response, two_hotels.b) == []
    async with session_factory() as session:
        created = (
            await session.execute(
                text("SELECT count(*) FROM users WHERE email = 'intruso@hotel-alfa.mx'")
            )
        ).scalar_one()
    assert created == 0


async def test_creating_a_user_with_an_own_location_works_and_belongs_to_the_own_hotel(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.post(
        "/api/_test/users",
        json={"email": "nuevo@hotel-alfa.mx", "location_id": two_hotels.a.location_id},
        headers=bearer_header(two_hotels.a.manager.token),
    )

    assert response.status_code == 201
    assert response.json()["location_id"] == two_hotels.a.location_id


async def test_creating_a_user_with_the_email_of_the_other_hotel_is_a_conflict(
    client: httpx.AsyncClient, two_hotels: TwoHotels
) -> None:
    response = await client.post(
        "/api/_test/users",
        json={"email": two_hotels.b.manager.email},
        headers=bearer_header(two_hotels.a.manager.token),
    )

    # The email is unique across hotels, so it is a conflict; the body reveals nothing about B.
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


# --- Pooled connections never keep the hotel of the previous request ---


async def _tenant_setting_and_pid(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[str | None, int]:
    """What the next user of the pooled connection finds, before any scope is set."""
    async with factory() as session, session.begin():
        row = (
            await session.execute(
                text(
                    "SELECT current_setting('app.hotel_id', true), pg_backend_pid(), "
                    "(SELECT count(*) FROM locations)"
                )
            )
        ).one()
    setting, pid, visible_locations = row
    assert visible_locations == 0, "an unscoped transaction must not see any hotel data"
    return setting, pid


async def test_a_pooled_connection_does_not_keep_the_hotel_of_the_previous_request(
    app: FastAPI, two_hotels: TwoHotels
) -> None:
    pooled_engine: AsyncEngine = create_async_engine(APP_DATABASE_URL, pool_size=1, max_overflow=0)
    pooled_factory = async_sessionmaker(pooled_engine, expire_on_commit=False)
    app.dependency_overrides[dependencies.get_session_factory] = lambda: pooled_factory
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as pooled_client:
            _, connection_pid = await _tenant_setting_and_pid(pooled_factory)

            for hotel in (two_hotels.a, two_hotels.b, two_hotels.a):
                response = await pooled_client.get(
                    "/api/_test/locations", headers=bearer_header(hotel.manager.token)
                )
                assert response.status_code == 200
                assert [row["id"] for row in response.json()] == [hotel.location_id]

                setting, pid = await _tenant_setting_and_pid(pooled_factory)
                assert pid == connection_pid, "the test must reuse the same pooled connection"
                assert setting in (None, "")

            unauthenticated = await pooled_client.get("/api/_test/locations")
            assert unauthenticated.status_code == 401
            setting, pid = await _tenant_setting_and_pid(pooled_factory)
            assert pid == connection_pid
            assert setting in (None, "")
    finally:
        await pooled_engine.dispose()
