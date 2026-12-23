from typing import Any

from anyio import to_thread
from botocore.exceptions import ClientError

from backend.domain.errors import StoredFileNotFoundError
from backend.domain.ports import FileStorage
from backend.domain.storage import validate_storage_key

MISSING_OBJECT_CODES = {"NoSuchKey", "404", "NotFound"}


class S3FileStorage(FileStorage):
    """Private objects in an S3 bucket (AWS or compatible: MinIO, R2, ...).

    The client is boto3's, which is blocking and thread safe, so each call runs in a worker thread
    (`anyio.to_thread`) instead of adding aioboto3: photos are small and few, and it keeps one S3 library.
    No ACL is ever sent: the bucket must keep «Block all public access» on and the objects stay private.
    """

    def __init__(self, client: Any, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    async def save(self, key: str, content: bytes, content_type: str) -> None:
        await to_thread.run_sync(self._put, validate_storage_key(key), content, content_type)

    async def read(self, key: str) -> bytes:
        return await to_thread.run_sync(self._get, validate_storage_key(key))

    async def delete(self, key: str) -> None:
        await to_thread.run_sync(self._remove, validate_storage_key(key))

    def _put(self, key: str, content: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket, Key=key, Body=content, ContentType=content_type
        )

    def _get(self, key: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
            body: bytes = response["Body"].read()
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in MISSING_OBJECT_CODES:
                raise StoredFileNotFoundError(key) from None
            raise
        return body

    def _remove(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)
