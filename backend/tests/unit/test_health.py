from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from backend.api import dependencies
from backend.api.main import create_app
from backend.application.health import CheckHealth, DatabaseStatus, HealthStatus
from backend.domain.ports import DatabaseHealthCheck
from backend.infrastructure.version import get_application_version


class FakeDatabaseHealthCheck(DatabaseHealthCheck):
    def __init__(self, available: bool) -> None:
        self._available = available

    async def is_available(self) -> bool:
        return self._available


async def test_health_is_ok_when_the_database_answers() -> None:
    report = await CheckHealth(FakeDatabaseHealthCheck(True), "1.2.3").execute()

    assert report.status is HealthStatus.OK
    assert report.database is DatabaseStatus.OK
    assert report.version == "1.2.3"


async def test_health_is_degraded_when_the_database_fails() -> None:
    report = await CheckHealth(FakeDatabaseHealthCheck(False), "1.2.3").execute()

    assert report.status is HealthStatus.DEGRADED
    assert report.database is DatabaseStatus.ERROR


def build_client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def app_client() -> AsyncIterator[tuple[FastAPI, httpx.AsyncClient]]:
    app = create_app()
    async with build_client(app) as client:
        yield app, client


async def test_health_endpoint_returns_200_with_version(
    app_client: tuple[FastAPI, httpx.AsyncClient],
) -> None:
    app, client = app_client
    app.dependency_overrides[dependencies.get_database_health_check] = lambda: (
        FakeDatabaseHealthCheck(True)
    )

    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": get_application_version(),
        "database": "ok",
    }


async def test_health_endpoint_returns_503_when_the_database_fails(
    app_client: tuple[FastAPI, httpx.AsyncClient],
) -> None:
    app, client = app_client
    app.dependency_overrides[dependencies.get_database_health_check] = lambda: (
        FakeDatabaseHealthCheck(False)
    )

    response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "version": get_application_version(),
        "database": "error",
    }


async def test_openapi_schema_and_docs_are_served_under_api(
    app_client: tuple[FastAPI, httpx.AsyncClient],
) -> None:
    _, client = app_client

    schema_response = await client.get("/api/openapi.json")
    docs_response = await client.get("/api/docs")

    assert schema_response.status_code == 200
    schema = schema_response.json()
    assert schema["info"]["title"] == "StaySync API"
    assert schema["info"]["version"] == get_application_version()
    assert "/api/health" in schema["paths"]
    assert "/api/auth/login" in schema["paths"]
    assert docs_response.status_code == 200


async def test_routes_outside_api_prefix_are_not_served(
    app_client: tuple[FastAPI, httpx.AsyncClient],
) -> None:
    _, client = app_client

    assert (await client.get("/health")).status_code == 404
    assert (await client.get("/docs")).status_code == 404
