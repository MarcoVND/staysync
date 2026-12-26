import logging
from collections.abc import Callable
from uuid import UUID, uuid4

from backend.domain.maintenance import MAINTENANCE_PHOTO_CONTENT_TYPE, maintenance_photo_key
from backend.domain.ports import FileStorage, PhotoProcessor

logger = logging.getLogger(__name__)


class StoreMaintenancePhoto:
    """Processes and stores the photo of a maintenance report; returns the `photo_path` to save with it.

    The file and the database cannot share a transaction: the photo is stored BEFORE inserting the report (an
    invalid one fails before anything is written) and `discard` deletes it if the transaction does not end
    well. `StagedMaintenancePhotos` does both for a request.
    """

    def __init__(
        self,
        processor: PhotoProcessor,
        storage: FileStorage,
        new_photo_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._processor = processor
        self._storage = storage
        self._new_photo_id = new_photo_id

    async def execute(self, hotel_id: int, content: bytes) -> str:
        """FieldValidationError (field `photo`, Spanish message) if the file is not an acceptable photo."""
        jpeg = await self._processor.to_jpeg(content)
        path = maintenance_photo_key(hotel_id, self._new_photo_id())
        await self._storage.save(path, jpeg, MAINTENANCE_PHOTO_CONTENT_TYPE)
        return path

    async def discard(self, path: str) -> None:
        """Compensation for a failed transaction: delete the stored file; a failure is logged, not raised."""
        try:
            await self._storage.delete(path)
        except Exception:
            logger.exception("Could not delete the orphan maintenance photo %s", path)
