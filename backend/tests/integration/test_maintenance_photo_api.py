"""TEC-12: GET /api/mantenimiento/reportes/{id}/foto, the private download of the photos of the failures."""

import io
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.application.maintenance import StoreMaintenancePhoto
from backend.domain.users import UserRole
from backend.infrastructure.images import PillowPhotoProcessor
from backend.infrastructure.storage import LocalFileStorage
from tests.integration.conftest import CreateRoom, CreateRoomType
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_room_board_api import add_maintenance_report
from tests.unit.photo_helpers import image_bytes

Factory = async_sessionmaker[AsyncSession]
NOT_FOUND = {
    "code": "not_found",
    "message": "No se encontró el recurso solicitado",
    "details": {"resource": "maintenance_report_photo"},
}


def photo_url(report_id: int) -> str:
    return f"/api/mantenimiento/reportes/{report_id}/foto"


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> LocalFileStorage:
    local_storage = LocalFileStorage(tmp_path / "photos")
    app.dependency_overrides[dependencies.get_file_storage] = lambda: local_storage
    return local_storage


async def create_report_with_photo(
    session_factory: Factory,
    storage: LocalFileStorage,
    hotel_id: int,
    room_id: int,
    reported_by: int,
    photo: bytes | None,
) -> tuple[int, str | None]:
    """A report of the hotel; with `photo` it goes through the real use case, as HU-28 will."""
    report_id = await add_maintenance_report(
        session_factory, hotel_id, room_id, reported_by, "Fuga en el baño"
    )
    path = None
    if photo is not None:
        path = await StoreMaintenancePhoto(PillowPhotoProcessor(), storage).execute(hotel_id, photo)
        async with session_factory() as session, session.begin():
            await session.execute(
                text("UPDATE maintenance_reports SET photo_path = :path WHERE id = :id"),
                {"path": path, "id": report_id},
            )
    return report_id, path


@pytest.fixture
async def rooms_of_both_hotels(
    two_hotels: TwoHotels,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
) -> dict[str, int]:
    rooms = {}
    for label, hotel in (("a", two_hotels.a), ("b", two_hotels.b)):
        room_type = await create_room_type("Doble", hotel=hotel.hotel_id)
        rooms[label] = await create_room(hotel.location_id, room_type, "101", hotel=hotel.hotel_id)
    return rooms


async def test_the_photo_of_the_own_hotel_is_downloaded_as_a_private_jpeg(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
):
    report_id, path = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.a.hotel_id,
        rooms_of_both_hotels["a"],
        two_hotels.a.manager.id,
        image_bytes("PNG", (3000, 2000), color=(10, 200, 10)),
    )

    response = await client.get(
        photo_url(report_id), headers=bearer_header(two_hotels.a.manager.token)
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content == await storage.read(path)
    assert path.startswith(f"hotels/{two_hotels.a.hotel_id}/maintenance/") and path.endswith(".jpg")
    downloaded = Image.open(io.BytesIO(response.content))
    assert (downloaded.format, downloaded.size) == ("JPEG", (1600, 1067))


@pytest.mark.parametrize("role", list(UserRole))
async def test_the_three_roles_of_the_hotel_can_see_the_photo(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
    role: UserRole,
):
    report_id, _ = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.a.hotel_id,
        rooms_of_both_hotels["a"],
        two_hotels.a.manager.id,
        image_bytes("JPEG"),
    )

    response = await client.get(
        photo_url(report_id), headers=bearer_header(two_hotels.a.users[role].token)
    )

    assert response.status_code == 200


async def test_the_report_of_another_hotel_is_not_found_even_if_its_file_exists(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
):
    report_of_b, _ = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.b.hotel_id,
        rooms_of_both_hotels["b"],
        two_hotels.b.manager.id,
        image_bytes("JPEG"),
    )

    for user in two_hotels.a.users.values():
        response = await client.get(photo_url(report_of_b), headers=bearer_header(user.token))
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    owner = await client.get(
        photo_url(report_of_b), headers=bearer_header(two_hotels.b.manager.token)
    )
    assert owner.status_code == 200


async def test_a_report_without_photo_is_not_found(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
):
    report_id, _ = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.a.hotel_id,
        rooms_of_both_hotels["a"],
        two_hotels.a.manager.id,
        None,
    )

    response = await client.get(
        photo_url(report_id), headers=bearer_header(two_hotels.a.manager.token)
    )

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


async def test_a_report_that_does_not_exist_is_not_found(
    client: httpx.AsyncClient, two_hotels: TwoHotels, storage: LocalFileStorage
):
    response = await client.get(
        photo_url(999_999), headers=bearer_header(two_hotels.a.manager.token)
    )

    assert response.status_code == 404


async def test_a_photo_missing_from_the_storage_is_not_found(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
):
    report_id, path = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.a.hotel_id,
        rooms_of_both_hotels["a"],
        two_hotels.a.manager.id,
        image_bytes("JPEG"),
    )
    await storage.delete(path)

    response = await client.get(
        photo_url(report_id), headers=bearer_header(two_hotels.a.manager.token)
    )

    assert response.status_code == 404


async def test_without_a_session_the_answer_is_401_and_the_photo_does_not_leave(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    rooms_of_both_hotels: dict[str, int],
    session_factory: Factory,
    storage: LocalFileStorage,
):
    report_id, _ = await create_report_with_photo(
        session_factory,
        storage,
        two_hotels.a.hotel_id,
        rooms_of_both_hotels["a"],
        two_hotels.a.manager.id,
        image_bytes("JPEG"),
    )

    response = await client.get(photo_url(report_id))

    assert response.status_code == 401
    assert response.headers["content-type"] != "image/jpeg"
    assert (
        await client.get(photo_url(report_id), headers={"Authorization": "Bearer nope"})
    ).status_code == 401
