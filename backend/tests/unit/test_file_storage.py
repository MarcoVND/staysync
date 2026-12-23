import boto3
import pytest
from moto import mock_aws

from backend.domain.errors import InvalidStorageKeyError, StoredFileNotFoundError
from backend.domain.ports import FileStorage
from backend.infrastructure.config import Settings
from backend.infrastructure.storage import LocalFileStorage, S3FileStorage, build_file_storage

KEY = "hotels/7/maintenance/abc.jpg"
BAD_KEYS = [
    "",
    "../secret.txt",
    "hotels/../../secret.txt",
    "hotels/7/../../../secret.txt",
    "/etc/passwd",
    "hotels//7.jpg",
    "hotels/./7.jpg",
    "hotels\\7.jpg",
    "hotels/7/\x00.jpg",
    "a/" * 200 + "x.jpg",
]


@pytest.fixture(params=["local", "s3"])
def storage(request: pytest.FixtureRequest, tmp_path):
    if request.param == "local":
        yield LocalFileStorage(tmp_path / "root")
        return
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="photos")
        yield S3FileStorage(client, "photos")


async def test_it_saves_reads_and_deletes_a_file(storage: FileStorage):
    await storage.save(KEY, b"jpeg bytes", "image/jpeg")
    assert await storage.read(KEY) == b"jpeg bytes"

    await storage.delete(KEY)

    with pytest.raises(StoredFileNotFoundError):
        await storage.read(KEY)


async def test_saving_again_replaces_the_file(storage: FileStorage):
    await storage.save(KEY, b"first", "image/jpeg")
    await storage.save(KEY, b"second", "image/jpeg")

    assert await storage.read(KEY) == b"second"


async def test_reading_a_missing_file_fails(storage: FileStorage):
    with pytest.raises(StoredFileNotFoundError):
        await storage.read("hotels/7/maintenance/missing.jpg")


async def test_deleting_a_missing_file_is_not_an_error(storage: FileStorage):
    await storage.delete("hotels/7/maintenance/missing.jpg")


@pytest.mark.parametrize("key", BAD_KEYS)
async def test_an_unsafe_key_is_rejected_by_every_operation(storage: FileStorage, key: str):
    with pytest.raises(InvalidStorageKeyError):
        await storage.save(key, b"x", "image/jpeg")
    with pytest.raises(InvalidStorageKeyError):
        await storage.read(key)
    with pytest.raises(InvalidStorageKeyError):
        await storage.delete(key)


async def test_nothing_is_written_outside_the_root_by_a_traversal_attempt(tmp_path):
    storage = LocalFileStorage(tmp_path / "root")

    with pytest.raises(InvalidStorageKeyError):
        await storage.save("../outside.jpg", b"x", "image/jpeg")

    assert not (tmp_path / "outside.jpg").exists()


async def test_a_symbolic_link_that_leaves_the_root_is_rejected(tmp_path):
    root = tmp_path / "root"
    (root / "hotels").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.jpg").write_bytes(b"secret")
    (root / "hotels" / "link").symlink_to(outside)
    storage = LocalFileStorage(root)

    with pytest.raises(InvalidStorageKeyError):
        await storage.read("hotels/link/secret.jpg")


async def test_the_local_storage_leaves_no_temporary_files(tmp_path):
    storage = LocalFileStorage(tmp_path)

    await storage.save(KEY, b"x", "image/jpeg")

    assert [path.name for path in (tmp_path / "hotels/7/maintenance").iterdir()] == ["abc.jpg"]


async def test_reading_a_folder_is_a_missing_file(tmp_path):
    storage = LocalFileStorage(tmp_path)
    await storage.save(KEY, b"x", "image/jpeg")

    with pytest.raises(StoredFileNotFoundError):
        await storage.read("hotels/7")


async def test_s3_objects_are_private_and_typed_as_jpeg():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="photos")

        await S3FileStorage(client, "photos").save(KEY, b"x", "image/jpeg")

        assert client.head_object(Bucket="photos", Key=KEY)["ContentType"] == "image/jpeg"
        grants = client.get_object_acl(Bucket="photos", Key=KEY)["Grants"]
        assert [grant["Grantee"].get("URI") for grant in grants] == [None]  # only the owner


def settings(**values: object) -> Settings:
    return Settings(database_url="postgresql+asyncpg://x", _env_file=None, **values)  # type: ignore[call-arg, arg-type]


def test_the_factory_builds_the_local_storage(tmp_path):
    built = build_file_storage(settings(storage_backend="local", storage_local_path=str(tmp_path)))

    assert isinstance(built, LocalFileStorage)


@mock_aws
def test_the_factory_builds_the_s3_storage():
    built = build_file_storage(
        settings(
            storage_backend="s3",
            s3_bucket="photos",
            s3_region="us-east-1",
            s3_endpoint_url="",
            s3_access_key_id="key",
            s3_secret_access_key="secret",
        )
    )

    assert isinstance(built, S3FileStorage)


def test_the_factory_requires_the_settings_of_the_chosen_backend():
    from backend.infrastructure.config import MissingSettingError

    with pytest.raises(MissingSettingError, match="STAYSYNC_STORAGE_LOCAL_PATH"):
        build_file_storage(settings(storage_backend="local", storage_local_path=" "))
    with pytest.raises(MissingSettingError, match="STAYSYNC_S3_BUCKET"):
        build_file_storage(settings(storage_backend="s3"))
