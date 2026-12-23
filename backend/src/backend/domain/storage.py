"""Rules of the keys of the file storage, shared by every backend (local disk and S3)."""

from backend.domain.errors import InvalidStorageKeyError

MAX_STORAGE_KEY_LENGTH = 255  # the size of `maintenance_reports.photo_path`


def validate_storage_key(key: str) -> str:
    """Return the key if it is a relative path of plain segments, or raise InvalidStorageKeyError.

    The key is always built by the application, never taken from a request, but every backend checks it
    anyway: an absolute path, a backslash, a NUL byte or a `.`/`..`/empty segment is rejected, so a bad
    key can never reach outside the storage root.
    """
    if not key or len(key) > MAX_STORAGE_KEY_LENGTH or "\x00" in key or "\\" in key:
        raise InvalidStorageKeyError(key)
    if key.startswith("/"):
        raise InvalidStorageKeyError(key)
    if any(segment in {"", ".", ".."} for segment in key.split("/")):
        raise InvalidStorageKeyError(key)
    return key
