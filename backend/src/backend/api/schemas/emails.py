from datetime import datetime

from pydantic import BaseModel

from backend.domain.emails import EmailLogEntry
from backend.domain.enums import EmailStatus, EmailType


class SentEmailResponse(BaseModel):
    id: int
    type: EmailType
    recipient_email: str
    status: EmailStatus
    created_at: datetime
    sent_at: datetime | None

    @classmethod
    def from_entry(cls, entry: EmailLogEntry) -> SentEmailResponse:
        return cls(
            id=entry.id,
            type=entry.email_type,
            recipient_email=entry.recipient_email,
            status=entry.status,
            created_at=entry.created_at,
            sent_at=entry.sent_at,
        )
