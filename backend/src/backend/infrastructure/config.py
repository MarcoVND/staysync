from datetime import timedelta
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STAYSYNC_", env_file=".env", extra="ignore")

    database_url: str
    session_idle_timeout_minutes: int = 30
    session_max_lifetime_hours: int = 12

    @property
    def session_idle_timeout(self) -> timedelta:
        return timedelta(minutes=self.session_idle_timeout_minutes)

    @property
    def session_max_lifetime(self) -> timedelta:
        return timedelta(hours=self.session_max_lifetime_hours)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # database_url comes from the environment
