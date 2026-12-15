from datetime import timedelta
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingSettingError(RuntimeError):
    """A setting required by the running command is not configured."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STAYSYNC_", env_file=".env", extra="ignore")

    # Connection of the hotels API: role `staysync_app` (RLS applies, no access to platform_* tables).
    database_url: str
    # Connection of the StaySync admin panel and its commands: role `staysync_platform`.
    platform_database_url: str | None = None
    # Owner of the schema. Only migrations and development seeding use it; the API never does.
    migrations_database_url: str | None = None
    # Passwords given to the two login roles by `staysync-migrate` (the migration has none).
    app_db_password: SecretStr | None = None
    platform_db_password: SecretStr | None = None
    session_idle_timeout_minutes: int = 30
    session_max_lifetime_hours: int = 12

    # Placeholders for later stories; all optional so the API starts without them.
    # Token signing secrets (hotel panel, StaySync panel, support access).
    hotel_token_secret: SecretStr | None = None
    platform_token_secret: SecretStr | None = None
    support_token_secret: SecretStr | None = None
    # Transactional email (Resend).
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    # Web push (VAPID).
    vapid_public_key: str | None = None
    vapid_private_key: SecretStr | None = None
    vapid_subject: str | None = None
    # File storage.
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str | None = None
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    # Public URL of the web app (links in emails).
    public_app_url: str | None = None

    @property
    def session_idle_timeout(self) -> timedelta:
        return timedelta(minutes=self.session_idle_timeout_minutes)

    @property
    def session_max_lifetime(self) -> timedelta:
        return timedelta(hours=self.session_max_lifetime_hours)

    def require_platform_database_url(self) -> str:
        if self.platform_database_url is None:
            raise MissingSettingError("Falta configurar STAYSYNC_PLATFORM_DATABASE_URL.")
        return self.platform_database_url

    def require_migrations_database_url(self) -> str:
        if self.migrations_database_url is None:
            raise MissingSettingError("Falta configurar STAYSYNC_MIGRATIONS_DATABASE_URL.")
        return self.migrations_database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
