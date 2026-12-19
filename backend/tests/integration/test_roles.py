import httpx
import pytest

from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, bearer, login

FORBIDDEN = {
    "code": "forbidden",
    "message": "No tienes permiso para realizar esta acción",
    "details": None,
}
PROTECTED_ROUTES = ["/test-modules/reports", "/test-modules/configuration"]


@pytest.mark.parametrize("route", PROTECTED_ROUTES)
async def test_receptionist_is_forbidden_from_reports_and_configuration(
    client: httpx.AsyncClient, create_user: CreateUser, route: str
):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST)
    token = await login(client, "rosa@hotel.mx")

    response = await client.get(route, headers=bearer(token))

    assert response.status_code == 403
    assert response.json() == FORBIDDEN


@pytest.mark.parametrize("route", PROTECTED_ROUTES)
async def test_manager_can_access_reports_and_configuration(
    client: httpx.AsyncClient, create_user: CreateUser, route: str
):
    await create_user()
    token = await login(client)

    response = await client.get(route, headers=bearer(token))

    assert response.status_code == 200


@pytest.mark.parametrize("route", PROTECTED_ROUTES)
async def test_missing_session_returns_401_before_403(client: httpx.AsyncClient, route: str):
    response = await client.get(route)

    assert response.status_code == 401
    assert response.json() == {
        "code": "session_expired",
        "message": "Tu sesión expiró",
        "details": None,
    }


async def test_housekeeping_is_forbidden_from_reports(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    location_id = await create_location()
    await create_user(email="luz@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id)
    token = await login(client, "luz@hotel.mx")

    response = await client.get("/test-modules/reports", headers=bearer(token))

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("role", "home_module", "modules"),
    [
        (
            UserRole.RECEPTIONIST,
            "dashboard",
            [
                "dashboard",
                "reservations",
                "front_desk",
                "cash_register",
                "housekeeping",
                "locations",
                "room_types",
                "rooms",
                "seasons",
                "policies",
                "extra_charges",
            ],
        ),
        (UserRole.MANAGER, "dashboard", None),
    ],
)
async def test_me_returns_home_module_and_modules_by_role(
    client: httpx.AsyncClient, create_user: CreateUser, role, home_module, modules
):
    await create_user(email="usuario@hotel.mx", role=role)
    token = await login(client, "usuario@hotel.mx")

    response = await client.get("/api/auth/me", headers=bearer(token))

    body = response.json()
    assert response.status_code == 200
    assert body["role"] == role.value
    assert body["home_module"] == home_module
    if modules is not None:
        assert body["modules"] == modules
    else:
        assert "reports" in body["modules"] and "configuration" in body["modules"]


async def test_me_for_receptionist_has_no_reports_or_configuration(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST)
    token = await login(client, "rosa@hotel.mx")

    modules = (await client.get("/api/auth/me", headers=bearer(token))).json()["modules"]

    assert "reports" not in modules
    assert "configuration" not in modules
