from pathlib import Path

import boto3
from botocore.config import Config

from backend.domain.ports import FileStorage
from backend.infrastructure.config import Settings
from backend.infrastructure.storage.local_file_storage import LocalFileStorage
from backend.infrastructure.storage.s3_file_storage import S3FileStorage

S3_CONNECT_TIMEOUT_SECONDS = 5
S3_READ_TIMEOUT_SECONDS = 30


def build_file_storage(settings: Settings) -> FileStorage:
    """The storage chosen by `STAYSYNC_STORAGE_BACKEND`; MissingSettingError if its variables are missing."""
    if settings.storage_backend == "s3":
        return _build_s3_storage(settings)
    return LocalFileStorage(Path(settings.require_storage_local_path()))


def _build_s3_storage(settings: Settings) -> S3FileStorage:
    bucket = settings.require_s3_bucket()
    endpoint_url = settings.s3_endpoint_url or None  # an empty variable means «none»
    client = boto3.client(
        "s3",
        region_name=settings.s3_region or None,
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.s3_access_key_id or None,
        aws_secret_access_key=(
            settings.s3_secret_access_key.get_secret_value()
            if settings.s3_secret_access_key and settings.s3_secret_access_key.get_secret_value()
            else None
        ),
        config=Config(
            signature_version="s3v4",
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=S3_CONNECT_TIMEOUT_SECONDS,
            read_timeout=S3_READ_TIMEOUT_SECONDS,
            # S3 compatible servers (MinIO) usually have no wildcard DNS for the bucket.
            s3={"addressing_style": "path" if endpoint_url else "auto"},
        ),
    )
    return S3FileStorage(client, bucket)
