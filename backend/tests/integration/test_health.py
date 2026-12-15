import httpx

from backend.infrastructure.version import get_application_version


async def test_health_reports_ok_against_the_real_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": get_application_version(),
        "database": "ok",
    }
