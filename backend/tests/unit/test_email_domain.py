from datetime import timedelta

import pytest

from backend.domain.emails import (
    HOTEL_EMAIL_TEMPLATES,
    PLATFORM_EMAIL_TEMPLATES,
    EmailTemplateSpec,
    NewEmail,
    PlatformEmailType,
    QueuedEmail,
    RetryPolicy,
    format_sender,
    validate_recipient,
)
from backend.domain.enums import EmailType
from backend.domain.errors import InvalidEmailRecipientError, MissingTemplateVariablesError
from tests.unit.email_templates_data import SAMPLE_HOTEL_DATA, SAMPLE_PLATFORM_DATA


def test_every_email_type_has_a_template_and_so_does_every_platform_type():
    assert set(HOTEL_EMAIL_TEMPLATES) == set(EmailType)
    assert set(PLATFORM_EMAIL_TEMPLATES) == set(PlatformEmailType)


def test_sample_data_covers_exactly_the_required_variables():
    for email_type, spec in HOTEL_EMAIL_TEMPLATES.items():
        assert set(SAMPLE_HOTEL_DATA[email_type]) == spec.required_variables, email_type
    for platform_type, spec in PLATFORM_EMAIL_TEMPLATES.items():
        assert set(SAMPLE_PLATFORM_DATA[platform_type]) == spec.required_variables


def test_only_account_and_password_links_are_secret():
    secrets = {
        email_type: spec.secret_variables
        for email_type, spec in HOTEL_EMAIL_TEMPLATES.items()
        if spec.secret_variables
    }
    assert secrets == {
        EmailType.PASSWORD_RESET: {"reset_link"},
        EmailType.ACCOUNT_SETUP: {"setup_link"},
    }


def test_a_secret_variable_that_is_not_required_is_rejected():
    with pytest.raises(ValueError):
        EmailTemplateSpec("x", lambda data: "x", frozenset({"a"}), frozenset({"b"}))


def test_new_email_validates_the_template_variables():
    with pytest.raises(MissingTemplateVariablesError) as error:
        NewEmail(EmailType.PASSWORD_RESET, "ana@example.com", {"full_name": "Ana"})

    assert error.value.missing == {"reset_link", "expires_in_minutes"}


def test_an_empty_variable_counts_as_missing():
    data = {**SAMPLE_HOTEL_DATA[EmailType.PASSWORD_CHANGED], "full_name": ""}
    with pytest.raises(MissingTemplateVariablesError):
        NewEmail(EmailType.PASSWORD_CHANGED, "ana@example.com", data)


@pytest.mark.parametrize(
    "recipient",
    [
        "",
        "sin-arroba",
        "a@b",
        "a b@example.com",
        "a@example.com, b@example.com",
        "a@example.com\nBcc: x@y.mx",
        "<a@example.com>",
        "a" * 160 + "@example.com",
    ],
)
def test_a_recipient_that_is_not_one_plain_address_is_rejected(recipient):
    with pytest.raises(InvalidEmailRecipientError):
        validate_recipient(recipient)


def test_a_plain_recipient_is_accepted():
    assert validate_recipient("ana.lopez+hotel@example.com.mx") == "ana.lopez+hotel@example.com.mx"


def test_removing_secrets_keeps_the_rest_of_the_data():
    data = SAMPLE_HOTEL_DATA[EmailType.PASSWORD_RESET]
    email = QueuedEmail(7, 3, EmailType.PASSWORD_RESET, "ana@example.com", data, 0)

    assert email.data_without_secrets() == {
        "full_name": data["full_name"],
        "expires_in_minutes": data["expires_in_minutes"],
    }
    assert "reset_link" in email.template_data  # the original is untouched


def test_the_idempotency_key_changes_with_each_attempt():
    keys = {
        QueuedEmail(7, 3, EmailType.PASSWORD_CHANGED, "a@example.com", {}, attempt).idempotency_key
        for attempt in range(4)
    }
    assert len(keys) == 4
    assert "email-3-7-0" in keys


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Hotel Real del Gorrión", "Hotel Real del Gorrión <noreply@staysync.mx>"),
        ('Hotel "El Rey"', "Hotel El Rey <noreply@staysync.mx>"),
        ("Hotel\r\nBcc: x@y.mx", '"Hotel Bcc: x@y.mx" <noreply@staysync.mx>'),
        ("Hotel <evil@x.mx>", '"Hotel evil@x.mx" <noreply@staysync.mx>'),
        ("Posada, Spa y Más", '"Posada, Spa y Más" <noreply@staysync.mx>'),
        ("   ", "noreply@staysync.mx"),
    ],
)
def test_the_sender_display_name_cannot_break_the_header(name, expected):
    assert format_sender(name, "noreply@staysync.mx") == expected


def test_retries_wait_one_five_and_twenty_five_minutes():
    policy = RetryPolicy()

    assert [policy.delay_before_retry(n) for n in (1, 2, 3)] == [
        timedelta(minutes=1),
        timedelta(minutes=5),
        timedelta(minutes=25),
    ]
    assert [policy.can_retry(count) for count in range(4)] == [True, True, True, False]


def test_the_base_delay_is_configurable_and_the_retries_are_capped_at_three():
    assert RetryPolicy(base_delay=timedelta(seconds=2)).delay_before_retry(3) == timedelta(
        seconds=50
    )
    with pytest.raises(ValueError):
        RetryPolicy(max_retries=4)
