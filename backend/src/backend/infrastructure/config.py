from datetime import timedelta
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.domain.sessions import SessionPolicy
from backend.infrastructure.security.jwt_token_service import TokenSecrets

MIN_TOKEN_SECRET_LENGTH = 32  # 256 bits: the minimum for HS256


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

    # Sessions. Idle: no request for this long closes the session. Max lifetime: absolute limit.
    hotel_session_idle_timeout_minutes: int = 480
    platform_session_idle_timeout_minutes: int = 30
    hotel_session_max_lifetime_hours: int = 12
    platform_session_max_lifetime_hours: int = 12
    access_token_lifetime_minutes: int = 15
    # The refresh token cookie is only sent over HTTPS unless this is false (local development).
    cookie_secure: bool = True
    # Failed logins allowed per (email, IP) in the window; then 429.
    login_max_attempts: int = 5
    login_attempt_window_minutes: int = 15

    # Token signing secrets, one per kind of token (hotels app, StaySync panel, support access).
    # Required by the API; see `require_token_secrets`.
    hotel_token_secret: SecretStr | None = None
    platform_token_secret: SecretStr | None = None
    support_token_secret: SecretStr | None = None

    # Placeholders for later stories; all optional so the API starts without them.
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
    def hotel_session_policy(self) -> SessionPolicy:
        return SessionPolicy(
            idle_timeout=timedelta(minutes=self.hotel_session_idle_timeout_minutes),
            max_lifetime=timedelta(hours=self.hotel_session_max_lifetime_hours),
            access_token_lifetime=timedelta(minutes=self.access_token_lifetime_minutes),
        )

    @property
    def platform_session_policy(self) -> SessionPolicy:
        return SessionPolicy(
            idle_timeout=timedelta(minutes=self.platform_session_idle_timeout_minutes),
            max_lifetime=timedelta(hours=self.platform_session_max_lifetime_hours),
            access_token_lifetime=timedelta(minutes=self.access_token_lifetime_minutes),
        )

    @property
    def login_attempt_window(self) -> timedelta:
        return timedelta(minutes=self.login_attempt_window_minutes)

    def require_token_secrets(self) -> TokenSecrets:
        """The three signing keys: all set, long enough and different from each other."""
        configured = {
            "STAYSYNC_HOTEL_TOKEN_SECRET": self.hotel_token_secret,
            "STAYSYNC_PLATFORM_TOKEN_SECRET": self.platform_token_secret,
            "STAYSYNC_SUPPORT_TOKEN_SECRET": self.support_token_secret,
        }
        values: dict[str, str] = {}
        for name, secret in configured.items():
            if secret is None:
                raise MissingSettingError(f"Falta configurar {name}.")
            if len(secret.get_secret_value()) < MIN_TOKEN_SECRET_LENGTH:
                raise MissingSettingError(
                    f"{name} debe tener al menos {MIN_TOKEN_SECRET_LENGTH} caracteres."
                )
            values[name] = secret.get_secret_value()
        if len(set(values.values())) != len(values):
            raise MissingSettingError("Los tres secretos de tokens deben ser distintos.")
        return TokenSecrets(
            hotel=values["STAYSYNC_HOTEL_TOKEN_SECRET"],
            platform=values["STAYSYNC_PLATFORM_TOKEN_SECRET"],
            support=values["STAYSYNC_SUPPORT_TOKEN_SECRET"],
        )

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
