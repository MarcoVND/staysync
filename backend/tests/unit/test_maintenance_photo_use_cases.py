import re
from uuid import UUID

import pytest

from backend.application.maintenance import GetMaintenancePhoto, StoreMaintenancePhoto
from backend.domain.errors import (
    FieldValidationError,
    ResourceNotFoundError,
    StoredFileNotFoundError,
)
from backend.domain.ports import FileStorage, MaintenanceReportReader, PhotoProcessor
from backend.infrastructure.storage import LocalFileStorage

PHOTO_ID = UUID("12345678-1234-5678-1234-567812345678")


class FakeProcessor(PhotoProcessor):
    def __init__(self) -> None:
        self.rejects = False

    async def to_jpeg(self, content: bytes) -> bytes:
        if self.rejects:
            raise FieldValidationError("photo", "Solo se aceptan fotos JPEG, PNG o HEIC")
        return b"JPEG:" + content


class FakeReports(MaintenanceReportReader):
    def __init__(self, paths: dict[int, str | None]) -> None:
        self._paths = paths

    async def has_open_blocking_report(self, room_id: int) -> bool:
        return False

    async def find_photo_path(self, report_id: int) -> str | None:
        return self._paths.get(report_id)


class BrokenStorage(FileStorage):
    async def save(self, key: str, content: bytes, content_type: str) -> None:
        raise OSError("disk full")

    async def read(self, key: str) -> bytes:
        raise OSError

    async def delete(self, key: str) -> None:
        raise OSError("disk gone")


@pytest.fixture
def storage(tmp_path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path)


async def test_the_photo_is_processed_and_stored_under_the_hotel_folder(storage, tmp_path):
    use_case = StoreMaintenancePhoto(FakeProcessor(), storage, lambda: PHOTO_ID)

    path = await use_case.execute(7, b"raw")

    assert path == f"hotels/7/maintenance/{PHOTO_ID}.jpg"
    assert await storage.read(path) == b"JPEG:raw"


async def test_every_photo_gets_a_new_uuid_in_the_expected_format(storage):
    use_case = StoreMaintenancePhoto(FakeProcessor(), storage)

    first = await use_case.execute(3, b"a")
    second = await use_case.execute(3, b"a")

    pattern = (
        r"hotels/3/maintenance/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg"
    )
    assert re.fullmatch(pattern, first) and re.fullmatch(pattern, second)
    assert first != second
    assert len(first) <= 255  # fits `photo_path varchar(255)`


async def test_an_invalid_photo_stores_nothing(storage, tmp_path):
    processor = FakeProcessor()
    processor.rejects = True

    with pytest.raises(FieldValidationError):
        await StoreMaintenancePhoto(processor, storage).execute(7, b"raw")

    assert list(tmp_path.iterdir()) == []


async def test_discard_deletes_the_stored_file(storage):
    use_case = StoreMaintenancePhoto(FakeProcessor(), storage)
    path = await use_case.execute(7, b"raw")

    await use_case.discard(path)

    with pytest.raises(StoredFileNotFoundError):
        await storage.read(path)


async def test_discard_never_raises_even_if_the_storage_fails(caplog):
    await StoreMaintenancePhoto(FakeProcessor(), BrokenStorage()).discard(
        "hotels/7/maintenance/x.jpg"
    )

    assert "orphan maintenance photo" in caplog.text


async def test_the_photo_of_a_report_is_returned(storage):
    path = "hotels/7/maintenance/a.jpg"
    await storage.save(path, b"bytes", "image/jpeg")

    assert await GetMaintenancePhoto(FakeReports({1: path}), storage).execute(1, 7) == b"bytes"


@pytest.mark.parametrize("paths", [{}, {1: None}], ids=["no report", "no photo"])
async def test_a_missing_report_or_photo_is_not_found(storage, paths):
    with pytest.raises(ResourceNotFoundError):
        await GetMaintenancePhoto(FakeReports(paths), storage).execute(1, 7)


async def test_a_photo_path_of_another_hotel_is_never_read(storage):
    other_hotel_path = "hotels/8/maintenance/a.jpg"
    await storage.save(other_hotel_path, b"secret", "image/jpeg")

    with pytest.raises(ResourceNotFoundError):
        await GetMaintenancePhoto(FakeReports({1: other_hotel_path}), storage).execute(1, 7)


async def test_a_path_that_tries_to_leave_the_hotel_folder_is_not_found(storage):
    with pytest.raises(ResourceNotFoundError):
        await GetMaintenancePhoto(
            FakeReports({1: "hotels/7/maintenance/../../8/a.jpg"}), storage
        ).execute(1, 7)


async def test_a_file_missing_from_the_storage_is_not_found(storage):
    with pytest.raises(ResourceNotFoundError):
        await GetMaintenancePhoto(
            FakeReports({1: "hotels/7/maintenance/gone.jpg"}), storage
        ).execute(1, 7)
