import os
import tempfile
from pathlib import Path

from anyio import to_thread

from backend.domain.errors import InvalidStorageKeyError, StoredFileNotFoundError
from backend.domain.ports import FileStorage
from backend.domain.storage import validate_storage_key


class LocalFileStorage(FileStorage):
    """Files in a folder of the server; in Docker it is a named volume mounted at that folder.

    Blocking disk calls run in a worker thread so they never stall the event loop.
    """

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _path_of(self, key: str) -> Path:
        """The file of the key, always inside the root (symbolic links are resolved before checking)."""
        path = (self._root / validate_storage_key(key)).resolve()
        if not path.is_relative_to(self._root):
            raise InvalidStorageKeyError(key)
        return path

    async def save(self, key: str, content: bytes, content_type: str) -> None:
        await to_thread.run_sync(self._write, self._path_of(key), content)

    async def read(self, key: str) -> bytes:
        return await to_thread.run_sync(self._load, self._path_of(key))

    async def delete(self, key: str) -> None:
        await to_thread.run_sync(self._path_of(key).unlink, True)

    @staticmethod
    def _write(path: Path, content: bytes) -> None:
        """Write to a temporary file and rename it, so a reader never sees half a photo."""
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(descriptor, "wb") as temporary_file:
                temporary_file.write(content)
            os.replace(temporary_name, path)
        except BaseException:
            Path(temporary_name).unlink(missing_ok=True)
            raise

    @staticmethod
    def _load(path: Path) -> bytes:
        try:
            return path.read_bytes()
        except FileNotFoundError, IsADirectoryError, NotADirectoryError:
            raise StoredFileNotFoundError(str(path.name)) from None
