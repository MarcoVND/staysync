from abc import ABC, abstractmethod


class FileStorage(ABC):
    """Private file store addressed by key (`hotels/{hotel_id}/maintenance/{uuid}.jpg`).

    Nothing is public: files only leave through an endpoint that authenticates the user. Every method
    raises InvalidStorageKeyError for a key that is not a safe relative path (see `validate_storage_key`).
    """

    @abstractmethod
    async def save(self, key: str, content: bytes, content_type: str) -> None:
        """Write the bytes under the key, replacing what was there."""

    @abstractmethod
    async def read(self, key: str) -> bytes:
        """The bytes under the key; raises StoredFileNotFoundError if there is none."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Remove the file. Deleting a key that does not exist is not an error."""


class PhotoProcessor(ABC):
    """Turns an uploaded photo into the JPEG that is stored."""

    @abstractmethod
    async def to_jpeg(self, content: bytes) -> bytes:
        """Validate the real type of the bytes and return a clean JPEG.

        Raises FieldValidationError («photo», message in Spanish) if the file is too heavy, is not a JPEG,
        PNG or HEIC, or cannot be read.
        """
