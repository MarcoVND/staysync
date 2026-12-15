import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.domain.emails.templates import HOTEL_EMAIL_TEMPLATES, EmailTemplateSpec
from backend.domain.enums import EmailType
from backend.domain.errors import InvalidEmailRecipientError

MAX_RECIPIENT_LENGTH = 160  # column `email_notifications.recipient_email`
_RECIPIENT_PATTERN = re.compile(r"^[^\s@<>\",;]+@[^\s@<>\",;]+\.[^\s@<>\",;]+$")
_DISPLAY_NAME_FORBIDDEN = re.compile(r"[\x00-\x1f\x7f\"\\<>]")
_DISPLAY_NAME_NEEDS_QUOTES = re.compile(r"[.,;:@()\[\]]")


def validate_recipient(recipient: str) -> str:
    """One plain address: anything that could add recipients or headers is refused."""
    if len(recipient) > MAX_RECIPIENT_LENGTH or _RECIPIENT_PATTERN.fullmatch(recipient) is None:
        raise InvalidEmailRecipientError(recipient)
    return recipient


def format_sender(display_name: str, address: str) -> str:
    """`Display name <address>`, with a display name that cannot break the header."""
    clean_name = " ".join(_DISPLAY_NAME_FORBIDDEN.sub(" ", display_name).split())
    if not clean_name:
        return address
    if _DISPLAY_NAME_NEEDS_QUOTES.search(clean_name):
        clean_name = f'"{clean_name}"'
    return f"{clean_name} <{address}>"


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    """What the provider receives. `idempotency_key` makes a repeated request send only once."""

    sender: str
    recipient: str
    subject: str
    html: str
    text: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class NewEmail:
    """An email to queue. Built only when the recipient and the template variables are valid."""

    email_type: EmailType
    recipient_email: str
    template_data: Mapping[str, Any]
    reservation_id: int | None = None
    payment_id: int | None = None
    user_id: int | None = None
    scheduled_for: datetime | None = None

    def __post_init__(self) -> None:
        validate_recipient(self.recipient_email)
        HOTEL_EMAIL_TEMPLATES[self.email_type].validate(self.template_data)


@dataclass(frozen=True, slots=True)
class QueuedEmail:
    """A row of `email_notifications` claimed by the worker. `attempt_count` = retries used so far."""

    id: int
    hotel_id: int
    email_type: EmailType
    recipient_email: str
    template_data: Mapping[str, Any]
    attempt_count: int

    @property
    def template(self) -> EmailTemplateSpec:
        return HOTEL_EMAIL_TEMPLATES[self.email_type]

    @property
    def idempotency_key(self) -> str:
        """Different for each attempt, equal if the same attempt is repeated after a crash."""
        return f"email-{self.hotel_id}-{self.id}-{self.attempt_count}"

    def data_without_secrets(self) -> dict[str, Any]:
        return self.template.without_secrets(self.template_data)
