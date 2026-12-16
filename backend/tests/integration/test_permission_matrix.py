"""Walks the endpoints and checks the permission matrix against the shared fixture (TEC-05)."""

import json

import httpx
import pytest
from fastapi import FastAPI

from backend.api.access_control import AccessGuard
from backend.domain.access import Module
from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, bearer, login
from tests.route_helpers import api_routes
from tests.unit.test_access_matrix import ROLE_ACCESS_FIXTURE, _guards

FORBIDDEN = {
    "code": "forbidden",
    "message": "No tienes permiso para realizar esta acción",
    "details": None,
}


def _module_routes(app: FastAPI) -> dict[Module, str]:
    """Every GET endpoint protected by a module (the test app has one per module)."""
    routes: dict[Module, str] = {}
    for route in api_routes(app):
        for guard in _guards(route.dependant):
            if (
                isinstance(guard, AccessGuard)
                and guard.module is not None
                and "GET" in route.methods
            ):
                routes[guard.module] = route.path
    return routes


def test_the_walk_covers_every_module(app: FastAPI):
    assert set(_module_routes(app)) == set(Module)


@pytest.mark.parametrize("role", list(UserRole))
async def test_every_endpoint_follows_the_matrix_for_each_role(
    app: FastAPI,
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
):
    allowed = json.loads(ROLE_ACCESS_FIXTURE.read_text(encoding="utf-8"))["hotel"][role.value]
    location_id = await create_location()
    await create_user(email="usuario@hotel.mx", role=role, location_id=location_id)
    token = await login(client, "usuario@hotel.mx")

    for module, path in _module_routes(app).items():
        response = await client.get(path, headers=bearer(token))

        if module.value in allowed:
            assert response.status_code == 200, f"{role} should open {path}"
        else:
            assert response.status_code == 403, f"{role} should not open {path}"
            assert response.json() == FORBIDDEN


async def test_every_protected_endpoint_returns_401_without_a_session(
    app: FastAPI, client: httpx.AsyncClient
):
    for path in _module_routes(app).values():
        response = await client.get(path)

        assert response.status_code == 401
        assert response.json()["code"] == "session_expired"


@pytest.mark.parametrize("role", list(UserRole))
async def test_authenticated_only_endpoints_are_open_to_every_role(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation, role
):
    location_id = await create_location()
    await create_user(email="usuario@hotel.mx", role=role, location_id=location_id)
    token = await login(client, "usuario@hotel.mx")

    response = await client.get("/api/auth/me", headers=bearer(token))

    assert response.status_code == 200
