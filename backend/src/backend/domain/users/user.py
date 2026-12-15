from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class UserRole(StrEnum):
    MANAGER = "manager"
    RECEPTIONIST = "receptionist"
    HOUSEKEEPING = "housekeeping"


def normalize_email(email: str) -> str:
    """Emails are stored and compared trimmed and in lower case."""
    return email.strip().lower()


@dataclass(frozen=True, slots=True)
class NewUser:
    full_name: str
    email: str
    password_hash: str | None
    role: UserRole
    location_id: int | None = None


@dataclass(frozen=True, slots=True)
class User:
    id: int
    hotel_id: int
    full_name: str
    email: str
    password_hash: str | None
    role: UserRole
    location_id: int | None
    is_active: bool
    last_login_at: datetime | None = None
    location_name: str | None = None
