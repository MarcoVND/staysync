from backend.application.shared.require_found import require_found
from backend.domain.errors import (
    InvalidStorageKeyError,
    ResourceNotFoundError,
    StoredFileNotFoundError,
)
from backend.domain.maintenance import maintenance_photo_prefix
from backend.domain.ports import FileStorage, MaintenanceReportReader


class GetMaintenancePhoto:
    """The JPEG of a maintenance report of the hotel of the session.

    404 (`ResourceNotFoundError`) when the report does not exist, belongs to another hotel (row-level
    security hides it, so it looks the same), has no photo, or its file is gone from the storage.
    """

    def __init__(self, reports: MaintenanceReportReader, storage: FileStorage) -> None:
        self._reports = reports
        self._storage = storage

    async def execute(self, report_id: int, hotel_id: int) -> bytes:
        path = require_found(
            "maintenance_report_photo", await self._reports.find_photo_path(report_id)
        )
        # Second barrier after row-level security: a path outside the hotel's folder is never read.
        if not path.startswith(maintenance_photo_prefix(hotel_id)):
            raise ResourceNotFoundError("maintenance_report_photo")
        try:
            return await self._storage.read(path)
        except StoredFileNotFoundError, InvalidStorageKeyError:
            raise ResourceNotFoundError("maintenance_report_photo") from None
