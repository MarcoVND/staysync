from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.domain.emails import RetryPolicy
from backend.domain.sessions import SessionPolicy
from backend.infrastructure.security.jwt_token_service import TokenSecrets

MIN_TOKEN_SECRET_LENGTH = 32  # 256 bits: the minimum for HS256
DEVELOPMENT_EMAIL_FROM = "noreply@staysync.local"  # only for the console sender


class MissingSettingError(RuntimeError):
    """A setting required by the running command is not configured."""


@dataclass(frozen=True, slots=True)
class VapidSettings:
    public_key: str
    private_key: str = field(repr=False)
    subject: str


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
    # How long the link to define a password (new user invitation) works.
    account_setup_token_lifetime_hours: int = 72
    # How long the link to recover a forgotten password works.
    password_reset_token_lifetime_minutes: int = 60
    # Failed logins allowed per (email, IP) in the window; then 429.
    login_max_attempts: int = 5
    login_attempt_window_minutes: int = 15

    # Token signing secrets, one per kind of token (hotels app, StaySync panel, support access).
    # Required by the API; see `require_token_secrets`.
    hotel_token_secret: SecretStr | None = None
    platform_token_secret: SecretStr | None = None
    support_token_secret: SecretStr | None = None
    # Encrypts the TOTP secrets of the StaySync team: Fernet keys separated by commas. The first one
    # encrypts and all of them decrypt, so a key is rotated by adding the new one in front.
    totp_encryption_key: SecretStr | None = None

    # Placeholders for later stories; all optional so the API starts without them.
    # Transactional email (Resend).
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    # Email worker: seconds between passes, emails claimed per hotel and pass, Resend request
    # timeout, and the wait before the first retry (the next ones are x5 and x25).
    email_worker_interval_seconds: int = 15
    email_worker_batch_size: int = 20
    email_request_timeout_seconds: float = 10.0
    email_retry_base_delay_seconds: int = 60
    # Scheduler (TEC-10): seconds between passes of the hold expiration, and between the checks
    # that decide which instance leads (the others wait and take over if the leader dies).
    scheduler_hold_expiration_interval_seconds: int = 300
    scheduler_leadership_check_interval_seconds: int = 15
    # Real time (TEC-13): seconds between the `: ping` comments of an idle event stream (proxies and
    # load balancers close silent connections).
    realtime_heartbeat_interval_seconds: float = 25.0
    # Web push (VAPID): the three or none (`staysync-generate-vapid-keys`). The subject is a contact for the
    # push services: `mailto:...` or `https://...`.
    vapid_public_key: str | None = None
    vapid_private_key: SecretStr | None = None
    vapid_subject: str | None = None
    # File storage.
    storage_backend: Literal["local", "s3"] = "local"
    # `local`: a folder (in Docker, a named volume). `s3`: a private bucket, AWS or S3 compatible.
    storage_local_path: str | None = None
    s3_bucket: str | None = None
    s3_region: str | None = None
    # Only for S3 compatible servers (MinIO, R2...); empty on AWS.
    s3_endpoint_url: str | None = None
    # Without them boto3 uses its usual chain (environment, shared config, IAM role).
    s3_access_key_id: str | None = None
    s3_secret_access_key: SecretStr | None = None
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

    @property
    def account_setup_token_lifetime(self) -> timedelta:
        return timedelta(hours=self.account_setup_token_lifetime_hours)

    @property
    def password_reset_token_lifetime(self) -> timedelta:
        return timedelta(minutes=self.password_reset_token_lifetime_minutes)

    @property
    def resend_api_key_value(self) -> str | None:
        """The Resend key, or None when it is unset or empty (then emails go to the console)."""
        if self.resend_api_key is None or not self.resend_api_key.get_secret_value().strip():
            return None
        return self.resend_api_key.get_secret_value().strip()

    @property
    def email_retry_policy(self) -> RetryPolicy:
        return RetryPolicy(base_delay=timedelta(seconds=self.email_retry_base_delay_seconds))

    @property
    def vapid_settings(self) -> VapidSettings | None:
        """The VAPID keys, or None when none is set (then the pushes only go to the log)."""
        private_key = self.vapid_private_key.get_secret_value() if self.vapid_private_key else ""
        values = {
            "STAYSYNC_VAPID_PUBLIC_KEY": (self.vapid_public_key or "").strip().rstrip("="),
            "STAYSYNC_VAPID_PRIVATE_KEY": private_key.strip(),
            "STAYSYNC_VAPID_SUBJECT": (self.vapid_subject or "").strip(),
        }
        missing = [name for name, value in values.items() if not value]
        if len(missing) == len(values):
            return None
        if missing:
            raise MissingSettingError(f"Falta configurar {' y '.join(missing)}.")
        subject = values["STAYSYNC_VAPID_SUBJECT"]
        if not subject.startswith(("mailto:", "https://")):
            raise MissingSettingError(
                "STAYSYNC_VAPID_SUBJECT debe empezar con «mailto:» o «https://»."
            )
        return VapidSettings(
            public_key=values["STAYSYNC_VAPID_PUBLIC_KEY"],
            private_key=values["STAYSYNC_VAPID_PRIVATE_KEY"],
            subject=subject,
        )

    def require_public_app_url(self) -> str:
        """Base of the links inside emails. Without it an invitation would carry a broken link."""
        if self.public_app_url and self.public_app_url.strip():
            return self.public_app_url.strip()
        raise MissingSettingError("Falta configurar STAYSYNC_PUBLIC_APP_URL.")

    def require_email_from(self) -> str:
        """Address that sends the emails. Only the console sender may fall back to a fake one."""
        if self.email_from and self.email_from.strip():
            return self.email_from.strip()
        if self.resend_api_key_value is None:
            return DEVELOPMENT_EMAIL_FROM
        raise MissingSettingError("Falta configurar STAYSYNC_EMAIL_FROM.")

    def require_storage_local_path(self) -> str:
        if self.storage_local_path and self.storage_local_path.strip():
            return self.storage_local_path.strip()
        raise MissingSettingError("Falta configurar STAYSYNC_STORAGE_LOCAL_PATH.")

    def require_s3_bucket(self) -> str:
        if self.s3_bucket and self.s3_bucket.strip():
            return self.s3_bucket.strip()
        raise MissingSettingError("Falta configurar STAYSYNC_S3_BUCKET.")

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

    def require_totp_encryption_keys(self) -> tuple[str, ...]:
        value = self.totp_encryption_key.get_secret_value() if self.totp_encryption_key else ""
        keys = tuple(key.strip() for key in value.split(",") if key.strip())
        if not keys:
            raise MissingSettingError("Falta configurar STAYSYNC_TOTP_ENCRYPTION_KEY.")
        for key in keys:
            try:
                Fernet(key)
            except ValueError as error:
                raise MissingSettingError(
                    "STAYSYNC_TOTP_ENCRYPTION_KEY debe tener claves Fernet "
                    "(32 bytes en base64 url-safe) separadas por comas."
                ) from error
        return keys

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
