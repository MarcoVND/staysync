from datetime import timedelta

import pytest

from backend.infrastructure.config import MissingSettingError, Settings

LONG = "x" * 32
DATABASE = "postgresql+asyncpg://u:p@localhost/db"


def settings(**overrides) -> Settings:
    values = {
        "database_url": DATABASE,
        "hotel_token_secret": "a" * 32,
        "platform_token_secret": "b" * 32,
        "support_token_secret": "c" * 32,
    }
    return Settings(_env_file=None, **{**values, **overrides})  # type: ignore[arg-type]


def test_the_token_secrets_are_returned_when_all_three_are_valid():
    secrets = settings().require_token_secrets()

    assert (secrets.hotel, secrets.platform, secrets.support) == ("a" * 32, "b" * 32, "c" * 32)


@pytest.mark.parametrize(
    ("missing", "name"),
    [
        ("hotel_token_secret", "STAYSYNC_HOTEL_TOKEN_SECRET"),
        ("platform_token_secret", "STAYSYNC_PLATFORM_TOKEN_SECRET"),
        ("support_token_secret", "STAYSYNC_SUPPORT_TOKEN_SECRET"),
    ],
)
def test_every_token_secret_is_required(missing, name):
    with pytest.raises(MissingSettingError, match=name):
        settings(**{missing: None}).require_token_secrets()


def test_a_short_secret_is_rejected():
    with pytest.raises(MissingSettingError, match="al menos 32"):
        settings(hotel_token_secret="short").require_token_secrets()


def test_the_three_secrets_must_differ():
    with pytest.raises(MissingSettingError, match="distintos"):
        settings(platform_token_secret="a" * 32).require_token_secrets()


def test_session_defaults_match_the_requirements():
    default = settings()

    assert default.hotel_session_policy.idle_timeout == timedelta(hours=8)
    assert default.platform_session_policy.idle_timeout == timedelta(minutes=30)
    assert default.hotel_session_policy.max_lifetime == timedelta(hours=12)
    assert default.platform_session_policy.max_lifetime == timedelta(hours=12)
    assert default.hotel_session_policy.access_token_lifetime == timedelta(minutes=15)
    assert default.login_max_attempts == 5
    assert default.login_attempt_window == timedelta(minutes=15)
    assert Settings.model_fields["cookie_secure"].default is True  # the tests turn it off


def test_email_defaults_and_the_console_fallback():
    default = settings()

    assert default.email_worker_interval_seconds == 15
    assert default.email_retry_policy.base_delay == timedelta(minutes=1)
    assert default.resend_api_key_value is None
    assert default.require_email_from() == "noreply@staysync.local"


def test_an_empty_resend_key_means_console_and_a_real_one_needs_a_sender_address():
    assert settings(resend_api_key="  ").resend_api_key_value is None
    configured = settings(resend_api_key="re_key")
    assert configured.resend_api_key_value == "re_key"
    with pytest.raises(MissingSettingError, match="STAYSYNC_EMAIL_FROM"):
        configured.require_email_from()
    assert (
        settings(resend_api_key="re_key", email_from="avisos@staysync.mx").require_email_from()
        == "avisos@staysync.mx"
    )


def test_the_retry_base_delay_is_configurable():
    assert settings(email_retry_base_delay_seconds=10).email_retry_policy.base_delay == timedelta(
        seconds=10
    )
