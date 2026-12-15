"""Every error response uses the envelope `{"code", "message", "details"}`."""

import httpx
import pytest
from fastapi import FastAPI

from backend.api.main import create_app
from backend.domain.errors import EmailAlreadyRegisteredError


@pytest.fixture
def failing_app() -> FastAPI:
    application = create_app()

    @application.get("/api/_test/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    @application.get("/api/_test/conflict")
    async def conflict() -> None:
        raise EmailAlreadyRegisteredError

    return application


@pytest.fixture
async def failing_client(failing_app: FastAPI):
    transport = httpx.ASGITransport(app=failing_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


async def test_validation_errors_list_the_failing_fields_in_spanish(client: httpx.AsyncClient):
    response = await client.post("/api/auth/login", json={"password": 123})

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_error",
        "message": "Los datos enviados no son válidos",
        "details": {
            "email": ["Este campo es obligatorio"],
            "password": ["Debe ser un texto"],
        },
    }


async def test_an_unknown_route_is_a_404_envelope(client: httpx.AsyncClient):
    response = await client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "No se encontró el recurso solicitado",
        "details": None,
    }


async def test_a_wrong_method_is_a_405_envelope(client: httpx.AsyncClient):
    response = await client.get("/api/auth/login")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    assert set(response.json()) == {"code", "message", "details"}


async def test_a_missing_token_keeps_the_bearer_challenge(client: httpx.AsyncClient):
    response = await client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["code"] == "unauthenticated"


async def test_a_conflict_is_a_409_envelope(failing_client: httpx.AsyncClient):
    response = await failing_client.get("/api/_test/conflict")

    assert response.status_code == 409
    assert response.json() == {
        "code": "conflict",
        "message": "Ya existe un usuario con ese correo",
        "details": None,
    }


async def test_an_unexpected_error_is_a_generic_500_without_internal_details(
    failing_client: httpx.AsyncClient,
):
    response = await failing_client.get("/api/_test/boom")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_error",
        "message": "Ocurrió un error inesperado. Inténtalo de nuevo más tarde",
        "details": None,
    }
    assert "secret" not in response.text
