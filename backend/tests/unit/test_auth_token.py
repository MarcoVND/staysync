from datetime import UTC, datetime, timedelta

from backend.domain.enums import AuthTokenPurpose
from backend.domain.tokens import AuthToken
from backend.infrastructure.config import Settings

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)


def token(expires_in: timedelta, used_at: datetime | None = None) -> AuthToken:
    return AuthToken(
        id=1,
        user_id=1,
        purpose=AuthTokenPurpose.PASSWORD_RESET,
        expires_at=NOW + expires_in,
        used_at=used_at,
    )


def test_a_link_works_until_the_moment_it_expires():
    assert token(timedelta(minutes=1)).is_usable_at(NOW)
    assert not token(timedelta(0)).is_usable_at(NOW)
    assert not token(timedelta(minutes=-1)).is_usable_at(NOW)


def test_a_used_link_never_works_again():
    assert not token(timedelta(hours=1), used_at=NOW).is_usable_at(NOW)


def test_the_recovery_link_lasts_one_hour_and_the_setup_link_72_hours_by_default():
    settings = Settings(database_url="postgresql+asyncpg://x")

    assert settings.password_reset_token_lifetime == timedelta(hours=1)
    assert settings.account_setup_token_lifetime == timedelta(hours=72)
