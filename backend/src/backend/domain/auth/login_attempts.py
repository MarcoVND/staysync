from dataclasses import dataclass
from datetime import datetime

# Failed attempts older than this are deleted whenever a new one is stored.
LOGIN_ATTEMPT_RETENTION_HOURS = 24


@dataclass(frozen=True, slots=True)
class LoginAttemptWindow:
    """Failed attempts of one key inside the counting window."""

    count: int
    oldest_attempt_at: datetime | None
