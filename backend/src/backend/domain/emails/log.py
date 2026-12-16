from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import EmailStatus, EmailType


@dataclass(frozen=True, slots=True)
class EmailLogEntry:
    """A row of the «Correos enviados» tab of a reservation."""

    id: int
    email_type: EmailType
    recipient_email: str
    status: EmailStatus
    created_at: datetime
    sent_at: datetime | None
