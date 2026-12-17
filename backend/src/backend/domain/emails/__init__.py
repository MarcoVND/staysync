from backend.domain.emails.formatting import format_date, format_local_datetime, format_pesos
from backend.domain.emails.log import EmailLogEntry
from backend.domain.emails.message import (
    MAX_RECIPIENT_LENGTH,
    NewEmail,
    OutgoingEmail,
    QueuedEmail,
    RenderedEmail,
    format_sender,
    validate_recipient,
)
from backend.domain.emails.retry import MAX_RETRIES, RetryPolicy
from backend.domain.emails.templates import (
    HOTEL_EMAIL_TEMPLATES,
    PLATFORM_EMAIL_TEMPLATES,
    EmailTemplateSpec,
    PlatformEmailType,
    TemplateData,
)

__all__ = [
    "HOTEL_EMAIL_TEMPLATES",
    "MAX_RECIPIENT_LENGTH",
    "MAX_RETRIES",
    "PLATFORM_EMAIL_TEMPLATES",
    "EmailLogEntry",
    "EmailTemplateSpec",
    "NewEmail",
    "OutgoingEmail",
    "PlatformEmailType",
    "QueuedEmail",
    "RenderedEmail",
    "RetryPolicy",
    "TemplateData",
    "format_date",
    "format_local_datetime",
    "format_pesos",
    "format_sender",
    "validate_recipient",
]
